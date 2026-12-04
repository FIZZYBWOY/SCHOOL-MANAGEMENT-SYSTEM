from datetime import date, datetime
from pydantic import BaseModel, Field, field_validator
from typing import Optional
import uuid
import re

from app.models.student import Gender, BoardingStatus, StudentStatus


class StudentBase(BaseModel):
    admission_number: str = Field(..., min_length=1, max_length=50)
    first_name: str = Field(..., min_length=1, max_length=100)
    last_name: str = Field(..., min_length=1, max_length=100)
    other_names: Optional[str] = Field(None, max_length=200)
    gender: Gender
    date_of_birth: date
    boarding_status: BoardingStatus
    class_id: Optional[uuid.UUID] = None

    @field_validator("admission_number")
    @classmethod
    def validate_admission_number(cls, v: str) -> str:
        if not re.match(r"^[A-Za-z0-9\-_]+$", v):
            raise ValueError("Admission number must contain only alphanumeric characters, hyphens, and underscores")
        return v


class StudentCreate(StudentBase):
    status: StudentStatus = StudentStatus.ACTIVE


class StudentUpdate(BaseModel):
    admission_number: Optional[str] = Field(None, min_length=1, max_length=50)
    first_name: Optional[str] = Field(None, min_length=1, max_length=100)
    last_name: Optional[str] = Field(None, min_length=1, max_length=100)
    other_names: Optional[str] = Field(None, max_length=200)
    gender: Optional[Gender] = None
    date_of_birth: Optional[date] = None
    boarding_status: Optional[BoardingStatus] = None
    class_id: Optional[uuid.UUID] = None
    status: Optional[StudentStatus] = None

    @field_validator("admission_number")
    @classmethod
    def validate_admission_number(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and not re.match(r"^[A-Za-z0-9\-_]+$", v):
            raise ValueError("Admission number must contain only alphanumeric characters, hyphens, and underscores")
        return v


class StudentResponse(StudentBase):
    id: uuid.UUID
    tenant_id: uuid.UUID
    status: StudentStatus
    created_at: datetime
    class_name: Optional[str] = None

    model_config = {"from_attributes": True}


class StudentListResponse(BaseModel):
    students: list[StudentResponse]
    total: int
    page: int
    page_size: int