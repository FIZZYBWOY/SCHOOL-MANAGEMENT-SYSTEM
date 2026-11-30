from datetime import datetime
from typing import Optional
from uuid import UUID
from pydantic import BaseModel, Field, field_validator
from decimal import Decimal


class FeeStructureBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    academic_year_id: UUID
    term_id: Optional[UUID] = None
    class_id: Optional[UUID] = None
    boarding_status: Optional[str] = Field(None, max_length=50)
    amount: Decimal = Field(..., ge=0, decimal_places=2)
    is_active: bool = True


class FeeStructureCreate(FeeStructureBase):
    pass


class FeeStructureUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    academic_year_id: Optional[UUID] = None
    term_id: Optional[UUID] = None
    class_id: Optional[UUID] = None
    boarding_status: Optional[str] = Field(None, max_length=50)
    amount: Optional[Decimal] = Field(None, ge=0, decimal_places=2)
    is_active: Optional[bool] = None


class FeeStructureResponse(FeeStructureBase):
    id: UUID
    tenant_id: UUID
    created_at: datetime

    model_config = {"from_attributes": True}