from passlib.context import CryptContext
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.base import AuthProvider
from app.models.user import (
    AuthIdentity,
    AuthProviderType,
    MemberProfile,
    MemberType,
    User,
    UserRole,
)

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


class EmailAlreadyRegistered(Exception):
    pass


class LocalAuthProvider(AuthProvider):
    def register(
        self,
        db: Session,
        *,
        email: str,
        password: str,
        display_name: str,
        role: UserRole,
        member_type: MemberType | None = None,
    ) -> User:
        existing = db.execute(
            select(AuthIdentity).where(
                AuthIdentity.provider == AuthProviderType.local,
                AuthIdentity.subject == email,
            )
        ).scalar_one_or_none()
        if existing is not None:
            raise EmailAlreadyRegistered(email)

        user = User(email=email, display_name=display_name, role=role)
        db.add(user)
        db.flush()

        db.add(
            AuthIdentity(
                user_id=user.id,
                provider=AuthProviderType.local,
                subject=email,
                password_hash=pwd_context.hash(password),
            )
        )

        if role in (UserRole.student, UserRole.staff):
            db.add(
                MemberProfile(
                    user_id=user.id,
                    member_code=f"{role.value.upper()}{user.id:06d}",
                    member_type=member_type or MemberType(role.value),
                )
            )

        db.commit()
        db.refresh(user)
        return user

    def authenticate(self, db: Session, *, email: str, password: str) -> User | None:
        identity = db.execute(
            select(AuthIdentity).where(
                AuthIdentity.provider == AuthProviderType.local,
                AuthIdentity.subject == email,
            )
        ).scalar_one_or_none()
        if identity is None or identity.password_hash is None:
            return None
        if not pwd_context.verify(password, identity.password_hash):
            return None
        return identity.user
