from typing import Literal

from pydantic import BaseModel, EmailStr, Field

from app.models.user import MemberType, UserRole


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8)
    display_name: str = Field(min_length=1, max_length=255)
    # Tự đăng ký chỉ tạo được tài khoản student/staff — admin/librarian phải
    # được tạo qua backend/scripts/create_admin.py, tránh tự phong quyền qua API công khai.
    role: Literal["student", "staff"]
    member_type: MemberType | None = None


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserOut(BaseModel):
    id: int
    email: str
    display_name: str
    role: UserRole
    is_active: bool

    model_config = {"from_attributes": True}
