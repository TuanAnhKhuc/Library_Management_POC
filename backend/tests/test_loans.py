from sqlalchemy import select

from app.models.user import MemberProfile, User


def _make_item_with_copies(client, staff_headers, n_copies=1, title="Sách mượn test"):
    item = client.post(
        "/items",
        json={"type": "book", "title": title, "author_ids": [], "category_ids": []},
        headers=staff_headers,
    ).json()
    copy_ids = []
    for i in range(n_copies):
        copy = client.post(
            f"/items/{item['id']}/copies",
            json={"barcode": f"LN-{item['id']}-{i}"},
            headers=staff_headers,
        ).json()
        copy_ids.append(copy["id"])
    return item["id"], copy_ids


def _register_and_login(client, email, role="student"):
    payload = {
        "email": email,
        "password": "testpass123",
        "display_name": "Loan Test User",
        "role": role,
    }
    client.post("/auth/register", json=payload)
    token = client.post(
        "/auth/login", json={"email": email, "password": "testpass123"}
    ).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def _request_loan(client, student_headers, item_id):
    return client.post("/loans/request", json={"item_id": item_id}, headers=student_headers)


# --- Đăng ký mượn (request_loan) ---


def test_request_loan_success(client, admin_headers, student_headers):
    item_id, _ = _make_item_with_copies(client, admin_headers)
    resp = _request_loan(client, student_headers, item_id)
    assert resp.status_code == 201
    body = resp.json()
    assert body["status"] == "requested"
    assert body["item"]["id"] == item_id
    assert body["borrowed_at"] is None

    detail = client.get(f"/items/{item_id}", headers=student_headers).json()
    assert detail["copies"][0]["status"] == "reserved"


def test_request_loan_no_copy_available_conflict(client, admin_headers, student_headers):
    item_id, _ = _make_item_with_copies(client, admin_headers, n_copies=0)
    resp = _request_loan(client, student_headers, item_id)
    assert resp.status_code == 409


def test_request_loan_duplicate_active_conflict(client, admin_headers, student_headers):
    item_id, _ = _make_item_with_copies(client, admin_headers, n_copies=2)
    assert _request_loan(client, student_headers, item_id).status_code == 201
    resp = _request_loan(client, student_headers, item_id)
    assert resp.status_code == 409


def test_request_loan_borrow_limit_exceeded(client, admin_headers, student_headers, db_session):
    user = db_session.execute(
        select(User).where(User.email == "student-fixture@example.com")
    ).scalar_one()
    profile = db_session.execute(
        select(MemberProfile).where(MemberProfile.user_id == user.id)
    ).scalar_one()
    profile.borrow_limit = 1
    db_session.commit()

    item1, _ = _make_item_with_copies(client, admin_headers, title="Sách limit 1")
    item2, _ = _make_item_with_copies(client, admin_headers, title="Sách limit 2")
    assert _request_loan(client, student_headers, item1).status_code == 201
    resp = _request_loan(client, student_headers, item2)
    assert resp.status_code == 409


# --- Duyệt / từ chối (cán bộ) ---


def test_approve_loan_success(client, admin_headers, student_headers):
    item_id, _ = _make_item_with_copies(client, admin_headers)
    loan_id = _request_loan(client, student_headers, item_id).json()["id"]

    resp = client.post(f"/loans/{loan_id}/approve", headers=admin_headers)
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "borrowed"
    assert body["due_at"] is not None

    detail = client.get(f"/items/{item_id}", headers=student_headers).json()
    assert detail["copies"][0]["status"] == "borrowed"


def test_approve_loan_forbidden_for_student(client, admin_headers, student_headers):
    item_id, _ = _make_item_with_copies(client, admin_headers)
    loan_id = _request_loan(client, student_headers, item_id).json()["id"]

    resp = client.post(f"/loans/{loan_id}/approve", headers=student_headers)
    assert resp.status_code == 403


def test_reject_loan(client, admin_headers, student_headers):
    item_id, _ = _make_item_with_copies(client, admin_headers)
    loan_id = _request_loan(client, student_headers, item_id).json()["id"]

    resp = client.post(
        f"/loans/{loan_id}/reject", json={"reason": "Sách đang sửa chữa"}, headers=admin_headers
    )
    assert resp.status_code == 200
    assert resp.json()["status"] == "rejected"

    detail = client.get(f"/items/{item_id}", headers=student_headers).json()
    assert detail["copies"][0]["status"] == "available"


# --- Huỷ yêu cầu (học viên) ---


def test_cancel_loan_by_owner(client, admin_headers, student_headers):
    item_id, _ = _make_item_with_copies(client, admin_headers)
    loan_id = _request_loan(client, student_headers, item_id).json()["id"]

    resp = client.post(f"/loans/{loan_id}/cancel", headers=student_headers)
    assert resp.status_code == 200
    assert resp.json()["status"] == "cancelled"

    detail = client.get(f"/items/{item_id}", headers=student_headers).json()
    assert detail["copies"][0]["status"] == "available"


def test_cancel_loan_by_other_student_forbidden(client, admin_headers, student_headers):
    item_id, _ = _make_item_with_copies(client, admin_headers)
    loan_id = _request_loan(client, student_headers, item_id).json()["id"]

    other_headers = _register_and_login(client, "other-student@example.com")
    resp = client.post(f"/loans/{loan_id}/cancel", headers=other_headers)
    assert resp.status_code == 403


# --- Trả sách (chỉ cán bộ/admin) ---


def test_return_loan_success(client, admin_headers, student_headers):
    item_id, _ = _make_item_with_copies(client, admin_headers)
    loan_id = _request_loan(client, student_headers, item_id).json()["id"]
    client.post(f"/loans/{loan_id}/approve", headers=admin_headers)

    resp = client.post(f"/loans/{loan_id}/return", json={}, headers=admin_headers)
    assert resp.status_code == 200
    assert resp.json()["status"] == "returned"

    detail = client.get(f"/items/{item_id}", headers=student_headers).json()
    assert detail["copies"][0]["status"] == "available"


def test_return_loan_forbidden_for_student(client, admin_headers, student_headers):
    item_id, _ = _make_item_with_copies(client, admin_headers)
    loan_id = _request_loan(client, student_headers, item_id).json()["id"]
    client.post(f"/loans/{loan_id}/approve", headers=admin_headers)

    resp = client.post(f"/loans/{loan_id}/return", json={}, headers=student_headers)
    assert resp.status_code == 403


# --- Phân quyền tra cứu ---


def test_student_cannot_list_all_loans(client, student_headers):
    resp = client.get("/loans", headers=student_headers)
    assert resp.status_code == 403


def test_student_cannot_view_others_loan(client, admin_headers, student_headers):
    item_id, _ = _make_item_with_copies(client, admin_headers)
    loan_id = _request_loan(client, student_headers, item_id).json()["id"]

    other_headers = _register_and_login(client, "peeker@example.com")
    resp = client.get(f"/loans/{loan_id}", headers=other_headers)
    assert resp.status_code == 403


def test_owner_can_view_own_loan(client, admin_headers, student_headers):
    item_id, _ = _make_item_with_copies(client, admin_headers)
    loan_id = _request_loan(client, student_headers, item_id).json()["id"]

    resp = client.get(f"/loans/{loan_id}", headers=student_headers)
    assert resp.status_code == 200


def test_my_loans_returns_only_own(client, admin_headers, student_headers):
    item_id, _ = _make_item_with_copies(client, admin_headers, title="Sách của tôi test")
    _request_loan(client, student_headers, item_id)

    other_headers = _register_and_login(client, "another-student@example.com")
    other_item_id, _ = _make_item_with_copies(client, admin_headers, title="Sách của người khác")
    _request_loan(client, other_headers, other_item_id)

    resp = client.get("/loans/me", headers=student_headers)
    assert resp.status_code == 200
    items = resp.json()
    assert len(items) == 1
    assert items[0]["item"]["id"] == item_id


def test_staff_list_loans_filter_by_status(client, admin_headers, librarian_headers, student_headers):
    item_id, _ = _make_item_with_copies(client, admin_headers, title="Sách filter test")
    _request_loan(client, student_headers, item_id)

    requested_resp = client.get("/loans", params={"status": "requested"}, headers=librarian_headers)
    assert requested_resp.status_code == 200
    assert any(loan["item"]["id"] == item_id for loan in requested_resp.json()["items"])

    returned_resp = client.get("/loans", params={"status": "returned"}, headers=librarian_headers)
    assert all(loan["item"]["id"] != item_id for loan in returned_resp.json()["items"])


# --- Mượn hộ (walk-in) & tìm kiếm thành viên ---


def test_walkin_loan_creation(client, admin_headers, librarian_headers, student_headers):
    item_id, copy_ids = _make_item_with_copies(client, admin_headers, title="Sách walk-in test")
    member_user_id = client.get("/auth/me", headers=student_headers).json()["id"]

    resp = client.post(
        "/loans/walkin",
        json={"member_user_id": member_user_id, "copy_id": copy_ids[0]},
        headers=librarian_headers,
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["status"] == "borrowed"
    assert body["due_at"] is not None


def test_search_members_staff_only(client, admin_headers, student_headers):
    resp = client.get("/members", params={"q": "student-fixture"}, headers=admin_headers)
    assert resp.status_code == 200
    assert any(m["email"] == "student-fixture@example.com" for m in resp.json())

    forbidden = client.get("/members", headers=student_headers)
    assert forbidden.status_code == 403


# --- Hiển thị "ai đang mượn" cho học viên khác (chỉ member_code, kèm hạn trả) ---


def test_copy_shows_member_code_and_due_at_to_other_student_when_borrowed(
    client, admin_headers, student_headers
):
    item_id, _ = _make_item_with_copies(client, admin_headers, title="Sách hiển thị người mượn")
    loan_id = _request_loan(client, student_headers, item_id).json()["id"]
    client.post(f"/loans/{loan_id}/approve", headers=admin_headers)

    other_headers = _register_and_login(client, "viewer-e2e@example.com")
    detail = client.get(f"/items/{item_id}", headers=other_headers).json()
    current_loan = detail["copies"][0]["current_loan"]
    assert current_loan["member_code"].startswith("STUDENT")
    assert current_loan["due_at"] is not None
    assert current_loan["status"] == "borrowed"


def test_copy_shows_pending_request_without_due_at(client, admin_headers, student_headers):
    item_id, _ = _make_item_with_copies(client, admin_headers, title="Sách hiển thị chờ duyệt")
    _request_loan(client, student_headers, item_id)

    other_headers = _register_and_login(client, "viewer2-e2e@example.com")
    detail = client.get(f"/items/{item_id}", headers=other_headers).json()
    current_loan = detail["copies"][0]["current_loan"]
    assert current_loan["status"] == "requested"
    assert current_loan["due_at"] is None


def test_copy_current_loan_absent_when_available(client, admin_headers, student_headers):
    item_id, _ = _make_item_with_copies(client, admin_headers, title="Sách còn trống")
    detail = client.get(f"/items/{item_id}", headers=student_headers).json()
    assert detail["copies"][0]["current_loan"] is None


# --- Ràng buộc xoá Copy đã có lịch sử mượn ---


def test_delete_copy_with_loan_history_conflict(client, admin_headers, student_headers):
    item_id, copy_ids = _make_item_with_copies(client, admin_headers, title="Sách xoá copy test")
    _request_loan(client, student_headers, item_id)

    resp = client.delete(f"/copies/{copy_ids[0]}", headers=admin_headers)
    assert resp.status_code == 409
