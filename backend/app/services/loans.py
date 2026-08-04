from datetime import date, datetime, timedelta, timezone

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.core.config import settings
from app.core.errors import ConflictError, NotFoundError
from app.models.catalog import Copy, CopyStatus, Item
from app.models.loan import Loan, LoanStatus
from app.models.user import MemberProfile, MemberStatus, User
from app.services.audit import log_action

_ACTIVE_STATUSES = (LoanStatus.requested, LoanStatus.borrowed)


def get_loan_or_404(db: Session, loan_id: int) -> Loan:
    loan = db.get(Loan, loan_id)
    if loan is None:
        raise NotFoundError("Loan not found")
    return loan


def get_active_loan_for_copy(copy: Copy) -> Loan | None:
    """Trả về phiếu mượn đang requested/borrowed của copy (nếu có), dựa trên
    copy.loans đã load sẵn — không tự query DB, caller cần eager-load trước."""
    return next((loan for loan in copy.loans if loan.status in _ACTIVE_STATUSES), None)


def _require_active_member(member: User) -> None:
    profile = member.member_profile
    if profile is None:
        raise ConflictError("User is not a borrowing member")
    if profile.status != MemberStatus.active:
        raise ConflictError("Member account is suspended")


def _check_borrow_limit(db: Session, member: User) -> None:
    profile = member.member_profile
    active_count = db.execute(
        select(func.count(Loan.id)).where(
            Loan.member_user_id == member.id, Loan.status.in_(_ACTIVE_STATUSES)
        )
    ).scalar_one()
    if active_count >= profile.borrow_limit:
        raise ConflictError("Đã đạt giới hạn số sách được mượn")


def _check_no_duplicate_active_loan(db: Session, member_user_id: int, item_id: int) -> None:
    existing = db.execute(
        select(Loan)
        .join(Copy, Loan.copy_id == Copy.id)
        .where(
            Loan.member_user_id == member_user_id,
            Copy.item_id == item_id,
            Loan.status.in_(_ACTIVE_STATUSES),
        )
    ).first()
    if existing is not None:
        raise ConflictError("Bạn đã có phiếu mượn đang xử lý cho tài liệu này")


def _pending_requests_for_item(db: Session, item_id: int) -> list[Loan]:
    return list(
        db.execute(
            select(Loan)
            .join(Copy, Loan.copy_id == Copy.id)
            .where(Copy.item_id == item_id, Loan.status == LoanStatus.requested)
        ).scalars()
    )


def _compute_delay_minutes(db: Session, *, item_id: int, now: datetime) -> int:
    total_copies = db.execute(
        select(func.count(Copy.id)).where(Copy.item_id == item_id)
    ).scalar_one()

    if total_copies >= settings.AUTO_APPROVE_ABUNDANT_COPIES_THRESHOLD:
        return settings.AUTO_APPROVE_ABUNDANT_MINUTES
    if total_copies >= 2:
        return settings.AUTO_APPROVE_NORMAL_MINUTES

    # Chỉ còn 1 bản sao — xem thêm mức độ phổ biến (số lần đã thực sự được
    # mượn/trả trong N ngày gần nhất) để quyết định có cần thận trọng hơn.
    cutoff = now - timedelta(days=settings.AUTO_APPROVE_POPULARITY_WINDOW_DAYS)
    recent_borrow_count = db.execute(
        select(func.count(Loan.id))
        .join(Copy, Loan.copy_id == Copy.id)
        .where(
            Copy.item_id == item_id,
            Loan.status.in_((LoanStatus.borrowed, LoanStatus.returned)),
            Loan.requested_at >= cutoff,
        )
    ).scalar_one()
    if recent_borrow_count >= settings.AUTO_APPROVE_POPULARITY_THRESHOLD:
        return settings.AUTO_APPROVE_CAUTIOUS_MINUTES
    return settings.AUTO_APPROVE_NORMAL_MINUTES


def _assign_auto_approve_group(db: Session, *, item_id: int, now: datetime) -> None:
    """Tính/gán lại auto_approve_at cho toàn bộ nhóm phiếu đang "requested" của
    cùng 1 đầu sách. Nếu có >1 phiếu cùng chờ (nhu cầu đồng thời), TOÀN BỘ
    nhóm chuyển sang chỉ-duyệt-thủ-công (NULL) — kể cả phiếu đã có timer từ
    trước, vì giờ đã biết có nhu cầu đột biến cần cán bộ để ý, không tự xử lý."""
    pending = _pending_requests_for_item(db, item_id)
    if len(pending) > 1:
        for loan in pending:
            loan.auto_approve_at = None
        return
    if len(pending) == 1:
        delay_minutes = _compute_delay_minutes(db, item_id=item_id, now=now)
        pending[0].auto_approve_at = now + timedelta(minutes=delay_minutes)


def maybe_auto_approve(db: Session, loan: Loan) -> Loan:
    """Gọi tại các điểm đọc phiếu mượn — nếu phiếu đã tới hạn tự duyệt và vẫn
    an toàn (không có nhu cầu đồng thời mới phát sinh), tự chuyển sang
    'borrowed'. Không cần scheduler nền: cơ chế lazy-check khi có ai đó đọc dữ
    liệu (học viên/cán bộ mở trang liên quan) là đủ cho quy mô POC."""
    if loan.status != LoanStatus.requested or loan.auto_approve_at is None:
        return loan

    now = datetime.now(timezone.utc)
    if loan.auto_approve_at > now:
        return loan

    item_id = loan.copy.item_id
    pending = _pending_requests_for_item(db, item_id)
    if len(pending) > 1:
        # Phiếu khác vừa xuất hiện cho cùng đầu sách kể từ lúc gán timer —
        # huỷ toàn bộ timer của nhóm, chuyển sang chờ cán bộ xem xét.
        for sibling in pending:
            sibling.auto_approve_at = None
        db.commit()
        db.refresh(loan)
        return loan

    loan.status = LoanStatus.borrowed
    loan.borrowed_at = now
    loan.due_at = now.date() + timedelta(days=settings.LOAN_PERIOD_DAYS)
    loan.auto_approved = True
    loan.copy.status = CopyStatus.borrowed
    db.commit()
    db.refresh(loan)
    return loan


def request_loan(db: Session, *, member: User, item_id: int, note: str | None) -> Loan:
    if db.get(Item, item_id) is None:
        raise NotFoundError("Item not found")

    _require_active_member(member)
    _check_borrow_limit(db, member)
    _check_no_duplicate_active_loan(db, member.id, item_id)

    copy = db.execute(
        select(Copy)
        .where(Copy.item_id == item_id, Copy.status == CopyStatus.available)
        .order_by(Copy.id)
        .with_for_update(skip_locked=True)
        .limit(1)
    ).scalar_one_or_none()
    if copy is None:
        raise ConflictError("Không còn bản sao trống để mượn")

    copy.status = CopyStatus.reserved
    loan = Loan(
        copy_id=copy.id,
        member_user_id=member.id,
        requested_by_user_id=member.id,
        status=LoanStatus.requested,
        member_note=note,
    )
    db.add(loan)
    db.flush()  # cần loan xuất hiện trong nhóm "requested" được đếm bên dưới

    _assign_auto_approve_group(db, item_id=item_id, now=datetime.now(timezone.utc))

    db.commit()
    db.refresh(loan)
    return loan


def create_walkin_loan(
    db: Session,
    *,
    staff: User,
    member_user_id: int,
    copy_id: int,
    due_at: date | None,
    note: str | None,
) -> Loan:
    member = db.get(User, member_user_id)
    if member is None:
        raise NotFoundError("Member not found")
    copy = db.get(Copy, copy_id)
    if copy is None:
        raise NotFoundError("Copy not found")
    if copy.status != CopyStatus.available:
        raise ConflictError("Bản sao này hiện không sẵn sàng để cho mượn")

    _require_active_member(member)
    _check_borrow_limit(db, member)
    _check_no_duplicate_active_loan(db, member.id, copy.item_id)

    now = datetime.now(timezone.utc)
    copy.status = CopyStatus.borrowed
    loan = Loan(
        copy_id=copy.id,
        member_user_id=member.id,
        requested_by_user_id=staff.id,
        processed_by_user_id=staff.id,
        status=LoanStatus.borrowed,
        borrowed_at=now,
        due_at=due_at or (now.date() + timedelta(days=settings.LOAN_PERIOD_DAYS)),
        staff_note=note,
    )
    db.add(loan)
    db.flush()
    log_action(
        db, staff, "loan.walkin_create", target_type="loan", target_id=loan.id,
        detail=f"barcode {copy.barcode} -> member #{member.id}",
    )
    db.commit()
    db.refresh(loan)
    return loan


def approve_loan(db: Session, *, staff: User, loan_id: int) -> Loan:
    loan = get_loan_or_404(db, loan_id)
    if loan.status != LoanStatus.requested:
        raise ConflictError("Phiếu mượn này không ở trạng thái chờ duyệt")

    now = datetime.now(timezone.utc)
    loan.status = LoanStatus.borrowed
    loan.borrowed_at = now
    loan.due_at = now.date() + timedelta(days=settings.LOAN_PERIOD_DAYS)
    loan.processed_by_user_id = staff.id
    loan.copy.status = CopyStatus.borrowed
    log_action(
        db, staff, "loan.approve", target_type="loan", target_id=loan.id,
        detail=f"barcode {loan.copy.barcode}",
    )
    db.commit()
    db.refresh(loan)
    return loan


def reject_loan(db: Session, *, staff: User, loan_id: int, reason: str | None) -> Loan:
    loan = get_loan_or_404(db, loan_id)
    if loan.status != LoanStatus.requested:
        raise ConflictError("Phiếu mượn này không ở trạng thái chờ duyệt")

    loan.status = LoanStatus.rejected
    loan.processed_by_user_id = staff.id
    loan.staff_note = reason
    loan.copy.status = CopyStatus.available
    log_action(
        db, staff, "loan.reject", target_type="loan", target_id=loan.id,
        detail=reason or f"barcode {loan.copy.barcode}",
    )
    db.commit()
    db.refresh(loan)
    return loan


def cancel_loan(db: Session, *, loan_id: int) -> Loan:
    loan = get_loan_or_404(db, loan_id)
    if loan.status != LoanStatus.requested:
        raise ConflictError("Chỉ có thể huỷ khi yêu cầu còn đang chờ duyệt")

    loan.status = LoanStatus.cancelled
    loan.copy.status = CopyStatus.available
    db.commit()
    db.refresh(loan)
    return loan


_EAGER_LOAD = (
    joinedload(Loan.copy).joinedload(Copy.item),
    joinedload(Loan.member).joinedload(User.member_profile),
    joinedload(Loan.processed_by),
)


def get_pending_summary(db: Session) -> tuple[int, int]:
    """Trả về (pending_count, needs_attention_count) cho badge thông báo —
    chạy maybe_auto_approve trên toàn bộ phiếu đang chờ trước khi đếm, để số
    liệu badge luôn khớp thực tế (không đếm nhầm phiếu lẽ ra đã tự duyệt)."""
    pending = list(
        db.execute(
            select(Loan).options(joinedload(Loan.copy)).where(Loan.status == LoanStatus.requested)
        )
        .unique()
        .scalars()
    )
    pending = [maybe_auto_approve(db, loan) for loan in pending]
    still_pending = [loan for loan in pending if loan.status == LoanStatus.requested]
    needs_attention = sum(1 for loan in still_pending if loan.auto_approve_at is None)
    return len(still_pending), needs_attention


def list_my_loans(db: Session, *, member_user_id: int, status: LoanStatus | None) -> list[Loan]:
    conditions = [Loan.member_user_id == member_user_id]
    if status is not None:
        conditions.append(Loan.status == status)
    stmt = (
        select(Loan)
        .options(*_EAGER_LOAD)
        .where(*conditions)
        .order_by(Loan.requested_at.desc())
    )
    return list(db.execute(stmt).unique().scalars())


def list_loans(
    db: Session,
    *,
    status: LoanStatus | None = None,
    overdue_only: bool = False,
    member_q: str | None = None,
    item_q: str | None = None,
    barcode: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[Loan], int]:
    conditions = []
    joins_member_profile = False

    if status is not None:
        conditions.append(Loan.status == status)
    if overdue_only:
        conditions.append(Loan.status == LoanStatus.borrowed)
        conditions.append(Loan.due_at < date.today())
    if member_q:
        joins_member_profile = True
        pattern = f"%{member_q}%"
        conditions.append(
            or_(
                User.display_name.ilike(pattern),
                User.email.ilike(pattern),
                MemberProfile.member_code.ilike(pattern),
            )
        )
    if item_q:
        conditions.append(Item.title.ilike(f"%{item_q}%"))
    if barcode:
        conditions.append(Copy.barcode.ilike(f"%{barcode}%"))

    def _apply_joins(stmt):
        stmt = stmt.join(Copy, Loan.copy_id == Copy.id).join(Item, Copy.item_id == Item.id)
        stmt = stmt.join(User, Loan.member_user_id == User.id)
        if joins_member_profile:
            stmt = stmt.outerjoin(MemberProfile, MemberProfile.user_id == User.id)
        return stmt

    total = db.execute(
        _apply_joins(select(func.count(Loan.id.distinct()))).where(*conditions)
    ).scalar_one()

    stmt = (
        _apply_joins(select(Loan))
        .options(*_EAGER_LOAD)
        .where(*conditions)
        .order_by(Loan.requested_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    rows = list(db.execute(stmt).unique().scalars())
    return rows, total


def return_loan(db: Session, *, staff: User, loan_id: int, note: str | None) -> Loan:
    loan = get_loan_or_404(db, loan_id)
    if loan.status != LoanStatus.borrowed:
        raise ConflictError("Phiếu mượn này không ở trạng thái đang mượn")

    loan.status = LoanStatus.returned
    loan.returned_at = datetime.now(timezone.utc)
    loan.processed_by_user_id = staff.id
    if note:
        loan.staff_note = note
    loan.copy.status = CopyStatus.available
    log_action(
        db, staff, "loan.return", target_type="loan", target_id=loan.id,
        detail=f"barcode {loan.copy.barcode}",
    )
    db.commit()
    db.refresh(loan)
    return loan
