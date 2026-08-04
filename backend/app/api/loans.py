from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.auth.service import get_current_user, require_roles
from app.deps import get_db
from app.models.loan import Loan, LoanStatus
from app.models.user import User, UserRole
from app.schemas.loan import (
    LoanCopySummary,
    LoanCreateRequest,
    LoanItemSummary,
    LoanListResponse,
    LoanMemberSummary,
    LoanOut,
    LoanPendingSummary,
    LoanProcessedBySummary,
    LoanRejectRequest,
    LoanReturnRequest,
    LoanWalkinCreate,
)
from app.services import loans as loan_service

router = APIRouter(prefix="/loans", tags=["loans"])

_borrower_roles = require_roles(UserRole.student, UserRole.staff)
_staff_roles = require_roles(UserRole.admin, UserRole.librarian)


def _to_loan_out(loan: Loan) -> LoanOut:
    is_overdue = loan.status == LoanStatus.borrowed and loan.due_at is not None and loan.due_at < date.today()
    return LoanOut(
        id=loan.id,
        status=loan.status,
        item=LoanItemSummary.model_validate(loan.copy.item),
        book_copy=LoanCopySummary.model_validate(loan.copy),
        member=LoanMemberSummary(
            user_id=loan.member.id,
            display_name=loan.member.display_name,
            member_code=loan.member.member_profile.member_code if loan.member.member_profile else "",
        ),
        requested_at=loan.requested_at,
        borrowed_at=loan.borrowed_at,
        due_at=loan.due_at,
        returned_at=loan.returned_at,
        is_overdue=is_overdue,
        member_note=loan.member_note,
        staff_note=loan.staff_note,
        auto_approve_at=loan.auto_approve_at,
        auto_approved=loan.auto_approved,
        processed_by=LoanProcessedBySummary(
            user_id=loan.processed_by.id,
            display_name=loan.processed_by.display_name,
            role=loan.processed_by.role,
        )
        if loan.processed_by is not None
        else None,
    )


@router.post("/request", response_model=LoanOut, status_code=status.HTTP_201_CREATED)
def request_loan(
    body: LoanCreateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(_borrower_roles),
) -> LoanOut:
    loan = loan_service.request_loan(db, member=current_user, item_id=body.item_id, note=body.note)
    return _to_loan_out(loan)


@router.post("/walkin", response_model=LoanOut, status_code=status.HTTP_201_CREATED)
def create_walkin_loan(
    body: LoanWalkinCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(_staff_roles),
) -> LoanOut:
    loan = loan_service.create_walkin_loan(
        db,
        staff=current_user,
        member_user_id=body.member_user_id,
        copy_id=body.copy_id,
        due_at=body.due_at,
        note=body.note,
    )
    return _to_loan_out(loan)


@router.get("/pending-summary", response_model=LoanPendingSummary)
def get_pending_summary(
    db: Session = Depends(get_db), _current=Depends(_staff_roles)
) -> LoanPendingSummary:
    pending_count, needs_attention_count = loan_service.get_pending_summary(db)
    return LoanPendingSummary(pending_count=pending_count, needs_attention_count=needs_attention_count)


@router.get("/me", response_model=list[LoanOut])
def list_my_loans(
    status_filter: LoanStatus | None = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
    current_user: User = Depends(_borrower_roles),
) -> list[LoanOut]:
    rows = loan_service.list_my_loans(db, member_user_id=current_user.id, status=status_filter)
    rows = [loan_service.maybe_auto_approve(db, loan) for loan in rows]
    return [_to_loan_out(loan) for loan in rows]


@router.get("", response_model=LoanListResponse)
def list_loans(
    status_filter: LoanStatus | None = Query(default=None, alias="status"),
    overdue_only: bool = Query(default=False),
    member_q: str | None = Query(default=None),
    item_q: str | None = Query(default=None),
    barcode: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    _current=Depends(_staff_roles),
) -> LoanListResponse:
    rows, total = loan_service.list_loans(
        db,
        status=status_filter,
        overdue_only=overdue_only,
        member_q=member_q,
        item_q=item_q,
        barcode=barcode,
        page=page,
        page_size=page_size,
    )
    rows = [loan_service.maybe_auto_approve(db, loan) for loan in rows]
    return LoanListResponse(
        items=[_to_loan_out(loan) for loan in rows], total=total, page=page, page_size=page_size
    )


@router.get("/{loan_id}", response_model=LoanOut)
def get_loan(
    loan_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)
) -> LoanOut:
    loan = loan_service.get_loan_or_404(db, loan_id)
    is_staff = current_user.role in (UserRole.admin, UserRole.librarian)
    if not is_staff and loan.member_user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient permissions")
    loan = loan_service.maybe_auto_approve(db, loan)
    return _to_loan_out(loan)


@router.post("/{loan_id}/approve", response_model=LoanOut)
def approve_loan(
    loan_id: int, db: Session = Depends(get_db), current_user: User = Depends(_staff_roles)
) -> LoanOut:
    loan = loan_service.approve_loan(db, staff=current_user, loan_id=loan_id)
    return _to_loan_out(loan)


@router.post("/{loan_id}/reject", response_model=LoanOut)
def reject_loan(
    loan_id: int,
    body: LoanRejectRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(_staff_roles),
) -> LoanOut:
    loan = loan_service.reject_loan(db, staff=current_user, loan_id=loan_id, reason=body.reason)
    return _to_loan_out(loan)


@router.post("/{loan_id}/return", response_model=LoanOut)
def return_loan(
    loan_id: int,
    body: LoanReturnRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(_staff_roles),
) -> LoanOut:
    loan = loan_service.return_loan(db, staff=current_user, loan_id=loan_id, note=body.note)
    return _to_loan_out(loan)


@router.post("/{loan_id}/cancel", response_model=LoanOut)
def cancel_loan(
    loan_id: int, db: Session = Depends(get_db), current_user: User = Depends(_borrower_roles)
) -> LoanOut:
    existing = loan_service.get_loan_or_404(db, loan_id)
    if existing.member_user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient permissions")
    loan = loan_service.cancel_loan(db, loan_id=loan_id)
    return _to_loan_out(loan)
