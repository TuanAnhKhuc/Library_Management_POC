from sqlalchemy import select

from app.models.loan import Loan
from app.models.user import User


def _login(client, email, password="testpass123"):
    return client.post("/auth/login", json={"email": email, "password": password})


def test_admin_creates_librarian_account(client, admin_headers):
    resp = client.post(
        "/admin/users",
        json={
            "email": "new-librarian@example.com",
            "password": "testpass123",
            "display_name": "New Librarian",
            "role": "librarian",
        },
        headers=admin_headers,
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["role"] == "librarian"
    assert body["member_profile"] is None

    # Tài khoản librarian mới login được ngay, không cần qua script CLI
    assert _login(client, "new-librarian@example.com").status_code == 200


def test_admin_creates_student_account_with_member_profile(client, admin_headers):
    resp = client.post(
        "/admin/users",
        json={
            "email": "new-student@example.com",
            "password": "testpass123",
            "display_name": "New Student",
            "role": "student",
        },
        headers=admin_headers,
    )
    assert resp.status_code == 201
    assert resp.json()["member_profile"]["member_type"] == "student"


def test_librarian_forbidden_on_all_admin_user_endpoints(client, librarian_headers, student_headers):
    # Điểm chứng minh cốt lõi: Admin != Librarian
    assert (
        client.post(
            "/admin/users",
            json={
                "email": "x@example.com",
                "password": "testpass123",
                "display_name": "X",
                "role": "student",
            },
            headers=librarian_headers,
        ).status_code
        == 403
    )
    assert client.get("/admin/users", headers=librarian_headers).status_code == 403
    assert client.get("/admin/users", headers=student_headers).status_code == 403


def test_admin_lists_and_filters_users(client, admin_headers, student_headers):
    resp = client.get("/admin/users", params={"role": "student"}, headers=admin_headers)
    assert resp.status_code == 200
    body = resp.json()
    assert all(u["role"] == "student" for u in body["items"])
    assert any(u["email"] == "student-fixture@example.com" for u in body["items"])


def test_admin_deactivates_user_blocks_login(client, admin_headers, student_headers, db_session):
    user = db_session.execute(
        select(User).where(User.email == "student-fixture@example.com")
    ).scalar_one()

    resp = client.patch(
        f"/admin/users/{user.id}", json={"is_active": False}, headers=admin_headers
    )
    assert resp.status_code == 200
    assert resp.json()["is_active"] is False

    login_resp = _login(client, "student-fixture@example.com")
    assert login_resp.status_code == 403


def test_admin_cannot_deactivate_own_account(client, admin_headers, db_session):
    admin_user = db_session.execute(
        select(User).where(User.email == "admin-fixture@example.com")
    ).scalar_one()
    resp = client.patch(
        f"/admin/users/{admin_user.id}", json={"is_active": False}, headers=admin_headers
    )
    assert resp.status_code == 409


def test_admin_suspends_member_blocks_new_loan(client, admin_headers, student_headers, db_session):
    user = db_session.execute(
        select(User).where(User.email == "student-fixture@example.com")
    ).scalar_one()

    resp = client.patch(
        f"/admin/users/{user.id}", json={"member_status": "suspended"}, headers=admin_headers
    )
    assert resp.status_code == 200
    assert resp.json()["member_profile"]["status"] == "suspended"

    item = client.post(
        "/items",
        json={"type": "book", "title": "Sách bị treo mượn", "author_ids": [], "category_ids": []},
        headers=admin_headers,
    ).json()
    client.post(f"/items/{item['id']}/copies", json={"barcode": "SUSP-001"}, headers=admin_headers)

    loan_resp = client.post(
        "/loans/request", json={"item_id": item["id"]}, headers=student_headers
    )
    assert loan_resp.status_code == 409


def test_update_member_fields_on_non_member_conflict(client, admin_headers, librarian_headers, db_session):
    librarian_user = db_session.execute(
        select(User).where(User.email == "librarian-fixture@example.com")
    ).scalar_one()
    resp = client.patch(
        f"/admin/users/{librarian_user.id}",
        json={"borrow_limit": 10},
        headers=admin_headers,
    )
    assert resp.status_code == 409


def test_admin_deletes_user_without_history(client, admin_headers):
    created = client.post(
        "/admin/users",
        json={
            "email": "to-delete@example.com",
            "password": "testpass123",
            "display_name": "To Delete",
            "role": "student",
        },
        headers=admin_headers,
    ).json()

    resp = client.delete(f"/admin/users/{created['id']}", headers=admin_headers)
    assert resp.status_code == 204
    assert client.get(f"/admin/users/{created['id']}", headers=admin_headers).status_code == 404


def test_admin_cannot_delete_self(client, admin_headers, db_session):
    admin_user = db_session.execute(
        select(User).where(User.email == "admin-fixture@example.com")
    ).scalar_one()
    resp = client.delete(f"/admin/users/{admin_user.id}", headers=admin_headers)
    assert resp.status_code == 409


def test_admin_cannot_delete_user_with_loan_history(client, admin_headers, student_headers, db_session):
    user = db_session.execute(
        select(User).where(User.email == "student-fixture@example.com")
    ).scalar_one()

    item = client.post(
        "/items",
        json={"type": "book", "title": "Sách gắn lịch sử mượn", "author_ids": [], "category_ids": []},
        headers=admin_headers,
    ).json()
    client.post(f"/items/{item['id']}/copies", json={"barcode": "DEL-001"}, headers=admin_headers)
    client.post("/loans/request", json={"item_id": item["id"]}, headers=student_headers)

    resp = client.delete(f"/admin/users/{user.id}", headers=admin_headers)
    assert resp.status_code == 409

    # tài khoản vẫn còn nguyên, không bị xoá dở dang
    assert client.get(f"/admin/users/{user.id}", headers=admin_headers).status_code == 200


def test_admin_deletes_user_with_fully_returned_loan_history(
    client, admin_headers, student_headers, db_session
):
    user = db_session.execute(
        select(User).where(User.email == "student-fixture@example.com")
    ).scalar_one()
    original_display_name = user.display_name

    item = client.post(
        "/items",
        json={"type": "book", "title": "Sách đã trả xong", "author_ids": [], "category_ids": []},
        headers=admin_headers,
    ).json()
    client.post(f"/items/{item['id']}/copies", json={"barcode": "DEL-SETTLED-001"}, headers=admin_headers)
    loan_id = client.post(
        "/loans/request", json={"item_id": item["id"]}, headers=student_headers
    ).json()["id"]
    client.post(f"/loans/{loan_id}/approve", headers=admin_headers)
    client.post(f"/loans/{loan_id}/return", json={}, headers=admin_headers)

    resp = client.delete(f"/admin/users/{user.id}", headers=admin_headers)
    assert resp.status_code == 204
    assert client.get(f"/admin/users/{user.id}", headers=admin_headers).status_code == 404

    db_session.expire_all()
    loan = db_session.get(Loan, loan_id)
    assert loan is not None
    assert loan.member_user_id is None
    assert loan.member_display_name == original_display_name


def test_admin_cannot_delete_user_with_active_reservation(
    client, admin_headers, student_headers, db_session
):
    item_id = client.post(
        "/items",
        json={"type": "book", "title": "Sách chờ đặt trước", "author_ids": [], "category_ids": []},
        headers=admin_headers,
    ).json()["id"]
    client.post(f"/items/{item_id}/copies", json={"barcode": "DEL-ACTIVE-001"}, headers=admin_headers)
    loan_id = client.post(
        "/loans/request", json={"item_id": item_id}, headers=student_headers
    ).json()["id"]
    client.post(f"/loans/{loan_id}/approve", headers=admin_headers)

    client.post(
        "/auth/register",
        json={
            "email": "waiter-for-delete-test@example.com",
            "password": "testpass123",
            "display_name": "Waiter For Delete Test",
            "role": "student",
        },
    )
    token = client.post(
        "/auth/login",
        json={"email": "waiter-for-delete-test@example.com", "password": "testpass123"},
    ).json()["access_token"]
    waiter_headers = {"Authorization": f"Bearer {token}"}

    client.post("/reservations", json={"item_id": item_id}, headers=waiter_headers)

    waiter = db_session.execute(
        select(User).where(User.email == "waiter-for-delete-test@example.com")
    ).scalar_one()

    resp = client.delete(f"/admin/users/{waiter.id}", headers=admin_headers)
    assert resp.status_code == 409
    assert client.get(f"/admin/users/{waiter.id}", headers=admin_headers).status_code == 200


def test_loan_queue_shows_snapshot_after_member_deleted(
    client, admin_headers, student_headers, db_session
):
    user = db_session.execute(
        select(User).where(User.email == "student-fixture@example.com")
    ).scalar_one()

    item = client.post(
        "/items",
        json={"type": "book", "title": "Sách hiển thị sau khi xoá", "author_ids": [], "category_ids": []},
        headers=admin_headers,
    ).json()
    client.post(f"/items/{item['id']}/copies", json={"barcode": "DEL-SNAPSHOT-001"}, headers=admin_headers)
    loan_id = client.post(
        "/loans/request", json={"item_id": item["id"]}, headers=student_headers
    ).json()["id"]
    client.post(f"/loans/{loan_id}/approve", headers=admin_headers)
    client.post(f"/loans/{loan_id}/return", json={}, headers=admin_headers)

    client.delete(f"/admin/users/{user.id}", headers=admin_headers)

    resp = client.get("/loans", params={"item_q": "Sách hiển thị sau khi xoá"}, headers=admin_headers)
    assert resp.status_code == 200
    rows = resp.json()["items"]
    assert len(rows) == 1
    assert rows[0]["member"]["user_id"] is None
    assert "(đã xoá)" in rows[0]["member"]["display_name"]


def test_librarian_forbidden_from_deleting_user(client, librarian_headers, admin_headers):
    created = client.post(
        "/admin/users",
        json={
            "email": "delete-forbidden@example.com",
            "password": "testpass123",
            "display_name": "Delete Forbidden",
            "role": "student",
        },
        headers=admin_headers,
    ).json()
    resp = client.delete(f"/admin/users/{created['id']}", headers=librarian_headers)
    assert resp.status_code == 403
