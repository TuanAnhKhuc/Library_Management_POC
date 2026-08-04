from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.auth.service import require_roles
from app.deps import get_db
from app.models.audit_log import AuditLog
from app.models.user import UserRole
from app.schemas.audit_log import AuditLogListResponse, AuditLogOut

router = APIRouter(prefix="/admin/audit-log", tags=["admin"])

# Admin-only (không dùng chung _staff_roles của loans) — log này có thể lộ
# thông tin nhạy cảm về hành động của chính các admin/librarian khác.
_admin_only = require_roles(UserRole.admin)


@router.get("", response_model=AuditLogListResponse)
def list_audit_log(
    q: str | None = Query(default=None),
    action: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    _current=Depends(_admin_only),
) -> AuditLogListResponse:
    conditions = []
    if q:
        pattern = f"%{q}%"
        conditions.append(
            or_(
                AuditLog.actor_display_name.ilike(pattern),
                AuditLog.actor_email.ilike(pattern),
                AuditLog.action.ilike(pattern),
                AuditLog.detail.ilike(pattern),
            )
        )
    if action is not None:
        conditions.append(AuditLog.action == action)

    total = db.execute(select(func.count(AuditLog.id)).where(*conditions)).scalar_one()
    stmt = (
        select(AuditLog)
        .where(*conditions)
        .order_by(AuditLog.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    rows = list(db.execute(stmt).scalars())
    return AuditLogListResponse(
        items=[AuditLogOut.model_validate(r) for r in rows],
        total=total,
        page=page,
        page_size=page_size,
    )
