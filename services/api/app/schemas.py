from pydantic import BaseModel, Field, HttpUrl
from typing import Literal, Optional
from datetime import datetime


class LoginRequest(BaseModel):
    email: str
    password: str


class RegisterRequest(BaseModel):
    email: str
    password: str
    full_name: str = Field(min_length=2, max_length=160)


class RefreshTokenRequest(BaseModel):
    refresh_token: str


class PasswordResetRequest(BaseModel):
    email: str


class PasswordResetConfirmRequest(BaseModel):
    token: str  # verification or reset token
    new_password: str


class ClientCreate(BaseModel):
    name: str = Field(min_length=2, max_length=160)


class SocialAccountCreate(BaseModel):
    client_id: str
    platform: Literal["youtube", "facebook", "instagram", "tiktok"]
    display_name: str = Field(min_length=1, max_length=160)


class ContentCreate(BaseModel):
    client_id: str
    source_video_id: str
    source_url: HttpUrl
    title: str = ""
    description: str = ""


class PublishRequest(BaseModel):
    social_account_id: str
    scheduled_at: datetime | None = None


class AuditEventCreate(BaseModel):
    action: str = Field(min_length=1, max_length=100)
    resource_type: str = Field(min_length=1, max_length=80)
    resource_id: Optional[str] = Field(default=None, max_length=36)
    details: dict = {}


class MembershipInviteCreate(BaseModel):
    email: str
    role: Literal["owner", "admin", "manager", "editor", "viewer"]