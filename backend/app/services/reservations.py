from datetime import datetime, timedelta, timezone

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.core.config import settings
from app.core.errors import ConflictError, NotFoundError
from app.models.catalog import Copy, CopyStatus, Item
from app.models.loan import Loan, LoanStatus
from app.models.reservation import Reservation, ReservationStatus
from app.models.user import MemberProfile, User
from app.services.audit import log_action
from app.services.members import check_borrow_limit, check_no_duplicate_active_loan, require_active_member

_ACTIVE_STATUSES = (ReservationStatus.waiting, ReservationStatus.ready)

_EAGER_LOAD = (
    joinedload(Reservation.item),
    joinedload(Reservation.member).joinedload(User.member_profile),
    joinedload(Reservation.held_copy),
)


def get_reservation_or_404(db: Session, reservation_id: int) -> Reservation:
    reservation = db.get(Reservation, reservation_id)
    if reservation is None:
        raise NotFoundError("Reservation not found")
    return reservation


def queue_position(db: Session, *, item_id: int, requested_at: datetime) -> int:
    """Vị trí trong hàng đợi tính động (FIFO theo requested_at) — không lưu
    cột riêng để tránh lệch dữ liệu khi có người huỷ/hết hạn ở giữa hàng."""
    ahead = db.execute(
        select(func.count(Reservation.id)).where(
            Reservation.item_id == item_id,
            Reservation.status.in_(_ACTIVE_STATUSES),
            Reservation.requested_at < requested_at,
        )
    ).scalar_one()
    return ahead + 1


def offer_copy_to_next_in_queue(db: Session, *, item_id: int, copy: Copy) -> None:
    """Copy vừa trống ra (trả sách, huỷ/hết hạn giữ chỗ) — nếu có ai đang chờ
    đầu hàng đợi cho Item này thì giữ ngay copy cho họ (status=ready) thay vì
    để available. Caller phải tự set copy.status=available TRƯỚC khi gọi hàm
    này; hàm chỉ override lại thành on_hold khi có người nhận. Không tự
    commit — dùng chung transaction với hành động gọi nó."""
    next_in_line = db.execute(
        select(Reservation)
        .where(Reservation.item_id == item_id, Reservation.status == ReservationStatus.waiting)
        .order_by(Reservation.requested_at)
        .limit(1)
        .with_for_update(skip_locked=True)
    ).scalar_one_or_none()
    if next_in_line is None:
        return

    now = datetime.now(timezone.utc)
    next_in_line.status = ReservationStatus.ready
    next_in_line.held_copy_id = copy.id
    next_in_line.ready_at = now
    next_in_line.pickup_expires_at = now + timedelta(hours=settings.RESERVATION_PICKUP_HOURS)
    copy.status = CopyStatus.on_hold


def create_reservation(db: Session, *, member: User, item_id: int) -> Reservation:
    if db.get(Item, item_id) is None:
        raise NotFoundError("Item not found")

    require_active_member(member)
    check_borrow_limit(db, member)
    check_no_duplicate_active_loan(db, member.id, item_id)

    available_exists = db.execute(
        select(Copy.id).where(Copy.item_id == item_id, Copy.status == CopyStatus.available).limit(1)
    ).first()
    if available_exists is not None:
        raise ConflictError("Còn bản sao trống — hãy mượn trực tiếp thay vì đặt trước")

    duplicate = db.execute(
        select(Reservation).where(
            Reservation.item_id == item_id,
            Reservation.member_user_id == member.id,
            Reservation.status.in_(_ACTIVE_STATUSES),
        )
    ).first()
    if duplicate is not None:
        raise ConflictError("Bạn đã có yêu cầu đặt trước đang xử lý cho tài liệu này")

    reservation = Reservation(
        item_id=item_id,
        member_user_id=member.id,
        status=ReservationStatus.waiting,
        member_display_name=member.display_name,
        member_email=member.email,
        member_code=member.member_profile.member_code if member.member_profile else None,
    )
    db.add(reservation)
    db.commit()
    db.refresh(reservation)
    return reservation


def maybe_expire_reservation(db: Session, reservation: Reservation) -> Reservation:
    """Gọi tại các điểm đọc — nếu hạn lấy sách đã qua mà chưa được staff xác
    nhận, tự chuyển expired và nhường bản sao cho người kế tiếp trong hàng.
    Lazy-check, không cần scheduler nền — cùng pattern với
    loans.py::maybe_auto_approve."""
    if reservation.status != ReservationStatus.ready or reservation.pickup_expires_at is None:
        return reservation

    now = datetime.now(timezone.utc)
    if reservation.pickup_expires_at > now:
        return reservation

    copy = reservation.held_copy
    reservation.status = ReservationStatus.expired
    if copy is not None:
        copy.status = CopyStatus.available
        offer_copy_to_next_in_queue(db, item_id=reservation.item_id, copy=copy)
    db.commit()
    db.refresh(reservation)
    return reservation


def cancel_reservation(db: Session, *, reservation_id: int) -> Reservation:
    reservation = get_reservation_or_404(db, reservation_id)
    if reservation.status not in _ACTIVE_STATUSES:
        raise ConflictError("Chỉ có thể huỷ khi đang chờ hoặc đang được giữ chỗ")

    was_ready = reservation.status == ReservationStatus.ready
    held_copy = reservation.held_copy
    reservation.status = ReservationStatus.cancelled
    if was_ready and held_copy is not None:
        held_copy.status = CopyStatus.available
        offer_copy_to_next_in_queue(db, item_id=reservation.item_id, copy=held_copy)
    db.commit()
    db.refresh(reservation)
    return reservation


def fulfill_reservation(db: Session, *, staff: User, reservation_id: int) -> Loan:
    reservation = get_reservation_or_404(db, reservation_id)
    reservation = maybe_expire_reservation(db, reservation)
    if reservation.status != ReservationStatus.ready:
        raise ConflictError("Yêu cầu đặt trước này không ở trạng thái sẵn sàng để lấy")

    member = db.get(User, reservation.member_user_id)
    require_active_member(member)
    check_borrow_limit(db, member)

    copy = reservation.held_copy
    now = datetime.now(timezone.utc)
    loan = Loan(
        copy_id=copy.id,
        member_user_id=member.id,
        requested_by_user_id=member.id,
        processed_by_user_id=staff.id,
        status=LoanStatus.borrowed,
        borrowed_at=now,
        due_at=now.date() + timedelta(days=settings.LOAN_PERIOD_DAYS),
        member_display_name=member.display_name,
        member_email=member.email,
        member_code=member.member_profile.member_code if member.member_profile else None,
    )
    db.add(loan)
    db.flush()

    copy.status = CopyStatus.borrowed
    reservation.status = ReservationStatus.fulfilled
    reservation.fulfilled_loan_id = loan.id

    log_action(
        db, staff, "reservation.fulfill", target_type="reservation", target_id=reservation.id,
        detail=f"barcode {copy.barcode} -> member #{member.id}",
    )
    db.commit()
    db.refresh(loan)
    return loan


def list_my_reservations(
    db: Session, *, member_user_id: int, status: ReservationStatus | None = None
) -> list[Reservation]:
    conditions = [Reservation.member_user_id == member_user_id]
    if status is not None:
        conditions.append(Reservation.status == status)
    stmt = (
        select(Reservation)
        .options(*_EAGER_LOAD)
        .where(*conditions)
        .order_by(Reservation.requested_at.desc())
    )
    return list(db.execute(stmt).unique().scalars())


def list_reservations(
    db: Session,
    *,
    item_id: int | None = None,
    status: ReservationStatus | None = None,
    item_q: str | None = None,
    member_q: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[Reservation], int]:
    conditions = []
    if item_id is not None:
        conditions.append(Reservation.item_id == item_id)
    if status is not None:
        conditions.append(Reservation.status == status)
    if item_q:
        conditions.append(Item.title.ilike(f"%{item_q}%"))
    if member_q:
        pattern = f"%{member_q}%"
        conditions.append(
            or_(
                User.display_name.ilike(pattern),
                User.email.ilike(pattern),
                MemberProfile.member_code.ilike(pattern),
            )
        )

    def _apply_joins(stmt):
        if item_q:
            stmt = stmt.join(Item, Reservation.item_id == Item.id)
        if member_q:
            stmt = stmt.join(User, Reservation.member_user_id == User.id).outerjoin(
                MemberProfile, MemberProfile.user_id == User.id
            )
        return stmt

    total = db.execute(_apply_joins(select(func.count(Reservation.id))).where(*conditions)).scalar_one()

    stmt = (
        _apply_joins(select(Reservation))
        .options(*_EAGER_LOAD)
        .where(*conditions)
        .order_by(Reservation.requested_at)
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    rows = list(db.execute(stmt).unique().scalars())
    return rows, total
