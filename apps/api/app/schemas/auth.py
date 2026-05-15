from datetime import datetime

from pydantic import BaseModel, EmailStr, Field


class RegisterRequest(BaseModel):
    email: EmailStr = Field(description="作为登录账号使用的用户邮箱。")
    password: str = Field(
        min_length=10,
        max_length=128,
        description="用户密码，长度 10 到 128 个字符。",
    )
    display_name: str = Field(min_length=1, max_length=120, description="用户显示名称。")


class LoginRequest(BaseModel):
    email: EmailStr = Field(description="用户邮箱。")
    password: str = Field(min_length=1, max_length=128, description="用户密码。")


class RefreshRequest(BaseModel):
    refresh_token: str = Field(
        min_length=32,
        description="用于轮换会话的刷新令牌。",
    )


class LogoutRequest(BaseModel):
    refresh_token: str = Field(min_length=32, description="需要撤销的刷新令牌。")


class UserRead(BaseModel):
    id: str = Field(description="用户 ID。")
    email: str = Field(description="用户邮箱。")
    display_name: str = Field(description="用户显示名称。")
    is_active: bool = Field(description="用户是否处于启用状态。")
    roles: list[str] = Field(description="用户角色代码。")
    role_names: list[str] = Field(description="前端展示用的本地化角色名称。")


class TokenResponse(BaseModel):
    access_token: str = Field(description="访问受保护端点使用的访问令牌。")
    refresh_token: str = Field(description="用于延续会话的刷新令牌。")
    token_type: str = Field(default="bearer", description="令牌类型。")
    user: UserRead = Field(description="当前用户数据。")


class LogoutResponse(BaseModel):
    revoked: bool = Field(description="会话是否已撤销。")
    message: str = Field(description="前端展示用的本地化退出结果消息。")


class SessionRead(BaseModel):
    id: str = Field(description="登录会话 ID。")
    refresh_token_hint: str = Field(
        description="用于识别会话的刷新令牌后缀。"
    )
    user_agent: str | None = Field(description="登录设备的 User-Agent。")
    ip_address: str | None = Field(description="来源 IP 地址。")
    created_at: datetime = Field(description="会话创建时间。")
    last_used_at: datetime = Field(description="会话最近使用时间。")
    expires_at: datetime = Field(description="会话过期时间。")
    revoked_at: datetime | None = Field(description="会话撤销时间；未撤销时为空。")
