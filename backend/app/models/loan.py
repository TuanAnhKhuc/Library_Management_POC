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
    member_user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    requested_by_user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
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
    member: Mapped["User"] = relationship(foreign_keys=[member_user_id])  # noqa: F821
    requested_by: Mapped["User"] = relationship(foreign_keys=[requested_by_user_id])  # noqa: F821
    processed_by: Mapped["User | None"] = relationship(foreign_keys=[processed_by_user_id])  # noqa: F821
