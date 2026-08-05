from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.auth.service import get_current_user, require_roles
from app.deps import get_db
from app.models.reservation import Reservation, ReservationStatus
from app.models.user import User, UserRole
from app.schemas.loan import LoanCopySummary, LoanItemSummary, build_member_summary
from app.schemas.reservation import (
    ReservationCreateRequest,
    ReservationListResponse,
    ReservationOut,
)
from app.services import reservations as reservation_service

router = APIRouter(prefix="/reservations", tags=["reservations"])

_borrower_roles = require_roles(UserRole.student, UserRole.staff)
_staff_roles = require_roles(UserRole.admin, UserRole.librarian)


def _to_reservation_out(db: Session, reservation: Reservation) -> ReservationOut:
    position = (
        reservation_service.queue_position(
            db, item_id=reservation.item_id, requested_at=reservation.requested_at
        )
        if reservation.status == ReservationStatus.waiting
        else None
    )
    return ReservationOut(
        id=reservation.id,
        status=reservation.status,
        item=LoanItemSummary.model_validate(reservation.item),
        member=build_member_summary(
            reservation.member,
            display_name=reservation.member_display_name,
            email=reservation.member_email,
            member_code=reservation.member_code,
        ),
        requested_at=reservation.requested_at,
        queue_position=position,
        held_copy=LoanCopySummary.model_validate(reservation.held_copy)
        if reservation.held_copy is not None
        else None,
        ready_at=reservation.ready_at,
        pickup_expires_at=reservation.pickup_expires_at,
        fulfilled_loan_id=reservation.fulfilled_loan_id,
    )


@router.post("", response_model=ReservationOut, status_code=status.HTTP_201_CREATED)
def create_reservation(
    body: ReservationCreateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(_borrower_roles),
) -> ReservationOut:
    reservation = reservation_service.create_reservation(db, member=current_user, item_id=body.item_id)
    return _to_reservation_out(db, reservation)


@router.get("/me", response_model=list[ReservationOut])
def list_my_reservations(
    status_filter: ReservationStatus | None = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
    current_user: User = Depends(_borrower_roles),
) -> list[ReservationOut]:
    rows = reservation_service.list_my_reservations(
        db, member_user_id=current_user.id, status=status_filter
    )
    rows = [reservation_service.maybe_expire_reservation(db, r) for r in rows]
    return [_to_reservation_out(db, r) for r in rows]


@router.get("", response_model=ReservationListResponse)
def list_reservations(
    status_filter: ReservationStatus | None = Query(default=None, alias="status"),
    item_q: str | None = Query(default=None),
    member_q: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    _current=Depends(_staff_roles),
) -> ReservationListResponse:
    rows, total = reservation_service.list_reservations(
        db, status=status_filter, item_q=item_q, member_q=member_q, page=page, page_size=page_size
    )
    rows = [reservation_service.maybe_expire_reservation(db, r) for r in rows]
    return ReservationListResponse(
        items=[_to_reservation_out(db, r) for r in rows], total=total, page=page, page_size=page_size
    )


@router.get("/{reservation_id}", response_model=ReservationOut)
def get_reservation(
    reservation_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ReservationOut:
    reservation = reservation_service.get_reservation_or_404(db, reservation_id)
    is_staff = current_user.role in (UserRole.admin, UserRole.librarian)
    if not is_staff and reservation.member_user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient permissions")
    reservation = reservation_service.maybe_expire_reservation(db, reservation)
    return _to_reservation_out(db, reservation)


@router.post("/{reservation_id}/cancel", response_model=ReservationOut)
def cancel_reservation(
    reservation_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(_borrower_roles),
) -> ReservationOut:
    existing = reservation_service.get_reservation_or_404(db, reservation_id)
    if existing.member_user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient permissions")
    reservation = reservation_service.cancel_reservation(db, reservation_id=reservation_id)
    return _to_reservation_out(db, reservation)


@router.post("/{reservation_id}/fulfill", response_model=ReservationOut)
def fulfill_reservation(
    reservation_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(_staff_roles),
) -> ReservationOut:
    reservation_service.fulfill_reservation(db, staff=current_user, reservation_id=reservation_id)
    reservation = reservation_service.get_reservation_or_404(db, reservation_id)
    return _to_reservation_out(db, reservation)
