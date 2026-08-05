from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.models.audit_log import AuditLog
from app.models.reservation import Reservation


def _make_item_with_copies(client, staff_headers, n_copies=1, title="Sách đặt trước test"):
    item = client.post(
        "/items",
        json={"type": "book", "title": title, "author_ids": [], "category_ids": []},
        headers=staff_headers,
    ).json()
    copy_ids = []
    for i in range(n_copies):
        copy = client.post(
            f"/items/{item['id']}/copies",
            json={"barcode": f"RSV-{item['id']}-{i}"},
            headers=staff_headers,
        ).json()
        copy_ids.append(copy["id"])
    return item["id"], copy_ids


def _register_and_login(client, email, role="student"):
    payload = {
        "email": email,
        "password": "testpass123",
        "display_name": "Reservation Test User",
        "role": role,
    }
    client.post("/auth/register", json=payload)
    token = client.post(
        "/auth/login", json={"email": email, "password": "testpass123"}
    ).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def _reserve(client, headers, item_id):
    return client.post("/reservations", json={"item_id": item_id}, headers=headers)


# --- Tham gia hàng đợi (create_reservation) ---


def test_create_reservation_success_when_no_copy_available(client, admin_headers, student_headers):
    item_id, _ = _make_item_with_copies(client, admin_headers, n_copies=1)
    client.post("/loans/request", json={"item_id": item_id}, headers=student_headers)
    client.post(
        f"/loans/{client.get('/loans/me', headers=student_headers).json()[0]['id']}/approve",
        headers=admin_headers,
    )

    other_headers = _register_and_login(client, "waiter1@example.com")
    resp = _reserve(client, other_headers, item_id)
    assert resp.status_code == 201
    body = resp.json()
    assert body["status"] == "waiting"
    assert body["queue_position"] == 1


def test_create_reservation_rejected_when_copy_available(client, admin_headers, student_headers):
    item_id, _ = _make_item_with_copies(client, admin_headers, n_copies=1)
    resp = _reserve(client, student_headers, item_id)
    assert resp.status_code == 409


def test_create_reservation_duplicate_active_conflict(client, admin_headers, student_headers):
    item_id, _ = _make_item_with_copies(client, admin_headers, n_copies=1)
    client.post("/loans/request", json={"item_id": item_id}, headers=student_headers)
    loan_id = client.get("/loans/me", headers=student_headers).json()[0]["id"]
    client.post(f"/loans/{loan_id}/approve", headers=admin_headers)

    waiter = _register_and_login(client, "waiter2@example.com")
    assert _reserve(client, waiter, item_id).status_code == 201
    resp = _reserve(client, waiter, item_id)
    assert resp.status_code == 409


# --- Trả sách kích hoạt hàng đợi ---


def test_return_loan_offers_copy_to_first_waiting_reservation(client, admin_headers, student_headers):
    item_id, _ = _make_item_with_copies(client, admin_headers, n_copies=1)
    client.post("/loans/request", json={"item_id": item_id}, headers=student_headers)
    loan_id = client.get("/loans/me", headers=student_headers).json()[0]["id"]
    client.post(f"/loans/{loan_id}/approve", headers=admin_headers)

    waiter_b = _register_and_login(client, "waiter-b@example.com")
    reservation_b = _reserve(client, waiter_b, item_id).json()

    client.post(f"/loans/{loan_id}/return", json={}, headers=admin_headers)

    resp = client.get(f"/reservations/{reservation_b['id']}", headers=waiter_b)
    body = resp.json()
    assert body["status"] == "ready"
    assert body["held_copy"] is not None
    assert body["pickup_expires_at"] is not None

    detail = client.get(f"/items/{item_id}", headers=waiter_b).json()
    assert detail["copies"][0]["status"] == "on_hold"


# --- Hết hạn lấy sách (lazy) + cascade sang người kế tiếp ---


def test_expired_reservation_cascades_to_next_in_queue(
    client, admin_headers, student_headers, db_session
):
    item_id, _ = _make_item_with_copies(client, admin_headers, n_copies=1)
    client.post("/loans/request", json={"item_id": item_id}, headers=student_headers)
    loan_id = client.get("/loans/me", headers=student_headers).json()[0]["id"]
    client.post(f"/loans/{loan_id}/approve", headers=admin_headers)

    waiter_b = _register_and_login(client, "waiter-c1@example.com")
    reservation_b = _reserve(client, waiter_b, item_id).json()
    waiter_c = _register_and_login(client, "waiter-c2@example.com")
    reservation_c = _reserve(client, waiter_c, item_id).json()
    assert reservation_b["queue_position"] == 1
    assert reservation_c["queue_position"] == 2

    client.post(f"/loans/{loan_id}/return", json={}, headers=admin_headers)

    row = db_session.execute(
        select(Reservation).where(Reservation.id == reservation_b["id"])
    ).scalar_one()
    row.pickup_expires_at = datetime.now(timezone.utc) - timedelta(hours=1)
    db_session.commit()

    resp = client.get("/reservations", headers=admin_headers)
    items = {r["id"]: r for r in resp.json()["items"]}
    assert items[reservation_b["id"]]["status"] == "expired"
    assert items[reservation_c["id"]]["status"] == "ready"
    assert items[reservation_c["id"]]["held_copy"] is not None


# --- Huỷ đặt trước ---


def test_cancel_reservation_while_waiting(client, admin_headers, student_headers):
    item_id, _ = _make_item_with_copies(client, admin_headers, n_copies=1)
    client.post("/loans/request", json={"item_id": item_id}, headers=student_headers)
    loan_id = client.get("/loans/me", headers=student_headers).json()[0]["id"]
    client.post(f"/loans/{loan_id}/approve", headers=admin_headers)

    waiter = _register_and_login(client, "canceller1@example.com")
    reservation = _reserve(client, waiter, item_id).json()

    resp = client.post(f"/reservations/{reservation['id']}/cancel", headers=waiter)
    assert resp.status_code == 200
    assert resp.json()["status"] == "cancelled"


def test_cancel_reservation_while_ready_cascades_to_next(client, admin_headers, student_headers):
    item_id, _ = _make_item_with_copies(client, admin_headers, n_copies=1)
    client.post("/loans/request", json={"item_id": item_id}, headers=student_headers)
    loan_id = client.get("/loans/me", headers=student_headers).json()[0]["id"]
    client.post(f"/loans/{loan_id}/approve", headers=admin_headers)

    waiter_b = _register_and_login(client, "canceller-b@example.com")
    reservation_b = _reserve(client, waiter_b, item_id).json()
    waiter_c = _register_and_login(client, "canceller-c@example.com")
    reservation_c = _reserve(client, waiter_c, item_id).json()

    client.post(f"/loans/{loan_id}/return", json={}, headers=admin_headers)

    resp = client.post(f"/reservations/{reservation_b['id']}/cancel", headers=waiter_b)
    assert resp.status_code == 200
    assert resp.json()["status"] == "cancelled"

    updated_c = client.get(f"/reservations/{reservation_c['id']}", headers=waiter_c).json()
    assert updated_c["status"] == "ready"
    assert updated_c["held_copy"] is not None


def test_cancel_reservation_by_other_member_forbidden(client, admin_headers, student_headers):
    item_id, _ = _make_item_with_copies(client, admin_headers, n_copies=1)
    client.post("/loans/request", json={"item_id": item_id}, headers=student_headers)
    loan_id = client.get("/loans/me", headers=student_headers).json()[0]["id"]
    client.post(f"/loans/{loan_id}/approve", headers=admin_headers)

    waiter = _register_and_login(client, "owner-of-reservation@example.com")
    reservation = _reserve(client, waiter, item_id).json()

    other = _register_and_login(client, "not-the-owner@example.com")
    resp = client.post(f"/reservations/{reservation['id']}/cancel", headers=other)
    assert resp.status_code == 403


# --- Xác nhận lấy sách (staff) ---


def test_fulfill_reservation_creates_borrowed_loan(client, admin_headers, student_headers, db_session):
    item_id, _ = _make_item_with_copies(client, admin_headers, n_copies=1)
    client.post("/loans/request", json={"item_id": item_id}, headers=student_headers)
    loan_id = client.get("/loans/me", headers=student_headers).json()[0]["id"]
    client.post(f"/loans/{loan_id}/approve", headers=admin_headers)

    waiter = _register_and_login(client, "picker@example.com")
    reservation = _reserve(client, waiter, item_id).json()
    client.post(f"/loans/{loan_id}/return", json={}, headers=admin_headers)

    resp = client.post(f"/reservations/{reservation['id']}/fulfill", headers=admin_headers)
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "fulfilled"
    assert body["fulfilled_loan_id"] is not None

    detail = client.get(f"/items/{item_id}", headers=waiter).json()
    assert detail["copies"][0]["status"] == "borrowed"

    log = db_session.execute(
        select(AuditLog).where(AuditLog.action == "reservation.fulfill")
    ).scalar_one()
    assert log.target_id == reservation["id"]


def test_fulfill_reservation_forbidden_for_student(client, admin_headers, student_headers):
    item_id, _ = _make_item_with_copies(client, admin_headers, n_copies=1)
    client.post("/loans/request", json={"item_id": item_id}, headers=student_headers)
    loan_id = client.get("/loans/me", headers=student_headers).json()[0]["id"]
    client.post(f"/loans/{loan_id}/approve", headers=admin_headers)

    waiter = _register_and_login(client, "picker2@example.com")
    reservation = _reserve(client, waiter, item_id).json()
    client.post(f"/loans/{loan_id}/return", json={}, headers=admin_headers)

    resp = client.post(f"/reservations/{reservation['id']}/fulfill", headers=waiter)
    assert resp.status_code == 403


# --- Phân quyền tra cứu ---


def test_student_cannot_list_all_reservations(client, student_headers):
    resp = client.get("/reservations", headers=student_headers)
    assert resp.status_code == 403


def test_staff_list_reservations_filter_by_member(client, admin_headers, student_headers):
    item_id, _ = _make_item_with_copies(client, admin_headers, n_copies=1)
    client.post("/loans/request", json={"item_id": item_id}, headers=student_headers)
    loan_id = client.get("/loans/me", headers=student_headers).json()[0]["id"]
    client.post(f"/loans/{loan_id}/approve", headers=admin_headers)

    findable = _register_and_login(client, "findable-by-email@example.com")
    _reserve(client, findable, item_id)

    resp = client.get(
        "/reservations", params={"member_q": "findable-by-email"}, headers=admin_headers
    )
    assert resp.status_code == 200
    items = resp.json()["items"]
    assert len(items) == 1
    assert items[0]["member"]["display_name"] == "Reservation Test User"

    resp_none = client.get(
        "/reservations", params={"member_q": "no-such-member-xyz"}, headers=admin_headers
    )
    assert resp_none.json()["items"] == []


def test_my_reservations_returns_only_own(client, admin_headers, student_headers):
    item_id, _ = _make_item_with_copies(client, admin_headers, n_copies=1)
    client.post("/loans/request", json={"item_id": item_id}, headers=student_headers)
    loan_id = client.get("/loans/me", headers=student_headers).json()[0]["id"]
    client.post(f"/loans/{loan_id}/approve", headers=admin_headers)

    mine = _register_and_login(client, "mine@example.com")
    _reserve(client, mine, item_id)

    other = _register_and_login(client, "not-mine@example.com")
    other_item_id, _ = _make_item_with_copies(client, admin_headers, n_copies=1, title="Sách khác")
    client.post("/loans/request", json={"item_id": other_item_id}, headers=other).json()
    other_loan_id = client.get("/loans/me", headers=other).json()[0]["id"]
    client.post(f"/loans/{other_loan_id}/approve", headers=admin_headers)
    third = _register_and_login(client, "third@example.com")
    _reserve(client, third, other_item_id)

    resp = client.get("/reservations/me", headers=mine)
    assert resp.status_code == 200
    items = resp.json()
    assert len(items) == 1
    assert items[0]["item"]["id"] == item_id
