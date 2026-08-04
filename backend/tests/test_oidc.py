from sqlalchemy import select

from app.auth.oidc import create_state, find_or_create_user, verify_state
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
    assert verify_state(state) is True
    assert verify_state("tampered." + state) is False
    assert verify_state("not-a-jwt-at-all") is False


def test_callback_rejects_invalid_state(client):
    resp = client.get("/auth/oidc/callback", params={"code": "irrelevant", "state": "bogus"})
    assert resp.status_code == 409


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


def test_callback_maps_exchange_failure_to_conflict(client, monkeypatch):
    from app.auth.oidc import OIDCError

    state = create_state()

    def _fail_exchange(code: str) -> dict:
        raise OIDCError("Keycloak không phản hồi")

    monkeypatch.setattr("app.api.auth_oidc.exchange_code_for_tokens", _fail_exchange)

    resp = client.get("/auth/oidc/callback", params={"code": "bad-code", "state": state})
    assert resp.status_code == 409


def test_local_login_still_works_alongside_oidc(client, admin_headers):
    # Regression nhanh: đảm bảo thêm auth_oidc.py không phá get_auth_provider()
    # / local login hiện có.
    resp = client.get("/auth/me", headers=admin_headers)
    assert resp.status_code == 200
    assert resp.json()["role"] == "admin"
