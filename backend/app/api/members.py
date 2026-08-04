from fastapi import APIRouter, Depends, Query
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.auth.service import require_roles
from app.deps import get_db
from app.models.user import MemberProfile, User, UserRole
from app.schemas.loan import MemberOut

router = APIRouter(prefix="/members", tags=["members"])

_staff_roles = require_roles(UserRole.admin, UserRole.librarian)


@router.get("", response_model=list[MemberOut])
def search_members(
    q: str | None = Query(default=None),
    db: Session = Depends(get_db),
    _current=Depends(_staff_roles),
) -> list[MemberOut]:
    stmt = select(User, MemberProfile).join(MemberProfile, MemberProfile.user_id == User.id)
    if q:
        pattern = f"%{q}%"
        stmt = stmt.where(
            or_(
                User.display_name.ilike(pattern),
                User.email.ilike(pattern),
                MemberProfile.member_code.ilike(pattern),
            )
        )
    stmt = stmt.order_by(User.display_name).limit(20)
    rows = db.execute(stmt).all()
    return [
        MemberOut(
            user_id=user.id,
            member_code=profile.member_code,
            display_name=user.display_name,
            email=user.email,
            member_type=profile.member_type.value,
            status=profile.status.value,
            borrow_limit=profile.borrow_limit,
        )
        for user, profile in rows
    ]
