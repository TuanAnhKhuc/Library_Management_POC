from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.models.loan import Loan


def _make_item_with_copies(client, staff_headers, n_copies=1, title="Sách auto-approve test"):
    item = client.post(
        "/items",
        json={"type": "book", "title": title, "author_ids": [], "category_ids": []},
        headers=staff_headers,
    ).json()
    copy_ids = []
    for i in range(n_copies):
        copy = client.post(
            f"/items/{item['id']}/copies",
            json={"barcode": f"AA-{item['id']}-{i}"},
            headers=staff_headers,
        ).json()
        copy_ids.append(copy["id"])
    return item["id"], copy_ids


def _register_and_login(client, email, role="student"):
    payload = {"email": email, "password": "testpass123", "display_name": "AA User", "role": role}
    client.post("/auth/register", json=payload)
    token = client.post(
        "/auth/login", json={"email": email, "password": "testpass123"}
    ).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def _get_loan(db_session, loan_id):
    return db_session.get(Loan, loan_id)


def test_abundant_copies_gets_fast_tier(client, admin_headers, student_headers, db_session):
    item_id, _ = _make_item_with_copies(client, admin_headers, n_copies=3)
    loan_id = client.post(
        "/loans/request", json={"item_id": item_id}, headers=student_headers
    ).json()["id"]

    loan = _get_loan(db_session, loan_id)
    assert loan.auto_approve_at is not None
    delta = loan.auto_approve_at - datetime.now(timezone.utc)
    assert timedelta(minutes=0) < delta <= timedelta(minutes=2, seconds=5)


def test_two_copies_gets_normal_tier(client, admin_headers, student_headers, db_session):
    item_id, _ = _make_item_with_copies(client, admin_headers, n_copies=2)
    loan_id = client.post(
        "/loans/request", json={"item_id": item_id}, headers=student_headers
    ).json()["id"]

    loan = _get_loan(db_session, loan_id)
    delta = loan.auto_approve_at - datetime.now(timezone.utc)
    assert timedelta(hours=1, minutes=55) < delta <= timedelta(hours=2, seconds=5)


def test_single_copy_low_popularity_gets_normal_tier(client, admin_headers, student_headers, db_session):
    item_id, _ = _make_item_with_copies(client, admin_headers, n_copies=1)
    loan_id = client.post(
        "/loans/request", json={"item_id": item_id}, headers=student_headers
    ).json()["id"]

    loan = _get_loan(db_session, loan_id)
    delta = loan.auto_approve_at - datetime.now(timezone.utc)
    assert timedelta(hours=1, minutes=55) < delta <= timedelta(hours=2, seconds=5)


def test_single_copy_popular_gets_cautious_tier(client, admin_headers, student_headers, db_session):
    item_id, copy_ids = _make_item_with_copies(client, admin_headers, n_copies=1)

    # Tạo đủ 3 lượt mượn/trả thật (borrowed -> returned) để item được coi là "phổ biến".
    for i in range(3):
        borrower = _register_and_login(client, f"popular-borrower-{i}@example.com")
        member_id = client.get("/auth/me", headers=borrower).json()["id"]
        loan = client.post(
            "/loans/walkin",
            json={"member_user_id": member_id, "copy_id": copy_ids[0]},
            headers=admin_headers,
        ).json()
        client.post(f"/loans/{loan['id']}/return", json={}, headers=admin_headers)

    resp = client.post("/loans/request", json={"item_id": item_id}, headers=student_headers)
    assert resp.status_code == 201
    loan = _get_loan(db_session, resp.json()["id"])
    delta = loan.auto_approve_at - datetime.now(timezone.utc)
    assert timedelta(hours=23, minutes=55) < delta <= timedelta(hours=24, seconds=5)


def test_concurrent_requests_same_item_disable_auto_approve(
    client, admin_headers, student_headers, db_session
):
    item_id, _ = _make_item_with_copies(client, admin_headers, n_copies=3)

    first_id = client.post(
        "/loans/request", json={"item_id": item_id}, headers=student_headers
    ).json()["id"]
    first_loan = _get_loan(db_session, first_id)
    assert first_loan.auto_approve_at is not None  # có timer trước khi có phiếu thứ 2

    other_headers = _register_and_login(client, "other-concurrent@example.com")
    second_id = client.post(
        "/loans/request", json={"item_id": item_id}, headers=other_headers
    ).json()["id"]

    db_session.refresh(first_loan)
    second_loan = _get_loan(db_session, second_id)
    assert first_loan.auto_approve_at is None  # timer cũ bị huỷ retroactive
    assert second_loan.auto_approve_at is None


def test_maybe_auto_approve_flips_status_when_due(
    client, admin_headers, student_headers, db_session
):
    item_id, _ = _make_item_with_copies(client, admin_headers, n_copies=3)
    loan_id = client.post(
        "/loans/request", json={"item_id": item_id}, headers=student_headers
    ).json()["id"]

    loan = _get_loan(db_session, loan_id)
    loan.auto_approve_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    db_session.commit()

    resp = client.get(f"/loans/{loan_id}", headers=student_headers)
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "borrowed"
    assert body["auto_approved"] is True
    assert body["due_at"] is not None

    item_detail = client.get(f"/items/{item_id}", headers=student_headers).json()
    matching = [c for c in item_detail["copies"] if c["status"] == "borrowed"]
    assert len(matching) == 1


def test_maybe_auto_approve_not_yet_due_stays_requested(
    client, admin_headers, student_headers, db_session
):
    item_id, _ = _make_item_with_copies(client, admin_headers, n_copies=3)
    loan_id = client.post(
        "/loans/request", json={"item_id": item_id}, headers=student_headers
    ).json()["id"]

    resp = client.get(f"/loans/{loan_id}", headers=student_headers)
    assert resp.json()["status"] == "requested"


def test_pending_summary_counts_and_permissions(
    client, admin_headers, librarian_headers, student_headers
):
    item_id, _ = _make_item_with_copies(client, admin_headers, n_copies=3, title="Sách summary A")
    client.post("/loans/request", json={"item_id": item_id}, headers=student_headers)

    item_id2, _ = _make_item_with_copies(client, admin_headers, n_copies=3, title="Sách summary B")
    other_headers = _register_and_login(client, "summary-other@example.com")
    client.post("/loans/request", json={"item_id": item_id2}, headers=student_headers)
    client.post("/loans/request", json={"item_id": item_id2}, headers=other_headers)

    resp = client.get("/loans/pending-summary", headers=librarian_headers)
    assert resp.status_code == 200
    body = resp.json()
    assert body["pending_count"] >= 3
    assert body["needs_attention_count"] >= 2  # cặp phiếu đồng thời cho item_id2

    assert client.get("/loans/pending-summary", headers=student_headers).status_code == 403
