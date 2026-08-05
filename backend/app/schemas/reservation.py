from datetime import datetime

from pydantic import BaseModel

from app.models.reservation import ReservationStatus
from app.schemas.loan import LoanCopySummary, LoanItemSummary, LoanMemberSummary


class ReservationCreateRequest(BaseModel):
    item_id: int


class ReservationOut(BaseModel):
    id: int
    status: ReservationStatus
    item: LoanItemSummary
    member: LoanMemberSummary
    requested_at: datetime
    # None khi status không phải "waiting" (đã được giữ/kết thúc, không còn
    # ý nghĩa xếp hàng).
    queue_position: int | None
    held_copy: LoanCopySummary | None
    ready_at: datetime | None
    pickup_expires_at: datetime | None
    fulfilled_loan_id: int | None


class ReservationListResponse(BaseModel):
    items: list[ReservationOut]
    total: int
    page: int
    page_size: int
