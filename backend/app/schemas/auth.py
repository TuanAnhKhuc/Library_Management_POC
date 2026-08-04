from datetime import datetime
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
    # "role" ở đây là role HIỆU LỰC (giống model assumed-role của sudo/AWS
    # STS) — nếu đang có temp_role còn hạn thì đây là temp_role, không phải
    # role gốc trong DB. Nhờ vậy mọi logic gate UI ở frontend đọc user.role
    # (AppShell, RequireRole, ...) tự động tôn trọng elevation, không cần sửa.
    # base_role/temp_role_expires_at chỉ khác None khi đang thực sự elevated
    # — dùng để hiện banner minh bạch "đang tạm giữ quyền X, hết hạn lúc...".
    role: UserRole
    is_active: bool
    base_role: UserRole | None = None
    temp_role_expires_at: datetime | None = None

    model_config = {"from_attributes": True}
