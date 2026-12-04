from datetime import date, datetime
from pydantic import BaseModel, Field
from typing import Optional
from uuid import UUID


class AcademicYearBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    start_date: date
    end_date: date


class AcademicYearCreate(AcademicYearBase):
    is_current: bool = False


class AcademicYearUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    is_current: Optional[bool] = None


class AcademicYearResponse(AcademicYearBase):
    id: UUID
    tenant_id: UUID
    is_current: bool
    created_at: datetime

    model_config = {"from_attributes": True}