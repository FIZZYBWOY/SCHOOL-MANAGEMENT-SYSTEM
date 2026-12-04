from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field


class UserBase(BaseModel):
    email: EmailStr
    full_name: str = Field(..., min_length=1, max_length=255)


class UserCreate(UserBase):
    password: str = Field(..., min_length=8, max_length=128)
    role_id: UUID
    tenant_id: UUID


class AdminUserCreate(UserBase):
    """Platform-admin user creation — role given by name, not UUID."""
    password: str = Field(..., min_length=8, max_length=128)
    role: str = Field(..., min_length=1, max_length=50)
    tenant_id: UUID


class AdminUserUpdate(BaseModel):
    email: Optional[EmailStr] = None
    full_name: Optional[str] = Field(None, min_length=1, max_length=255)
    is_active: Optional[bool] = None
    role: Optional[str] = Field(None, min_length=1, max_length=50)


class UserUpdate(BaseModel):
    email: Optional[EmailStr] = None
    full_name: Optional[str] = Field(None, min_length=1, max_length=255)
    is_active: Optional[bool] = None
    role_id: Optional[UUID] = None


class UserResponse(UserBase):
    id: UUID
    tenant_id: UUID
    role_id: UUID
    role_name: str
    is_active: bool
    created_at: datetime

    model_config = {"from_attributes": True}
