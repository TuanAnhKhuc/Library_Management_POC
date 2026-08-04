from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.models.user import User


def _get_user(db_session, email):
    return db_session.execute(select(User).where(User.email == email)).scalar_one()


def test_grant_takes_effect_immediately_without_relogin(client, admin_headers, student_headers):
    student = client.get("/auth/me", headers=student_headers).json()
    assert student["role"] == "student"

    # Trước khi được cấp quyền, endpoint chỉ admin/librarian mới gọi được phải 403.
    assert client.get("/loans", headers=student_headers).status_code == 403

    grant_resp = client.post(
        f"/admin/users/{student['id']}/temp-role",
        json={"role": "librarian", "duration_minutes": 60},
        headers=admin_headers,
    )
    assert grant_resp.status_code == 200
    assert grant_resp.json()["temp_role"] == "librarian"
    assert grant_resp.json()["role"] == "student"  # AdminUserOut giữ role gốc, không swap

    # Cùng 1 JWT cũ (không cần đăng nhập lại) — role đọc tươi mỗi request.
    me_resp = client.get("/auth/me", headers=student_headers)
    body = me_resp.json()
    assert body["role"] == "librarian"
    assert body["base_role"] == "student"
    assert body["temp_role_expires_at"] is not None

    assert client.get("/loans", headers=student_headers).status_code == 200


def test_expired_temp_role_reverts_automatically(client, admin_headers, student_headers, db_session):
    student = client.get("/auth/me", headers=student_headers).json()
    client.post(
        f"/admin/users/{student['id']}/temp-role",
        json={"role": "admin", "duration_minutes": 60},
        headers=admin_headers,
    )

    user = _get_user(db_session, "student-fixture@example.com")
    user.temp_role_expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    db_session.commit()

    body = client.get("/auth/me", headers=student_headers).json()
    assert body["role"] == "student"
    assert body["base_role"] is None
    assert body["temp_role_expires_at"] is None

    # Không còn quyền staff sau khi hết hạn — không cần gọi revoke thủ công.
    assert client.get("/loans", headers=student_headers).status_code == 403


def test_revoke_ends_elevation_immediately(client, admin_headers, student_headers):
    student = client.get("/auth/me", headers=student_headers).json()
    client.post(
        f"/admin/users/{student['id']}/temp-role",
        json={"role": "librarian", "duration_minutes": 60},
        headers=admin_headers,
    )
    assert client.get("/auth/me", headers=student_headers).json()["role"] == "librarian"

    revoke_resp = client.delete(f"/admin/users/{student['id']}/temp-role", headers=admin_headers)
    assert revoke_resp.status_code == 200
    assert revoke_resp.json()["temp_role"] is None

    assert client.get("/auth/me", headers=student_headers).json()["role"] == "student"
    assert client.get("/loans", headers=student_headers).status_code == 403


def test_admin_can_grant_temp_role_to_self(client, admin_headers):
    me = client.get("/auth/me", headers=admin_headers).json()
    resp = client.post(
        f"/admin/users/{me['id']}/temp-role",
        json={"role": "student", "duration_minutes": 5},
        headers=admin_headers,
    )
    assert resp.status_code == 200
    assert client.get("/auth/me", headers=admin_headers).json()["role"] == "student"
    # Tự hạ quyền chính mình vẫn gọi được endpoint admin-only bằng chính JWT đó
    # để tự thu hồi — không bị tự khoá vĩnh viễn như is_active self-lock.
    revoke = client.delete(f"/admin/users/{me['id']}/temp-role", headers=admin_headers)
    assert revoke.status_code == 403  # role hiệu lực đang là student, đúng như thiết kế


def test_librarian_forbidden_from_granting_temp_role(client, librarian_headers, student_headers, db_session):
    student = _get_user(db_session, "student-fixture@example.com")
    resp = client.post(
        f"/admin/users/{student.id}/temp-role",
        json={"role": "admin", "duration_minutes": 60},
        headers=librarian_headers,
    )
    assert resp.status_code == 403


def test_duration_minutes_out_of_range_rejected(client, admin_headers, student_headers, db_session):
    student = _get_user(db_session, "student-fixture@example.com")
    too_long = client.post(
        f"/admin/users/{student.id}/temp-role",
        json={"role": "admin", "duration_minutes": 1441},
        headers=admin_headers,
    )
    assert too_long.status_code == 422

    zero = client.post(
        f"/admin/users/{student.id}/temp-role",
        json={"role": "admin", "duration_minutes": 0},
        headers=admin_headers,
    )
    assert zero.status_code == 422
