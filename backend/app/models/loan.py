import enum
from datetime import date, datetime, timezone

from sqlalchemy import DateTime, Enum, ForeignKey, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base


class LoanStatus(str, enum.Enum):
    requested = "requested"
    borrowed = "borrowed"
    returned = "returned"
    rejected = "rejected"
    cancelled = "cancelled"


class Loan(Base):
    __tablename__ = "loans"
    __table_args__ = (
        # Thay cho index đơn trên status: composite (status, due_at) vẫn phục
        # vụ tốt query "WHERE status = X" (leftmost prefix) đồng thời tăng tốc
        # thêm câu query "quá hạn" (status='borrowed' AND due_at < hôm nay)
        # dùng trong services/loans.py::list_loans(overdue_only=True).
        Index("ix_loans_status_due_at", "status", "due_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    copy_id: Mapped[int] = mapped_column(
        ForeignKey("copies.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    # SET NULL (không RESTRICT) — cho phép xoá tài khoản đã có lịch sử mượn
    # nếu không còn phiếu nào đang hoạt động (xem services/members.py::
    # has_active_borrowing_activity). "Ai đã mượn" không bị mất khi đó nhờ
    # snapshot member_display_name/member_email/member_code bên dưới, cùng
    # triết lý với AuditLog.actor_display_name/actor_email.
    member_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    # SET NULL — field này chưa từng được đọc/hiển thị ở đâu (chỉ ghi lúc
    # tạo), nên không cần snapshot riêng, chỉ cần không chặn xoá tài khoản.
    requested_by_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    processed_by_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    status: Mapped[LoanStatus] = mapped_column(
        Enum(LoanStatus, name="loan_status", native_enum=False, create_constraint=True, length=20),
        nullable=False,
    )
    requested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )
    borrowed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    due_at: Mapped[date | None] = mapped_column(nullable=True)
    returned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # NULL = chỉ duyệt thủ công (phát hiện nhu cầu đồng thời cho cùng đầu sách,
    # hoặc chưa từng được tính) — xem services/loans.py::compute_auto_approve_at.
    auto_approve_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    auto_approved: Mapped[bool] = mapped_column(default=False, nullable=False)
    member_note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    staff_note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    # Snapshot danh tính người mượn tại thời điểm tạo phiếu — giữ nguyên
    # trong lịch sử kể cả sau khi tài khoản đó bị xoá.
    member_display_name: Mapped[str] = mapped_column(String(255), nullable=False)
    member_email: Mapped[str] = mapped_column(String(255), nullable=False)
    member_code: Mapped[str | None] = mapped_column(String(50), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    copy: Mapped["Copy"] = relationship(back_populates="loans")  # noqa: F821
    member: Mapped["User | None"] = relationship(foreign_keys=[member_user_id])  # noqa: F821
    requested_by: Mapped["User | None"] = relationship(foreign_keys=[requested_by_user_id])  # noqa: F821
    processed_by: Mapped["User | None"] = relationship(foreign_keys=[processed_by_user_id])  # noqa: F821
