import enum
from datetime import datetime, timezone

from sqlalchemy import CheckConstraint, DateTime, Enum, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base

# native_enum=False + create_constraint=True: lưu enum dưới dạng VARCHAR + CHECK
# thay vì tạo native Postgres ENUM type — thêm giá trị mới sau này chỉ cần đổi
# CHECK constraint (1 migration bình thường), không cần ALTER TYPE (không chạy
# được trong transaction, không rollback được, rất rủi ro khi bảng đã có dữ liệu).


class UserRole(str, enum.Enum):
    admin = "admin"
    librarian = "librarian"
    student = "student"
    staff = "staff"


class AuthProviderType(str, enum.Enum):
    local = "local"
    oidc = "oidc"
    # ldap: thêm khi thực sự triển khai, xem app/auth/base.py


class MemberType(str, enum.Enum):
    student = "student"
    staff = "staff"
    faculty = "faculty"


class MemberStatus(str, enum.Enum):
    active = "active"
    suspended = "suspended"


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    display_name: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[UserRole] = mapped_column(
        Enum(UserRole, name="user_role", native_enum=False, create_constraint=True, length=20),
        nullable=False,
    )
    is_active: Mapped[bool] = mapped_column(default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    # Cấp quyền tạm thời có hạn (vd đổi Librarian -> Admin trong 1h để test) —
    # role gốc ở cột `role` phía trên KHÔNG đổi, chỉ effective_role bị ảnh
    # hưởng. Không cần job nền revert: role được đọc tươi mỗi request
    # (get_current_user), nên chỉ cần so sánh temp_role_expires_at với thời
    # điểm hiện tại lúc đọc — giống cách AutoApproveBadge đếm ngược ở
    # frontend, không cần mutate DB khi hết hạn.
    temp_role: Mapped[UserRole | None] = mapped_column(
        Enum(UserRole, name="user_temp_role", native_enum=False, create_constraint=True, length=20),
        nullable=True,
    )
    temp_role_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    temp_role_granted_by_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )

    auth_identities: Mapped[list["AuthIdentity"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    member_profile: Mapped["MemberProfile | None"] = relationship(
        back_populates="user", cascade="all, delete-orphan", uselist=False
    )
    temp_role_granted_by: Mapped["User | None"] = relationship(
        remote_side="User.id", foreign_keys=[temp_role_granted_by_user_id]
    )

    @property
    def effective_role(self) -> UserRole:
        if (
            self.temp_role is not None
            and self.temp_role_expires_at is not None
            and self.temp_role_expires_at > datetime.now(timezone.utc)
        ):
            return self.temp_role
        return self.role


class AuthIdentity(Base):
    __tablename__ = "auth_identities"
    __table_args__ = (UniqueConstraint("provider", "subject", name="uq_auth_identity_provider_subject"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    provider: Mapped[AuthProviderType] = mapped_column(
        Enum(
            AuthProviderType,
            name="auth_provider_type",
            native_enum=False,
            create_constraint=True,
            length=20,
        ),
        nullable=False,
    )
    subject: Mapped[str] = mapped_column(String(255), nullable=False)
    password_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    user: Mapped["User"] = relationship(back_populates="auth_identities")


class MemberProfile(Base):
    __tablename__ = "member_profiles"
    __table_args__ = (CheckConstraint("borrow_limit > 0", name="ck_member_profiles_borrow_limit_positive"),)

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    member_code: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    member_type: Mapped[MemberType] = mapped_column(
        Enum(MemberType, name="member_type", native_enum=False, create_constraint=True, length=20),
        nullable=False,
    )
    borrow_limit: Mapped[int] = mapped_column(Integer, default=5, nullable=False)
    status: Mapped[MemberStatus] = mapped_column(
        Enum(
            MemberStatus,
            name="member_status",
            native_enum=False,
            create_constraint=True,
            length=20,
        ),
        default=MemberStatus.active,
        nullable=False,
    )

    user: Mapped["User"] = relationship(back_populates="member_profile")
