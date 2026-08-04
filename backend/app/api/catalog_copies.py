from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.auth.service import get_current_user, require_roles
from app.core.errors import ConflictError, NotFoundError
from app.deps import get_db
from app.models.catalog import Copy, Item
from app.models.loan import Loan
from app.models.user import User, UserRole
from app.schemas.catalog import CopyCreate, CopyCurrentLoan, CopyOut, CopyUpdate
from app.services import loans as loan_service
from app.services.audit import log_action

router = APIRouter(tags=["catalog"])

_write_roles = require_roles(UserRole.admin, UserRole.librarian)

LOAN_EAGER_LOAD = selectinload(Copy.loans).selectinload(Loan.member).selectinload(User.member_profile)


def _get_item_or_404(db: Session, item_id: int) -> Item:
    item = db.get(Item, item_id)
    if item is None:
        raise NotFoundError("Item not found")
    return item


def _get_copy_or_404(db: Session, copy_id: int) -> Copy:
    copy = db.get(Copy, copy_id, options=[LOAN_EAGER_LOAD])
    if copy is None:
        raise NotFoundError("Copy not found")
    return copy


def to_copy_out(copy: Copy) -> CopyOut:
    active_loan = loan_service.get_active_loan_for_copy(copy)
    current_loan = None
    if active_loan is not None:
        profile = active_loan.member.member_profile
        current_loan = CopyCurrentLoan(
            member_code=profile.member_code if profile else active_loan.member.email,
            due_at=active_loan.due_at,
            status=active_loan.status,
        )
    return CopyOut(
        id=copy.id,
        item_id=copy.item_id,
        barcode=copy.barcode,
        shelf_location=copy.shelf_location,
        status=copy.status,
        acquired_at=copy.acquired_at,
        current_loan=current_loan,
    )


@router.post("/items/{item_id}/copies", response_model=CopyOut, status_code=201)
def create_copy(
    item_id: int, body: CopyCreate, db: Session = Depends(get_db), current_user: User = Depends(_write_roles)
) -> CopyOut:
    _get_item_or_404(db, item_id)
    copy = Copy(
        item_id=item_id,
        barcode=body.barcode,
        shelf_location=body.shelf_location,
        status=body.status,
        acquired_at=body.acquired_at,
    )
    db.add(copy)
    db.flush()
    log_action(db, current_user, "copy.create", target_type="copy", target_id=copy.id, detail=copy.barcode)
    db.commit()
    db.refresh(copy)
    return to_copy_out(copy)


@router.get("/items/{item_id}/copies", response_model=list[CopyOut])
def list_copies(
    item_id: int, db: Session = Depends(get_db), _current=Depends(get_current_user)
) -> list[CopyOut]:
    _get_item_or_404(db, item_id)
    copies = db.execute(
        select(Copy)
        .where(Copy.item_id == item_id)
        .options(LOAN_EAGER_LOAD)
        .order_by(Copy.id)
    ).scalars()
    return [to_copy_out(c) for c in copies]


@router.patch("/copies/{copy_id}", response_model=CopyOut)
def update_copy(
    copy_id: int,
    body: CopyUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(_write_roles),
) -> CopyOut:
    copy = _get_copy_or_404(db, copy_id)
    if body.shelf_location is not None:
        copy.shelf_location = body.shelf_location
    if body.status is not None:
        copy.status = body.status
    log_action(db, current_user, "copy.update", target_type="copy", target_id=copy.id, detail=copy.barcode)
    db.commit()
    db.refresh(copy)
    return to_copy_out(copy)


@router.delete("/copies/{copy_id}", status_code=204)
def delete_copy(
    copy_id: int, db: Session = Depends(get_db), current_user: User = Depends(_write_roles)
) -> None:
    copy = _get_copy_or_404(db, copy_id)
    linked = db.execute(select(Loan).where(Loan.copy_id == copy_id)).first()
    if linked is not None:
        raise ConflictError("Copy có lịch sử mượn, không thể xoá")
    log_action(db, current_user, "copy.delete", target_type="copy", target_id=copy.id, detail=copy.barcode)
    db.delete(copy)
    db.commit()
