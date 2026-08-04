from datetime import date, datetime

from pydantic import BaseModel, Field

from app.models.catalog import CopyStatus, ItemType
from app.models.loan import LoanStatus


class AuthorCreate(BaseModel):
    full_name: str = Field(min_length=1, max_length=255)


class AuthorUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=1, max_length=255)


class AuthorOut(BaseModel):
    id: int
    full_name: str
    name_normalized: str

    model_config = {"from_attributes": True}


class CategoryCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    parent_id: int | None = None


class CategoryUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    parent_id: int | None = None


class CategoryOut(BaseModel):
    id: int
    name: str
    parent_id: int | None

    model_config = {"from_attributes": True}


class ItemCreate(BaseModel):
    type: ItemType
    title: str = Field(min_length=1, max_length=500)
    subtitle: str | None = None
    isbn: str | None = None
    doi: str | None = None
    publisher: str | None = None
    published_year: int | None = None
    language: str | None = None
    abstract: str | None = None
    author_ids: list[int] = Field(default_factory=list)
    category_ids: list[int] = Field(default_factory=list)


class ItemUpdate(BaseModel):
    type: ItemType | None = None
    title: str | None = Field(default=None, min_length=1, max_length=500)
    subtitle: str | None = None
    isbn: str | None = None
    doi: str | None = None
    publisher: str | None = None
    published_year: int | None = None
    language: str | None = None
    abstract: str | None = None
    author_ids: list[int] | None = None
    category_ids: list[int] | None = None


class ItemOut(BaseModel):
    id: int
    type: ItemType
    title: str
    subtitle: str | None
    isbn: str | None
    doi: str | None
    publisher: str | None
    published_year: int | None
    language: str | None
    abstract: str | None
    authors: list[AuthorOut]
    categories: list[CategoryOut]
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class CopyCreate(BaseModel):
    barcode: str = Field(min_length=1, max_length=100)
    shelf_location: str | None = None
    status: CopyStatus = CopyStatus.available
    acquired_at: date | None = None


class CopyUpdate(BaseModel):
    shelf_location: str | None = None
    status: CopyStatus | None = None


class CopyCurrentLoan(BaseModel):
    # Chỉ lộ member_code (không phải tên/email đầy đủ) cho người không phải
    # cán bộ/admin — đủ để học viên khác biết "ai" mà không lộ danh tính đầy đủ.
    member_code: str
    due_at: date | None
    status: LoanStatus


class CopyOut(BaseModel):
    id: int
    item_id: int
    barcode: str
    shelf_location: str | None
    status: CopyStatus
    acquired_at: date | None
    current_loan: CopyCurrentLoan | None = None

    model_config = {"from_attributes": True}


class DigitalResourceOut(BaseModel):
    id: int
    item_id: int
    file_name: str
    mime_type: str
    size_bytes: int
    checksum_sha256: str
    uploaded_at: datetime

    model_config = {"from_attributes": True}


class ItemAvailability(BaseModel):
    total_copies: int
    available_copies: int
    has_digital_resource: bool


class ItemDetailOut(ItemOut):
    copies: list[CopyOut]
    digital_resources: list[DigitalResourceOut]
    availability: ItemAvailability


class ItemSearchResult(BaseModel):
    id: int
    type: ItemType
    title: str
    subtitle: str | None
    authors: list[AuthorOut]
    categories: list[CategoryOut]
    total_copies: int
    available_copies: int
    has_digital_resource: bool


class ItemSearchResponse(BaseModel):
    items: list[ItemSearchResult]
    total: int
    page: int
    page_size: int


class CatalogStatsOut(BaseModel):
    total_items: int
    total_copies: int
    available_copies: int
    total_digital_resources: int
