from datetime import datetime
from typing import Optional
from uuid import UUID
from pydantic import BaseModel, Field
from decimal import Decimal

from app.models.ledger_entry import LedgerEntryType, LedgerEntrySource


class LedgerEntryBase(BaseModel):
    student_id: UUID
    invoice_id: Optional[UUID] = None
    entry_type: LedgerEntryType
    amount: Decimal = Field(..., gt=0, decimal_places=2)
    source: LedgerEntrySource
    reference_id: str = Field(..., min_length=1, max_length=100)
    description: Optional[str] = Field(None, max_length=500)


class LedgerEntryCreate(LedgerEntryBase):
    pass


class LedgerEntryResponse(LedgerEntryBase):
    id: str
    tenant_id: str
    created_by_user_id: Optional[str] = None
    created_at: datetime

    model_config = {"from_attributes": True}


class StudentBalanceResponse(BaseModel):
    """Student fee balance computed from ledger entries."""
    student_id: str
    tenant_id: str
    total_debits: Decimal = Field(default=0, decimal_places=2)
    total_credits: Decimal = Field(default=0, decimal_places=2)
    balance: Decimal = Field(default=0, decimal_places=2)
    # Balance is positive when student owes money (debits > credits)
    # Balance is negative when student has credit (credits > debits)