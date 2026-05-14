from datetime import datetime

from pydantic import BaseModel, EmailStr, Field


class RegisterRequest(BaseModel):
    email: EmailStr = Field(description="User email used as the login account.")
    password: str = Field(
        min_length=10,
        max_length=128,
        description="User password, between 10 and 128 characters.",
    )
    display_name: str = Field(min_length=1, max_length=120, description="User display name.")


class LoginRequest(BaseModel):
    email: EmailStr = Field(description="User email.")
    password: str = Field(min_length=1, max_length=128, description="User password.")


class RefreshRequest(BaseModel):
    refresh_token: str = Field(
        min_length=32,
        description="Refresh token used to rotate the session.",
    )


class LogoutRequest(BaseModel):
    refresh_token: str = Field(min_length=32, description="Refresh token to revoke.")


class UserRead(BaseModel):
    id: str = Field(description="User ID.")
    email: str = Field(description="User email.")
    display_name: str = Field(description="User display name.")
    is_active: bool = Field(description="Whether the user is active.")
    roles: list[str] = Field(description="User role codes.")
    role_names: list[str] = Field(description="Localized role names for frontend display.")


class TokenResponse(BaseModel):
    access_token: str = Field(description="Access token used for protected endpoints.")
    refresh_token: str = Field(description="Refresh token used to continue the session.")
    token_type: str = Field(default="bearer", description="Token type.")
    user: UserRead = Field(description="Current user data.")


class LogoutResponse(BaseModel):
    revoked: bool = Field(description="Whether the session was revoked.")
    message: str = Field(description="Localized logout result message for frontend display.")


class SessionRead(BaseModel):
    id: str = Field(description="Login session ID.")
    refresh_token_hint: str = Field(
        description="Refresh token suffix used to identify the session."
    )
    user_agent: str | None = Field(description="User-Agent of the login device.")
    ip_address: str | None = Field(description="Source IP address.")
    created_at: datetime = Field(description="Session creation time.")
    last_used_at: datetime = Field(description="Session last-used time.")
    expires_at: datetime = Field(description="Session expiration time.")
    revoked_at: datetime | None = Field(description="Session revocation time; null when active.")
