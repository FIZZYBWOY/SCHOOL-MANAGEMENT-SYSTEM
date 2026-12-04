from datetime import date, datetime
from pydantic import BaseModel, Field
from typing import Optional
import uuid


class TermBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    start_date: date
    end_date: date
    academic_year_id: uuid.UUID


class TermCreate(TermBase):
    is_current: bool = False


class TermUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    is_current: Optional[bool] = None


class TermResponse(TermBase):
    id: uuid.UUID
    tenant_id: uuid.UUID
    academic_year_id: uuid.UUID
    is_current: bool
    created_at: datetime

    model_config = {"from_attributes": True}