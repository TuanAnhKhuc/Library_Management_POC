import enum
from datetime import datetime, timezone

from sqlalchemy import DateTime, Enum, ForeignKey, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base


class ReservationStatus(str, enum.Enum):
    waiting = "waiting"
    ready = "ready"
    fulfilled = "fulfilled"
    cancelled = "cancelled"
    expired = "expired"


class Reservation(Base):
    __tablename__ = "reservations"
    __table_args__ = (Index("ix_reservations_item_status", "item_id", "status"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    item_id: Mapped[int] = mapped_column(
        ForeignKey("items.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    # SET NULL (không RESTRICT) — cho phép xoá tài khoản có lịch sử đặt trước
    # đã kết thúc, miễn không còn Reservation nào đang hoạt động (xem
    # services/members.py::has_active_borrowing_activity). "Ai đã đặt trước"
    # không mất nhờ snapshot 3 cột member_* bên dưới.
    member_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    status: Mapped[ReservationStatus] = mapped_column(
        Enum(
            ReservationStatus,
            name="reservation_status",
            native_enum=False,
            create_constraint=True,
            length=20,
        ),
        nullable=False,
    )
    # Dùng để tính vị trí hàng đợi động (FIFO) — xem
    # services/reservations.py::_queue_position. Không lưu cột "position"
    # riêng để tránh lệch dữ liệu khi có người huỷ/hết hạn ở giữa hàng.
    requested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )
    # Chỉ có giá trị khi status=ready — bản sao đang được giữ riêng cho người này.
    held_copy_id: Mapped[int | None] = mapped_column(
        ForeignKey("copies.id", ondelete="SET NULL"), nullable=True
    )
    ready_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    pickup_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    fulfilled_loan_id: Mapped[int | None] = mapped_column(
        ForeignKey("loans.id", ondelete="SET NULL"), nullable=True
    )
    # Snapshot danh tính người đặt trước tại thời điểm tạo — giữ nguyên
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

    item: Mapped["Item"] = relationship()  # noqa: F821
    member: Mapped["User | None"] = relationship()  # noqa: F821
    held_copy: Mapped["Copy | None"] = relationship()  # noqa: F821
    fulfilled_loan: Mapped["Loan | None"] = relationship()  # noqa: F821
