from datetime import datetime, timedelta, timezone

import httpx
from jose import JWTError, jwt
from joserfc import jwt as joserfc_jwt
from joserfc.jwk import KeySet
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.user import AuthIdentity, AuthProviderType, MemberProfile, MemberType, User, UserRole

# Keycloak luôn phục vụ 3 endpoint này ở đường dẫn cố định dưới mỗi realm —
# không cần round-trip discovery (.well-known/openid-configuration) thêm cho
# một quy mô POC chỉ nói chuyện với đúng 1 IdP đã biết trước.
_AUTHORIZE_PATH = "/protocol/openid-connect/auth"
_TOKEN_PATH = "/protocol/openid-connect/token"
_JWKS_PATH = "/protocol/openid-connect/certs"

_STATE_TYPE = "oidc_state"


class OIDCError(Exception):
    pass


def create_state() -> str:
    """State chống CSRF cho vòng redirect — ký bằng JWT_SECRET sẵn có, không
    cần lưu session/Redis riêng cho 1 nonce dùng 1 lần trong vài phút."""
    expire = datetime.now(timezone.utc) + timedelta(minutes=10)
    return jwt.encode({"typ": _STATE_TYPE, "exp": expire}, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)


def verify_state(state: str) -> bool:
    try:
        payload = jwt.decode(state, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM])
    except JWTError:
        return False
    return payload.get("typ") == _STATE_TYPE


def build_authorize_url(state: str) -> str:
    params = httpx.QueryParams(
        {
            "client_id": settings.OIDC_CLIENT_ID,
            "redirect_uri": settings.OIDC_REDIRECT_URI,
            "response_type": "code",
            "scope": "openid profile email",
            "state": state,
        }
    )
    return f"{settings.OIDC_ISSUER_URL}{_AUTHORIZE_PATH}?{params}"


def exchange_code_for_tokens(code: str) -> dict:
    resp = httpx.post(
        f"{settings.OIDC_INTERNAL_ISSUER_URL}{_TOKEN_PATH}",
        data={
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": settings.OIDC_REDIRECT_URI,
            "client_id": settings.OIDC_CLIENT_ID,
            "client_secret": settings.OIDC_CLIENT_SECRET,
        },
        timeout=10,
    )
    if resp.status_code != 200:
        raise OIDCError(f"Đổi code lấy token thất bại: {resp.status_code} {resp.text}")
    return resp.json()


def verify_id_token(id_token: str) -> dict:
    jwks_resp = httpx.get(f"{settings.OIDC_INTERNAL_ISSUER_URL}{_JWKS_PATH}", timeout=10)
    jwks_resp.raise_for_status()
    key_set = KeySet.import_key_set(jwks_resp.json())

    token = joserfc_jwt.decode(id_token, key_set)
    claims = token.claims

    if claims.get("iss") != settings.OIDC_ISSUER_URL:
        raise OIDCError(f"iss không khớp: {claims.get('iss')!r}")
    aud = claims.get("aud")
    aud_list = aud if isinstance(aud, list) else [aud]
    if settings.OIDC_CLIENT_ID not in aud_list and claims.get("azp") != settings.OIDC_CLIENT_ID:
        raise OIDCError("aud/azp không khớp OIDC_CLIENT_ID")
    exp = claims.get("exp")
    if exp is None or datetime.now(timezone.utc).timestamp() > exp:
        raise OIDCError("ID token đã hết hạn")

    return claims


def find_or_create_user(db: Session, claims: dict) -> User:
    """Tra AuthIdentity(provider=oidc, subject=<sub Keycloak>); chưa có thì
    tự tạo User role student (mirror LocalAuthProvider.register cho
    student/staff, app/auth/local.py:55-62) — không bao giờ tự phong
    admin/librarian qua đăng nhập ngoài, khớp chính sách tự đăng ký local."""
    subject = claims["sub"]
    identity = db.execute(
        select(AuthIdentity).where(
            AuthIdentity.provider == AuthProviderType.oidc,
            AuthIdentity.subject == subject,
        )
    ).scalar_one_or_none()
    if identity is not None:
        return identity.user

    email = claims.get("email") or f"{subject}@oidc.local"
    display_name = claims.get("name") or email

    user = User(email=email, display_name=display_name, role=UserRole.student)
    db.add(user)
    db.flush()

    db.add(
        AuthIdentity(
            user_id=user.id,
            provider=AuthProviderType.oidc,
            subject=subject,
            password_hash=None,
        )
    )
    db.add(
        MemberProfile(
            user_id=user.id,
            member_code=f"STUDENT{user.id:06d}",
            member_type=MemberType.student,
        )
    )
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        # Email trùng với tài khoản local đã có sẵn — không tự động gộp tài
        # khoản (rủi ro chiếm quyền nếu email Keycloak chưa được xác minh),
        # báo lỗi rõ ràng thay vì để lộ ra IntegrityError thô.
        raise OIDCError(
            f"Email {email} đã có tài khoản local — hãy liên hệ admin để liên kết thủ công."
        ) from exc
    db.refresh(user)
    return user
