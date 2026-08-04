from fastapi import APIRouter, Depends, Query
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.auth.oidc import (
    OIDCError,
    build_authorize_url,
    create_state,
    exchange_code_for_tokens,
    find_or_create_user,
    verify_id_token,
    verify_state,
)
from app.auth.service import create_access_token
from app.core.config import settings
from app.core.errors import ConflictError
from app.deps import get_db

router = APIRouter(prefix="/auth/oidc", tags=["auth"])


@router.get("/login")
def oidc_login() -> RedirectResponse:
    state = create_state()
    return RedirectResponse(build_authorize_url(state), status_code=307)


@router.get("/callback")
def oidc_callback(
    code: str = Query(...), state: str = Query(...), db: Session = Depends(get_db)
) -> RedirectResponse:
    if not verify_state(state):
        raise ConflictError("Phiên đăng nhập Keycloak không hợp lệ hoặc đã hết hạn, thử lại.")

    try:
        tokens = exchange_code_for_tokens(code)
        claims = verify_id_token(tokens["id_token"])
        user = find_or_create_user(db, claims)
    except OIDCError as exc:
        raise ConflictError(str(exc)) from exc

    access_token = create_access_token(user.id)
    return RedirectResponse(
        f"{settings.OIDC_FRONTEND_CALLBACK_URL}?token={access_token}", status_code=307
    )
