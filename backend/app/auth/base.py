from abc import ABC, abstractmethod

from sqlalchemy.orm import Session

from app.models.user import MemberType, User, UserRole


class AuthProvider(ABC):
    """Cổng xác thực. Mỗi cách chứng minh danh tính (local password, và sau này
    OIDC/LDAP) implement interface này và đăng ký trong app/auth/service.py.
    Route và phần còn lại của hệ thống chỉ gọi qua interface này nên thêm
    provider mới không cần sửa code cũ.
    """

    @abstractmethod
    def register(
        self,
        db: Session,
        *,
        email: str,
        password: str,
        display_name: str,
        role: UserRole,
        member_type: MemberType | None = None,
    ) -> User: ...

    @abstractmethod
    def authenticate(self, db: Session, *, email: str, password: str) -> User | None: ...
