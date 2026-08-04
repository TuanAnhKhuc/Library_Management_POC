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


def create_state(link_user_id: int | None = None) -> str:
    """State chống CSRF cho vòng redirect — ký bằng JWT_SECRET sẵn có, không
    cần lưu session/Redis riêng cho 1 nonce dùng 1 lần trong vài phút.

    link_user_id khác None nghĩa đây là flow LIÊN KẾT (người dùng đang đăng
    nhập chủ động thêm identity Keycloak vào tài khoản hiện tại), không phải
    flow đăng nhập thường — giá trị này "đi nhờ" qua suốt vòng redirect
    Keycloak (Keycloak chỉ echo lại đúng state đã nhận, không hiểu nội dung).
    """
    expire = datetime.now(timezone.utc) + timedelta(minutes=10)
    payload = {"typ": _STATE_TYPE, "exp": expire}
    if link_user_id is not None:
        payload["link_user_id"] = link_user_id
    return jwt.encode(payload, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)


def verify_state(state: str) -> dict | None:
    try:
        payload = jwt.decode(state, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM])
    except JWTError:
        return None
    return payload if payload.get("typ") == _STATE_TYPE else None


def build_authorize_url(state: str, *, force_login: bool = False) -> str:
    params_dict = {
        "client_id": settings.OIDC_CLIENT_ID,
        "redirect_uri": settings.OIDC_REDIRECT_URI,
        "response_type": "code",
        "scope": "openid profile email",
        "state": state,
    }
    if force_login:
        # Nếu không có prompt=login, Keycloak tự dùng lại session SSO đang
        # có sẵn trong trình duyệt (nếu có) và bỏ qua luôn màn hình đăng
        # nhập — kể cả khi vừa tạo 1 user Keycloak mới. Với flow LIÊN KẾT,
        # người dùng cần chủ động xác thực đúng danh tính Keycloak họ muốn
        # gắn vào tài khoản hiện tại, không được để Keycloak tự chọn hộ.
        params_dict["prompt"] = "login"
    params = httpx.QueryParams(params_dict)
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
    try:
        # ix_users_email là unique INDEX thường (không phải deferred
        # constraint) — UniqueViolation nổ ra NGAY tại flush() này, không
        # đợi tới commit() cuối hàm. Bọc try/except ở đây (không phải quanh
        # commit như trước) mới thực sự bắt được IntegrityError; nếu không
        # nó thoát thẳng ra ngoài find_or_create_user() thành IntegrityError
        # thô, vượt qua luôn except OIDCError ở oidc_callback.
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        # Email trùng với tài khoản local đã có sẵn — không tự động gộp tài
        # khoản (rủi ro chiếm quyền nếu email Keycloak chưa được xác minh).
        # Người dùng đã đăng nhập local có thể tự liên kết qua trang Tài
        # khoản (link_identity_to_user), không cần admin can thiệp.
        raise OIDCError(
            f"Email {email} đã có tài khoản local — hãy đăng nhập bằng mật khẩu, "
            "sau đó vào trang Tài khoản để liên kết Keycloak."
        ) from exc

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
    db.commit()
    db.refresh(user)
    return user


def link_identity_to_user(db: Session, *, user_id: int, claims: dict) -> User:
    """Gắn thêm identity Keycloak vào 1 User ĐANG có sẵn (đang đăng nhập) —
    khác find_or_create_user() ở chỗ không bao giờ tự tạo User mới, chỉ tạo
    thêm 1 AuthIdentity nếu chưa từng gắn. Idempotent: gọi lại nhiều lần với
    cùng subject+user_id không lỗi, không tạo trùng (không có unique
    constraint trên user_id, xem models/user.py — 1 User có cả identity
    local lẫn oidc là hợp lệ theo thiết kế)."""
    subject = claims["sub"]
    identity = db.execute(
        select(AuthIdentity).where(
            AuthIdentity.provider == AuthProviderType.oidc,
            AuthIdentity.subject == subject,
        )
    ).scalar_one_or_none()

    if identity is not None:
        if identity.user_id != user_id:
            raise OIDCError("Tài khoản Keycloak này đã được liên kết với người dùng khác.")
        return identity.user

    user = db.get(User, user_id)
    if user is None:
        raise OIDCError("Không tìm thấy tài khoản để liên kết.")

    db.add(
        AuthIdentity(
            user_id=user_id,
            provider=AuthProviderType.oidc,
            subject=subject,
            password_hash=None,
        )
    )
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        # Race hiếm: 2 request link cùng subject gần như đồng thời, cả 2 đều
        # qua được SELECT check ở trên trước khi request kia commit.
        raise OIDCError("Tài khoản Keycloak này đã được liên kết với người dùng khác.") from exc
    db.refresh(user)
    return user
