from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth.base import AuthProvider
from app.auth.local import EmailAlreadyRegistered
from app.auth.service import get_auth_provider, get_current_user, require_roles
from app.core.errors import ConflictError, NotFoundError
from app.deps import get_db
from app.models.user import User, UserRole
from app.schemas.admin_user import (
    AdminUserCreate,
    AdminUserListResponse,
    AdminUserOut,
    AdminUserUpdate,
    TempRoleGrant,
)
from app.services.audit import log_action
from app.services.members import has_active_borrowing_activity

router = APIRouter(prefix="/admin/users", tags=["admin"])

_admin_only = require_roles(UserRole.admin)


def _get_user_or_404(db: Session, user_id: int) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise NotFoundError("User not found")
    return user


@router.post("", response_model=AdminUserOut, status_code=status.HTTP_201_CREATED)
def create_user(
    body: AdminUserCreate,
    db: Session = Depends(get_db),
    provider: AuthProvider = Depends(get_auth_provider),
    current_user: User = Depends(_admin_only),
) -> User:
    try:
        user = provider.register(
            db,
            email=body.email,
            password=body.password,
            display_name=body.display_name,
            role=body.role,
            member_type=body.member_type,
        )
    except EmailAlreadyRegistered as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="Email already registered"
        ) from exc
    # provider.register() tự commit() bên trong (dùng chung cho cả tự đăng
    # ký công khai) nên log ở đây nằm trong 1 transaction riêng, không gộp
    # được với transaction tạo user — chấp nhận đánh đổi nhỏ này.
    log_action(
        db, current_user, "user.create", target_type="user", target_id=user.id,
        detail=f"{user.email} ({user.role.value})",
    )
    db.commit()
    return user


@router.get("", response_model=AdminUserListResponse)
def list_users(
    q: str | None = Query(default=None),
    role: UserRole | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    _current=Depends(_admin_only),
) -> AdminUserListResponse:
    conditions = []
    if q:
        pattern = f"%{q}%"
        conditions.append(or_(User.display_name.ilike(pattern), User.email.ilike(pattern)))
    if role is not None:
        conditions.append(User.role == role)

    total = db.execute(select(func.count(User.id)).where(*conditions)).scalar_one()
    stmt = (
        select(User)
        .where(*conditions)
        .order_by(User.display_name)
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    rows = list(db.execute(stmt).scalars())
    return AdminUserListResponse(
        items=[AdminUserOut.model_validate(u) for u in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/{user_id}", response_model=AdminUserOut)
def get_user(
    user_id: int, db: Session = Depends(get_db), _current=Depends(_admin_only)
) -> User:
    return _get_user_or_404(db, user_id)


@router.patch("/{user_id}", response_model=AdminUserOut)
def update_user(
    user_id: int,
    body: AdminUserUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(_admin_only),
) -> User:
    user = _get_user_or_404(db, user_id)

    if body.is_active is not None:
        if user_id == current_user.id and body.is_active is False:
            raise ConflictError("Không thể tự khoá tài khoản của chính mình")
        user.is_active = body.is_active

    if body.member_status is not None or body.borrow_limit is not None:
        if user.member_profile is None:
            raise ConflictError("Tài khoản này không có hồ sơ thành viên")
        if body.member_status is not None:
            user.member_profile.status = body.member_status
        if body.borrow_limit is not None:
            user.member_profile.borrow_limit = body.borrow_limit

    log_action(
        db, current_user, "user.update", target_type="user", target_id=user.id,
        detail=body.model_dump_json(exclude_unset=True),
    )
    db.commit()
    db.refresh(user)
    return user


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_user(
    user_id: int, db: Session = Depends(get_db), current_user: User = Depends(_admin_only)
) -> None:
    if user_id == current_user.id:
        raise ConflictError("Không thể tự xoá tài khoản của chính mình")

    user = _get_user_or_404(db, user_id)

    # Chỉ chặn khi còn phiếu mượn/đặt trước ĐANG XỬ LÝ — lịch sử đã kết thúc
    # (đã trả/đã lấy/đã huỷ/hết hạn) không còn chặn xoá, xem
    # services/members.py::has_active_borrowing_activity. "Ai đã mượn" trong
    # lịch sử cũ vẫn giữ nguyên nhờ snapshot trên Loan/Reservation, không dựa
    # vào FK RESTRICT nữa.
    if has_active_borrowing_activity(db, user.id):
        raise ConflictError(
            "Không thể xoá tài khoản còn phiếu mượn/đặt trước đang xử lý — "
            "hãy khoá tài khoản thay vì xoá, hoặc đợi xử lý xong."
        )

    deleted_email = user.email
    try:
        log_action(
            db, current_user, "user.delete", target_type="user", target_id=user.id,
            detail=deleted_email,
        )
        db.delete(user)
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError(
            "Không thể xoá tài khoản này do còn dữ liệu liên quan khác."
        ) from exc


@router.post("/{user_id}/temp-role", response_model=AdminUserOut)
def grant_temp_role(
    user_id: int,
    body: TempRoleGrant,
    db: Session = Depends(get_db),
    current_user: User = Depends(_admin_only),
) -> User:
    # Cho phép tự cấp cho chính mình (vd admin muốn tạm test giao diện
    # librarian) — không cần guard như is_active self-lock vì elevation luôn
    # tự hết hạn, rủi ro tự khoá vĩnh viễn không có.
    user = _get_user_or_404(db, user_id)
    user.temp_role = body.role
    user.temp_role_expires_at = datetime.now(timezone.utc) + timedelta(minutes=body.duration_minutes)
    user.temp_role_granted_by_user_id = current_user.id
    log_action(
        db, current_user, "user.grant_temp_role", target_type="user", target_id=user.id,
        detail=f"{user.email} -> {body.role.value} trong {body.duration_minutes} phút",
    )
    db.commit()
    db.refresh(user)
    return user


@router.delete("/{user_id}/temp-role", response_model=AdminUserOut)
def revoke_temp_role(
    user_id: int, db: Session = Depends(get_db), current_user: User = Depends(_admin_only)
) -> User:
    user = _get_user_or_404(db, user_id)
    user.temp_role = None
    user.temp_role_expires_at = None
    user.temp_role_granted_by_user_id = None
    log_action(
        db, current_user, "user.revoke_temp_role", target_type="user", target_id=user.id,
        detail=user.email,
    )
    db.commit()
    db.refresh(user)
    return user
