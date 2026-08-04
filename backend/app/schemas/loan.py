from datetime import date, datetime

from pydantic import BaseModel, Field

from app.models.catalog import ItemType
from app.models.loan import LoanStatus
from app.models.user import UserRole


class LoanCreateRequest(BaseModel):
    item_id: int
    note: str | None = Field(default=None, max_length=500)


class LoanWalkinCreate(BaseModel):
    member_user_id: int
    copy_id: int
    due_at: date | None = None
    note: str | None = Field(default=None, max_length=500)


class LoanRejectRequest(BaseModel):
    reason: str | None = Field(default=None, max_length=500)


class LoanReturnRequest(BaseModel):
    note: str | None = Field(default=None, max_length=500)


class LoanItemSummary(BaseModel):
    id: int
    title: str
    type: ItemType

    model_config = {"from_attributes": True}


class LoanCopySummary(BaseModel):
    id: int
    barcode: str

    model_config = {"from_attributes": True}


class LoanMemberSummary(BaseModel):
    user_id: int
    display_name: str
    member_code: str

    model_config = {"from_attributes": True}


class LoanProcessedBySummary(BaseModel):
    user_id: int
    display_name: str
    role: UserRole

    model_config = {"from_attributes": True}


class LoanOut(BaseModel):
    id: int
    status: LoanStatus
    item: LoanItemSummary
    book_copy: LoanCopySummary
    member: LoanMemberSummary
    requested_at: datetime
    borrowed_at: datetime | None
    due_at: date | None
    returned_at: datetime | None
    is_overdue: bool
    member_note: str | None
    staff_note: str | None
    auto_approve_at: datetime | None
    auto_approved: bool
    # Chỉ mang ý nghĩa "duyệt bởi ai" khi status=borrowed và auto_approved=False
    # — processed_by_user_id trên model được dùng chung cho cả approve/reject/
    # return/walk-in, xem services/loans.py::approve_loan|reject_loan|return_loan.
    processed_by: LoanProcessedBySummary | None


class LoanListResponse(BaseModel):
    items: list[LoanOut]
    total: int
    page: int
    page_size: int


class LoanPendingSummary(BaseModel):
    pending_count: int
    needs_attention_count: int


class MemberOut(BaseModel):
    user_id: int
    member_code: str
    display_name: str
    email: str
    member_type: str
    status: str
    borrow_limit: int
