from datetime import date, datetime
from typing import Optional
from uuid import UUID
from pydantic import BaseModel, Field
from decimal import Decimal

from app.models.invoice import InvoiceStatus


class InvoiceBase(BaseModel):
    student_id: UUID
    fee_structure_id: Optional[UUID] = None
    invoice_number: Optional[str] = Field(None, min_length=1, max_length=50)
    total_amount: Optional[Decimal] = Field(None, ge=0, decimal_places=2)
    due_date: date


class InvoiceCreate(InvoiceBase):
    pass


class InvoiceUpdate(BaseModel):
    fee_structure_id: Optional[UUID] = None
    total_amount: Optional[Decimal] = Field(None, ge=0, decimal_places=2)
    status: Optional[InvoiceStatus] = None
    due_date: Optional[date] = None


class InvoiceResponse(InvoiceBase):
    id: UUID
    tenant_id: UUID
    status: InvoiceStatus
    created_at: datetime

    model_config = {"from_attributes": True}


class InvoiceWithBalance(InvoiceResponse):
    """Invoice with computed balance from ledger entries."""
    paid_amount: Decimal = Field(default=0, decimal_places=2)
    balance: Decimal = Field(default=0, decimal_places=2)