from urllib.parse import quote

from sqlalchemy import select

from app.auth.oidc import OIDCError, create_state, find_or_create_user, link_identity_to_user, verify_state
from app.models.user import AuthIdentity, AuthProviderType, User


def _fake_claims(sub: str, email: str, name: str) -> dict:
    return {"sub": sub, "email": email, "name": name}


def test_find_or_create_user_provisions_student_with_member_profile(db_session):
    user = find_or_create_user(db_session, _fake_claims("kc-sub-1", "new-oidc@example.com", "New OIDC User"))

    assert user.role.value == "student"
    assert user.email == "new-oidc@example.com"
    assert user.member_profile is not None
    assert user.member_profile.member_type.value == "student"

    identity = db_session.execute(
        select(AuthIdentity).where(
            AuthIdentity.provider == AuthProviderType.oidc, AuthIdentity.subject == "kc-sub-1"
        )
    ).scalar_one()
    assert identity.user_id == user.id
    assert identity.password_hash is None


def test_find_or_create_user_raises_clean_error_on_email_conflict(client, admin_headers, db_session):
    # Repro thật của bug đã gặp lúc smoke test: ix_users_email là unique
    # index thường -> UniqueViolation nổ ra ngay ở db.flush() (không phải
    # db.commit()) khi email trùng tài khoản local đã có sẵn. Nếu
    # find_or_create_user() bọc try/except sai chỗ, lỗi này thoát ra thành
    # IntegrityError thô thay vì OIDCError sạch.
    existing_email = client.get("/auth/me", headers=admin_headers).json()["email"]

    try:
        find_or_create_user(db_session, _fake_claims("kc-conflict-1", existing_email, "Conflict User"))
        assert False, "expected OIDCError"
    except OIDCError as exc:
        assert existing_email in str(exc)

    # Session vẫn dùng được sau rollback — không để lại transaction hỏng.
    assert db_session.execute(select(User).where(User.email == existing_email)).scalar_one()


def test_callback_email_conflict_redirects_with_error_not_raw_500(client, admin_headers, monkeypatch):
    existing_email = client.get("/auth/me", headers=admin_headers).json()["email"]
    state = create_state()

    def _fake_exchange(code: str) -> dict:
        return {"id_token": "fake-id-token"}

    def _fake_verify(id_token: str) -> dict:
        return _fake_claims("kc-conflict-cb", existing_email, "Conflict CB")

    monkeypatch.setattr("app.api.auth_oidc.exchange_code_for_tokens", _fake_exchange)
    monkeypatch.setattr("app.api.auth_oidc.verify_id_token", _fake_verify)

    resp = client.get(
        "/auth/oidc/callback", params={"code": "irrelevant", "state": state}, follow_redirects=False
    )
    assert resp.status_code == 307
    location = resp.headers["location"]
    assert location.startswith("http://localhost:5173/auth/oidc/callback?error=")
    assert quote(existing_email) in location


def test_find_or_create_user_returns_same_user_for_repeat_login(db_session):
    first = find_or_create_user(db_session, _fake_claims("kc-sub-2", "repeat@example.com", "Repeat User"))
    second = find_or_create_user(db_session, _fake_claims("kc-sub-2", "repeat@example.com", "Repeat User"))

    assert first.id == second.id
    count = db_session.execute(
        select(AuthIdentity).where(AuthIdentity.subject == "kc-sub-2")
    ).scalars().all()
    assert len(count) == 1


def test_state_roundtrip():
    state = create_state()
    payload = verify_state(state)
    assert payload is not None
    assert payload["typ"] == "oidc_state"
    assert "link_user_id" not in payload
    assert verify_state("tampered." + state) is None
    assert verify_state("not-a-jwt-at-all") is None


def test_state_roundtrip_carries_link_user_id():
    state = create_state(link_user_id=42)
    payload = verify_state(state)
    assert payload is not None
    assert payload["link_user_id"] == 42


def test_callback_rejects_invalid_state(client):
    resp = client.get(
        "/auth/oidc/callback",
        params={"code": "irrelevant", "state": "bogus"},
        follow_redirects=False,
    )
    assert resp.status_code == 307
    assert "error=" in resp.headers["location"]


def test_callback_issues_working_token_on_success(client, monkeypatch, db_session):
    state = create_state()

    def _fake_exchange(code: str) -> dict:
        assert code == "test-code"
        return {"id_token": "fake-id-token"}

    def _fake_verify(id_token: str) -> dict:
        assert id_token == "fake-id-token"
        return _fake_claims("kc-sub-cb", "callback-user@example.com", "Callback User")

    monkeypatch.setattr("app.api.auth_oidc.exchange_code_for_tokens", _fake_exchange)
    monkeypatch.setattr("app.api.auth_oidc.verify_id_token", _fake_verify)

    resp = client.get(
        "/auth/oidc/callback",
        params={"code": "test-code", "state": state},
        follow_redirects=False,
    )
    assert resp.status_code == 307
    location = resp.headers["location"]
    assert location.startswith("http://localhost:5173/auth/oidc/callback?token=")
    token = location.split("token=", 1)[1]

    me_resp = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me_resp.status_code == 200
    body = me_resp.json()
    assert body["email"] == "callback-user@example.com"
    assert body["role"] == "student"

    user = db_session.execute(select(User).where(User.email == "callback-user@example.com")).scalar_one()
    assert user.display_name == "Callback User"


def test_callback_maps_exchange_failure_to_error_redirect(client, monkeypatch):
    state = create_state()

    def _fail_exchange(code: str) -> dict:
        raise OIDCError("Keycloak không phản hồi")

    monkeypatch.setattr("app.api.auth_oidc.exchange_code_for_tokens", _fail_exchange)

    resp = client.get(
        "/auth/oidc/callback", params={"code": "bad-code", "state": state}, follow_redirects=False
    )
    assert resp.status_code == 307
    location = resp.headers["location"]
    assert location.startswith("http://localhost:5173/auth/oidc/callback?error=")
    assert "Keycloak" in location


def test_local_login_still_works_alongside_oidc(client, admin_headers):
    # Regression nhanh: đảm bảo thêm auth_oidc.py không phá get_auth_provider()
    # / local login hiện có.
    resp = client.get("/auth/me", headers=admin_headers)
    assert resp.status_code == 200
    assert resp.json()["role"] == "admin"


def _get_user_id(client, headers) -> int:
    return client.get("/auth/me", headers=headers).json()["id"]


def test_link_identity_to_user_creates_identity(client, admin_headers, db_session):
    admin_id = _get_user_id(client, admin_headers)
    user = link_identity_to_user(db_session, user_id=admin_id, claims=_fake_claims("kc-link-1", "x@example.com", "X"))

    assert user.id == admin_id
    identity = db_session.execute(
        select(AuthIdentity).where(
            AuthIdentity.provider == AuthProviderType.oidc, AuthIdentity.subject == "kc-link-1"
        )
    ).scalar_one()
    assert identity.user_id == admin_id


def test_link_identity_to_user_is_idempotent(client, admin_headers, db_session):
    admin_id = _get_user_id(client, admin_headers)
    claims = _fake_claims("kc-link-2", "y@example.com", "Y")
    link_identity_to_user(db_session, user_id=admin_id, claims=claims)
    link_identity_to_user(db_session, user_id=admin_id, claims=claims)

    rows = db_session.execute(
        select(AuthIdentity).where(AuthIdentity.subject == "kc-link-2")
    ).scalars().all()
    assert len(rows) == 1


def test_link_identity_to_user_rejects_identity_owned_by_another_user(client, admin_headers, student_headers, db_session):
    admin_id = _get_user_id(client, admin_headers)
    student_id = _get_user_id(client, student_headers)
    claims = _fake_claims("kc-link-3", "z@example.com", "Z")
    link_identity_to_user(db_session, user_id=admin_id, claims=claims)

    try:
        link_identity_to_user(db_session, user_id=student_id, claims=claims)
        assert False, "expected OIDCError"
    except OIDCError as exc:
        assert "người dùng khác" in str(exc)


def test_oidc_link_endpoint_returns_authorize_url(client, admin_headers):
    resp = client.get("/auth/oidc/link", headers=admin_headers)
    assert resp.status_code == 200
    url = resp.json()["authorize_url"]
    assert "state=" in url
    # prompt=login bắt buộc Keycloak hiện lại màn hình đăng nhập thay vì tự
    # dùng session SSO đang cache trong trình duyệt — nếu thiếu, người dùng
    # có thể vô tình liên kết nhầm danh tính Keycloak đang đăng nhập sẵn.
    assert "prompt=login" in url


def test_oidc_login_endpoint_does_not_force_login(client):
    resp = client.get("/auth/oidc/login", follow_redirects=False)
    assert "prompt=login" not in resp.headers["location"]


def test_oidc_link_endpoint_requires_auth(client):
    resp = client.get("/auth/oidc/link")
    assert resp.status_code in (401, 403)


def test_oidc_status_reflects_linked_identity(client, admin_headers, db_session):
    assert client.get("/auth/oidc/status", headers=admin_headers).json()["linked"] is False

    admin_id = _get_user_id(client, admin_headers)
    db_session.add(
        AuthIdentity(
            user_id=admin_id, provider=AuthProviderType.oidc, subject="kc-status-1", password_hash=None
        )
    )
    db_session.commit()

    assert client.get("/auth/oidc/status", headers=admin_headers).json()["linked"] is True


def test_callback_with_link_user_id_attaches_identity_not_new_user(client, admin_headers, monkeypatch, db_session):
    admin_id = _get_user_id(client, admin_headers)
    state = create_state(link_user_id=admin_id)

    def _fake_exchange(code: str) -> dict:
        return {"id_token": "fake-id-token"}

    def _fake_verify(id_token: str) -> dict:
        return _fake_claims("kc-link-cb", "link-cb@example.com", "Link CB")

    monkeypatch.setattr("app.api.auth_oidc.exchange_code_for_tokens", _fake_exchange)
    monkeypatch.setattr("app.api.auth_oidc.verify_id_token", _fake_verify)

    resp = client.get(
        "/auth/oidc/callback", params={"code": "irrelevant", "state": state}, follow_redirects=False
    )
    assert resp.status_code == 307
    location = resp.headers["location"]
    assert "linked=1" in location
    token = location.split("token=", 1)[1].split("&")[0]

    me_resp = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me_resp.json()["id"] == admin_id  # vào đúng tài khoản admin cũ, không tạo student mới

    no_dup_user = db_session.execute(
        select(User).where(User.email == "link-cb@example.com")
    ).scalar_one_or_none()
    assert no_dup_user is None  # claims["email"] không được dùng để tạo User mới trong flow link
