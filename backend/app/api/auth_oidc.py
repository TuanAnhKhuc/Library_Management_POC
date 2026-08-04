from urllib.parse import quote

from fastapi import APIRouter, Depends, Query
from fastapi.responses import RedirectResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.oidc import (
    OIDCError,
    build_authorize_url,
    create_state,
    exchange_code_for_tokens,
    find_or_create_user,
    link_identity_to_user,
    verify_id_token,
    verify_state,
)
from app.auth.service import create_access_token, get_current_user
from app.core.config import settings
from app.deps import get_db
from app.models.user import AuthIdentity, AuthProviderType, User

router = APIRouter(prefix="/auth/oidc", tags=["auth"])


class OidcAuthorizeUrlOut(BaseModel):
    authorize_url: str


class OidcStatusOut(BaseModel):
    linked: bool


@router.get("/login")
def oidc_login() -> RedirectResponse:
    state = create_state()
    return RedirectResponse(build_authorize_url(state), status_code=307)


@router.get("/link", response_model=OidcAuthorizeUrlOut)
def oidc_link(current_user: User = Depends(get_current_user)) -> OidcAuthorizeUrlOut:
    # Trả JSON (không redirect trực tiếp) vì đây là request có xác thực
    # (Authorization: Bearer) — browser điều hướng bằng window.location/<a
    # href> không gắn được header, nên frontend phải fetch() lấy URL này rồi
    # mới tự window.location.href sang đó.
    state = create_state(link_user_id=current_user.id)
    return OidcAuthorizeUrlOut(authorize_url=build_authorize_url(state, force_login=True))


@router.get("/status", response_model=OidcStatusOut)
def oidc_status(
    current_user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> OidcStatusOut:
    linked = db.execute(
        select(AuthIdentity).where(
            AuthIdentity.provider == AuthProviderType.oidc,
            AuthIdentity.user_id == current_user.id,
        )
    ).first()
    return OidcStatusOut(linked=linked is not None)


@router.get("/callback")
def oidc_callback(
    code: str = Query(...), state: str = Query(...), db: Session = Depends(get_db)
) -> RedirectResponse:
    def _error_redirect(message: str) -> RedirectResponse:
        # Redirect về app kèm ?error= thay vì raise ConflictError (JSON 409
        # thô) — request này đang giữa vòng redirect từ Keycloak, raise ở
        # đây sẽ làm trình duyệt kẹt lại ở trang lỗi JSON, không quay lại
        # app được. Áp dụng cho cả flow đăng nhập lẫn flow liên kết tài khoản.
        return RedirectResponse(
            f"{settings.OIDC_FRONTEND_CALLBACK_URL}?error={quote(message)}", status_code=307
        )

    payload = verify_state(state)
    if payload is None:
        return _error_redirect("Phiên đăng nhập Keycloak không hợp lệ hoặc đã hết hạn, thử lại.")

    link_user_id = payload.get("link_user_id")
    try:
        tokens = exchange_code_for_tokens(code)
        claims = verify_id_token(tokens["id_token"])
        if link_user_id is not None:
            user = link_identity_to_user(db, user_id=link_user_id, claims=claims)
        else:
            user = find_or_create_user(db, claims)
    except OIDCError as exc:
        return _error_redirect(str(exc))

    access_token = create_access_token(user.id)
    linked_suffix = "&linked=1" if link_user_id is not None else ""
    return RedirectResponse(
        f"{settings.OIDC_FRONTEND_CALLBACK_URL}?token={access_token}{linked_suffix}",
        status_code=307,
    )
