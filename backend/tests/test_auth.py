import re

from sqlalchemy import select

from app.models.user import AuthIdentity


def _register_payload(email: str) -> dict:
    return {
        "email": email,
        "password": "supersecret123",
        "display_name": "Student One",
        "role": "student",
    }


def test_register_success(client):
    resp = client.post("/auth/register", json=_register_payload("student1@example.com"))
    assert resp.status_code == 201
    body = resp.json()
    assert body["email"] == "student1@example.com"
    assert body["role"] == "student"
    assert "id" in body


def test_register_duplicate_email_fails(client):
    payload = _register_payload("dup@example.com")
    assert client.post("/auth/register", json=payload).status_code == 201
    resp = client.post("/auth/register", json=payload)
    assert resp.status_code == 409


def test_login_success_returns_token(client):
    payload = _register_payload("login@example.com")
    client.post("/auth/register", json=payload)
    resp = client.post(
        "/auth/login", json={"email": payload["email"], "password": payload["password"]}
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["token_type"] == "bearer"
    assert body["access_token"]


def test_login_wrong_password_fails(client):
    payload = _register_payload("wrongpw@example.com")
    client.post("/auth/register", json=payload)
    resp = client.post(
        "/auth/login", json={"email": payload["email"], "password": "incorrect-password"}
    )
    assert resp.status_code == 401


def test_me_with_valid_token(client):
    payload = _register_payload("me@example.com")
    client.post("/auth/register", json=payload)
    login_resp = client.post(
        "/auth/login", json={"email": payload["email"], "password": payload["password"]}
    )
    token = login_resp.json()["access_token"]
    resp = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 200
    assert resp.json()["email"] == payload["email"]


def test_me_without_token_rejected(client):
    resp = client.get("/auth/me")
    assert resp.status_code in (401, 403)


def test_me_with_invalid_token_rejected(client):
    resp = client.get("/auth/me", headers={"Authorization": "Bearer not-a-valid-token"})
    assert resp.status_code == 401


def test_register_admin_role_rejected(client):
    payload = _register_payload("wannabe-admin@example.com")
    payload["role"] = "admin"
    resp = client.post("/auth/register", json=payload)
    assert resp.status_code == 422


def test_password_is_hashed_not_plaintext(client, db_session):
    payload = _register_payload("hash-check@example.com")
    client.post("/auth/register", json=payload)
    identity = db_session.execute(
        select(AuthIdentity).where(AuthIdentity.subject == payload["email"])
    ).scalar_one()
    assert identity.password_hash != payload["password"]
    assert re.match(r"^\$2[aby]\$", identity.password_hash)


def test_login_rate_limited_after_threshold(client):
    payload = _register_payload("ratelimit@example.com")
    client.post("/auth/register", json=payload)

    # AUTH_RATE_LIMIT mặc định "10/minute" — 10 request đầu vẫn xử lý bình
    # thường (401 vì sai mật khẩu), request thứ 11 phải bị chặn bởi rate-limit.
    for _ in range(10):
        resp = client.post(
            "/auth/login", json={"email": payload["email"], "password": "wrong-password"}
        )
        assert resp.status_code == 401

    blocked = client.post(
        "/auth/login", json={"email": payload["email"], "password": "wrong-password"}
    )
    assert blocked.status_code == 429
