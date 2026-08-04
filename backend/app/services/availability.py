from sqlalchemy import func, select

from app.models.catalog import Copy, CopyStatus, DigitalResource, Item
from app.models.loan import Loan, LoanStatus


def total_copies_subquery():
    return (
        select(func.count(Copy.id)).where(Copy.item_id == Item.id).correlate(Item).scalar_subquery()
    )


def available_copies_subquery():
    return (
        select(func.count(Copy.id))
        .where(Copy.item_id == Item.id, Copy.status == CopyStatus.available)
        .correlate(Item)
        .scalar_subquery()
    )


def has_digital_subquery():
    return (
        select(func.count(DigitalResource.id))
        .where(DigitalResource.item_id == Item.id)
        .correlate(Item)
        .scalar_subquery()
    )


def borrow_count_subquery():
    """Số lượt mượn thật sự đã xảy ra (đã giao hoặc đã trả) — dùng để xếp hạng
    "sách phổ biến" trên trang chủ, cùng khái niệm với AUTO_APPROVE_POPULARITY_*
    ở services/loans.py."""
    return (
        select(func.count(Loan.id))
        .select_from(Loan)
        .join(Copy, Loan.copy_id == Copy.id)
        .where(Copy.item_id == Item.id, Loan.status.in_((LoanStatus.borrowed, LoanStatus.returned)))
        .correlate(Item)
        .scalar_subquery()
    )
