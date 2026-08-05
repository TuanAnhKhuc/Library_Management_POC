from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import ConflictError
from app.models.catalog import Copy
from app.models.loan import Loan, LoanStatus
from app.models.user import MemberStatus, User

ACTIVE_LOAN_STATUSES = (LoanStatus.requested, LoanStatus.borrowed)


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
