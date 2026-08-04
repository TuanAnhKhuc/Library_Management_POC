from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.models.audit_log import AuditLog
from app.models.user import User


def _get_user(db_session, email):
    return db_session.execute(select(User).where(User.email == email)).scalar_one()


def _all_logs(db_session):
    return list(db_session.execute(select(AuditLog).order_by(AuditLog.id)).scalars())


def test_author_create_is_logged(client, admin_headers, db_session):
    resp = client.post("/authors", json={"full_name": "Tác giả audit test"}, headers=admin_headers)
    assert resp.status_code == 201
    author_id = resp.json()["id"]

    logs = _all_logs(db_session)
    entry = next(l for l in logs if l.action == "author.create")
    assert entry.target_type == "author"
    assert entry.target_id == author_id
    assert entry.actor_email == "admin-fixture@example.com"
    assert entry.detail == "Tác giả audit test"


def test_user_delete_and_temp_role_actions_are_logged(client, admin_headers, db_session):
    created = client.post(
        "/admin/users",
        json={
            "email": "audit-target@example.com",
            "password": "testpass123",
            "display_name": "Audit Target",
            "role": "student",
        },
        headers=admin_headers,
    ).json()

    client.post(
        f"/admin/users/{created['id']}/temp-role",
        json={"role": "librarian", "duration_minutes": 60},
        headers=admin_headers,
    )
    client.delete(f"/admin/users/{created['id']}/temp-role", headers=admin_headers)
    client.delete(f"/admin/users/{created['id']}", headers=admin_headers)

    actions = [l.action for l in _all_logs(db_session)]
    assert "user.create" in actions
    assert "user.grant_temp_role" in actions
    assert "user.revoke_temp_role" in actions
    assert "user.delete" in actions


def test_old_entries_purged_on_next_write(client, admin_headers, db_session):
    stale = AuditLog(
        actor_user_id=None,
        actor_display_name="Old Actor",
        actor_email="old@example.com",
        action="author.create",
        target_type="author",
        target_id=999,
        detail="dòng cũ, phải bị xoá",
        created_at=datetime.now(timezone.utc) - timedelta(hours=100),
    )
    db_session.add(stale)
    db_session.commit()
    assert stale.id in [l.id for l in _all_logs(db_session)]

    # Bất kỳ hành động admin nào tiếp theo cũng tiện thể dọn dòng đã hết hạn
    # (AUDIT_LOG_RETENTION_HOURS mặc định 24h trong test settings).
    client.post("/authors", json={"full_name": "Trigger purge"}, headers=admin_headers)

    remaining_ids = [l.id for l in _all_logs(db_session)]
    assert stale.id not in remaining_ids
    assert any(l.action == "author.create" and l.detail == "Trigger purge" for l in _all_logs(db_session))


def test_actor_display_name_survives_actor_deletion(client, admin_headers, db_session):
    created = client.post(
        "/admin/users",
        json={
            "email": "will-be-deleted@example.com",
            "password": "testpass123",
            "display_name": "Will Be Deleted",
            "role": "librarian",
        },
        headers=admin_headers,
    ).json()
    login = client.post(
        "/auth/login", json={"email": "will-be-deleted@example.com", "password": "testpass123"}
    ).json()
    actor_headers = {"Authorization": f"Bearer {login['access_token']}"}

    client.post("/authors", json={"full_name": "Tác giả trước khi xoá actor"}, headers=actor_headers)
    client.delete(f"/admin/users/{created['id']}", headers=admin_headers)

    entry = next(
        l for l in _all_logs(db_session)
        if l.action == "author.create" and l.detail == "Tác giả trước khi xoá actor"
    )
    assert entry.actor_user_id is None  # FK đã SET NULL vì actor bị xoá
    assert entry.actor_display_name == "Will Be Deleted"  # nhưng snapshot vẫn còn
    assert entry.actor_email == "will-be-deleted@example.com"


def test_librarian_forbidden_from_viewing_audit_log(client, librarian_headers):
    resp = client.get("/admin/audit-log", headers=librarian_headers)
    assert resp.status_code == 403


def test_admin_lists_and_filters_audit_log(client, admin_headers):
    client.post("/authors", json={"full_name": "Filter test author"}, headers=admin_headers)

    resp = client.get("/admin/audit-log", params={"action": "author.create"}, headers=admin_headers)
    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] >= 1
    assert all(item["action"] == "author.create" for item in body["items"])

    q_resp = client.get("/admin/audit-log", params={"q": "Filter test author"}, headers=admin_headers)
    assert q_resp.json()["total"] >= 1
