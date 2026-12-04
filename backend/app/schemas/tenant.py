from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, Field, field_validator
import re


class TenantBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=255, description="Tenant name")
    slug: str = Field(..., min_length=1, max_length=100, description="URL-friendly slug")

    @field_validator("slug")
    @classmethod
    def validate_slug(cls, v: str) -> str:
        if not re.match(r"^[a-z0-9-]+$", v):
            raise ValueError("Slug must contain only lowercase letters, numbers, and hyphens")
        return v


class TenantCreate(TenantBase):
    pass


class TenantOnboardRequest(TenantCreate):
    """Create a tenant plus an optional initial director/admin user."""
    admin_email: Optional[str] = Field(None, max_length=255)
    admin_password: Optional[str] = Field(None, min_length=8, max_length=128)
    admin_full_name: Optional[str] = Field(None, max_length=255)


class TenantUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    is_active: Optional[bool] = None


class TenantResponse(TenantBase):
    id: UUID
    is_active: bool
    created_at: datetime

    model_config = {"from_attributes": True}
