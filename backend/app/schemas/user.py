from pydantic import BaseModel, EmailStr, Field
from typing import Optional
import uuid


class UserBase(BaseModel):
    email: EmailStr
    full_name: str = Field(..., min_length=1, max_length=255)


class UserCreate(UserBase):
    password: str = Field(..., min_length=8, max_length=128)
    role_id: uuid.UUID
    tenant_id: uuid.UUID


class UserUpdate(BaseModel):
    email: Optional[EmailStr] = None
    full_name: Optional[str] = Field(None, min_length=1, max_length=255)
    is_active: Optional[bool] = None
    role_id: Optional[uuid.UUID] = None


class UserResponse(UserBase):
    id: str
    tenant_id: str
    role_id: str
    role_name: str
    is_active: bool
    created_at: str

    model_config = {"from_attributes": True}