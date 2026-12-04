from datetime import datetime

from pydantic import BaseModel, EmailStr, Field, field_validator
from typing import Optional
import uuid
import re


class GuardianBase(BaseModel):
    full_name: str = Field(..., min_length=1, max_length=255)
    phone_number: str = Field(..., min_length=1, max_length=30)
    email: Optional[EmailStr] = None
    relationship_type: str = Field(..., min_length=1, max_length=100)
    user_id: Optional[uuid.UUID] = None

    @field_validator("phone_number")
    @classmethod
    def validate_phone_number(cls, v: str) -> str:
        if not re.match(r"^\+?[\d\s\-\(\)]{7,30}$", v):
            raise ValueError("Invalid phone number format")
        return v


class GuardianCreate(GuardianBase):
    pass


class GuardianUpdate(BaseModel):
    full_name: Optional[str] = Field(None, min_length=1, max_length=255)
    phone_number: Optional[str] = Field(None, min_length=1, max_length=30)
    email: Optional[EmailStr] = None
    relationship_type: Optional[str] = Field(None, min_length=1, max_length=100)
    user_id: Optional[uuid.UUID] = None

    @field_validator("phone_number")
    @classmethod
    def validate_phone_number(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and not re.match(r"^\+?[\d\s\-\(\)]{7,30}$", v):
            raise ValueError("Invalid phone number format")
        return v


class GuardianResponse(GuardianBase):
    id: uuid.UUID
    tenant_id: uuid.UUID
    created_at: datetime

    model_config = {"from_attributes": True}


class StudentGuardianLink(BaseModel):
    student_id: uuid.UUID
    guardian_id: uuid.UUID
    is_primary_contact: bool = False


class StudentGuardianResponse(BaseModel):
    id: str
    tenant_id: str
    student_id: str
    guardian_id: str
    is_primary_contact: bool
    created_at: str
    guardian: Optional[GuardianResponse] = None

    model_config = {"from_attributes": True}