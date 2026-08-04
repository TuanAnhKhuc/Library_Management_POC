from datetime import datetime, timedelta, timezone

from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.audit_log import AuditLog
from app.models.user import User


def log_action(
    db: Session,
    actor: User,
    action: str,
    *,
    target_type: str | None = None,
    target_id: int | None = None,
    detail: str | None = None,
) -> None:
    """Ghi 1 dòng audit log + tiện thể xoá các dòng đã quá hạn retention.

    Không tự commit() — gọi ngay trước db.commit() đã có sẵn ở call site, để
    audit-insert + purge-cũ nằm chung transaction với hành động nghiệp vụ
    (atomic: lỗi giữa chừng thì rollback hết, không lệch dữ liệu).

    Không dùng cron/scheduler riêng: purge được "ăn theo" mỗi lần có hành
    động mới, giống cách auto_approve_at/temp_role_expires_at xử lý lazy —
    tần suất dọn tự khớp tần suất admin/staff thao tác.
    """
    db.add(
        AuditLog(
            actor_user_id=actor.id,
            actor_display_name=actor.display_name,
            actor_email=actor.email,
            action=action,
            target_type=target_type,
            target_id=target_id,
            detail=detail,
            created_at=datetime.now(timezone.utc),
        )
    )
    cutoff = datetime.now(timezone.utc) - timedelta(hours=settings.AUDIT_LOG_RETENTION_HOURS)
    db.execute(delete(AuditLog).where(AuditLog.created_at < cutoff))
