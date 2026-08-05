from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import ConflictError
from app.models.catalog import Copy
from app.models.loan import Loan, LoanStatus
from app.models.reservation import Reservation, ReservationStatus
from app.models.user import MemberStatus, User

ACTIVE_LOAN_STATUSES = (LoanStatus.requested, LoanStatus.borrowed)
# Import trực tiếp app.models.reservation (không phải services/reservations.py)
# để tránh vòng lặp import — services/reservations.py đã import ngược các
# hàm trong module này.
ACTIVE_RESERVATION_STATUSES = (ReservationStatus.waiting, ReservationStatus.ready)


def require_active_member(member: User) -> None:
    profile = member.member_profile
    if profile is None:
        raise ConflictError("User is not a borrowing member")
    if profile.status != MemberStatus.active:
        raise ConflictError("Member account is suspended")


def check_borrow_limit(db: Session, member: User) -> None:
    profile = member.member_profile
    active_count = db.execute(
        select(func.count(Loan.id)).where(
            Loan.member_user_id == member.id, Loan.status.in_(ACTIVE_LOAN_STATUSES)
        )
    ).scalar_one()
    if active_count >= profile.borrow_limit:
        raise ConflictError("Đã đạt giới hạn số sách được mượn")


def check_no_duplicate_active_loan(db: Session, member_user_id: int, item_id: int) -> None:
    existing = db.execute(
        select(Loan)
        .join(Copy, Loan.copy_id == Copy.id)
        .where(
            Loan.member_user_id == member_user_id,
            Copy.item_id == item_id,
            Loan.status.in_(ACTIVE_LOAN_STATUSES),
        )
    ).first()
    if existing is not None:
        raise ConflictError("Bạn đã có phiếu mượn đang xử lý cho tài liệu này")


def has_active_borrowing_activity(db: Session, user_id: int) -> bool:
    """Dùng để quyết định có cho xoá cứng tài khoản hay không — chỉ chặn khi
    còn phiếu mượn/đặt trước ĐANG XỬ LÝ, không chặn lịch sử đã kết thúc
    (returned/rejected/cancelled/fulfilled/expired)."""
    active_loan = db.execute(
        select(Loan.id)
        .where(Loan.member_user_id == user_id, Loan.status.in_(ACTIVE_LOAN_STATUSES))
        .limit(1)
    ).first()
    if active_loan is not None:
        return True

    active_reservation = db.execute(
        select(Reservation.id)
        .where(
            Reservation.member_user_id == user_id,
            Reservation.status.in_(ACTIVE_RESERVATION_STATUSES),
        )
        .limit(1)
    ).first()
    return active_reservation is not None
