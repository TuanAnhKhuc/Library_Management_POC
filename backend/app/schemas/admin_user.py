from datetime import datetime

from pydantic import BaseModel, EmailStr, Field

from app.models.user import MemberStatus, MemberType, UserRole


class AdminUserCreate(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8)
    display_name: str = Field(min_length=1, max_length=255)
    role: UserRole
    member_type: MemberType | None = None


class AdminUserUpdate(BaseModel):
    is_active: bool | None = None
    member_status: MemberStatus | None = None
    borrow_limit: int | None = Field(default=None, ge=1)


class AdminMemberProfileOut(BaseModel):
    member_code: str
    member_type: MemberType
    status: MemberStatus
    borrow_limit: int

    model_config = {"from_attributes": True}


class AdminUserOut(BaseModel):
    id: int
    email: str
    display_name: str
    role: UserRole
    is_active: bool
    created_at: datetime
    member_profile: AdminMemberProfileOut | None

    model_config = {"from_attributes": True}


class AdminUserListResponse(BaseModel):
    items: list[AdminUserOut]
    total: int
    page: int
    page_size: int
