from datetime import datetime, timedelta, timezone

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from sqlalchemy.orm import Session

from app.auth.base import AuthProvider
from app.auth.local import LocalAuthProvider
from app.core.config import settings
from app.deps import get_db
from app.models.user import User, UserRole

_PROVIDERS: dict[str, AuthProvider] = {
    "local": LocalAuthProvider(),
    # "ldap": LDAPAuthProvider() -> thêm khi triển khai thật, xem
    # app/auth/base.py cho interface cần implement.
    #
    # OIDC (Keycloak) KHÔNG nằm trong dict này: interface AuthProvider ở
    # trên chỉ hợp cho xác thực đồng bộ kiểu email/password, không hợp flow
    # redirect (authorization code) của OIDC — xem app/auth/oidc.py +
    # app/api/auth_oidc.py, chạy song song với local qua router riêng thay
    # vì ép vào _PROVIDERS/AUTH_PROVIDER switch.
}


def get_auth_provider() -> AuthProvider:
    try:
        return _PROVIDERS[settings.AUTH_PROVIDER]
    except KeyError as exc:
        raise RuntimeError(f"Unknown AUTH_PROVIDER: {settings.AUTH_PROVIDER}") from exc


def create_access_token(user_id: int) -> str:
    expire = datetime.now(timezone.utc) + timedelta(minutes=settings.JWT_EXPIRE_MINUTES)
    payload = {"sub": str(user_id), "exp": expire}
    return jwt.encode(payload, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)


_bearer_scheme = HTTPBearer()


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(_bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(
            credentials.credentials, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM]
        )
        user_id = payload.get("sub")
        if user_id is None:
            raise credentials_exception
    except JWTError as exc:
        raise credentials_exception from exc

    user = db.get(User, int(user_id))
    if user is None or not user.is_active:
        raise credentials_exception
    return user


def require_roles(*roles: UserRole):
    """Dependency factory dùng cho route cần giới hạn quyền, vd:
    Depends(require_roles(UserRole.admin, UserRole.librarian))."""

    def _check(current_user: User = Depends(get_current_user)) -> User:
        if current_user.effective_role not in roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient permissions"
            )
        return current_user

    return _check
