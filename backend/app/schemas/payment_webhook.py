from datetime import datetime
from typing import Optional, Dict, Any
from uuid import UUID
from pydantic import BaseModel, Field
from decimal import Decimal

from app.models.payment_webhook import PaymentProvider, WebhookStatus


class PaymentWebhookBase(BaseModel):
    provider: PaymentProvider
    external_tx_id: str = Field(..., min_length=1, max_length=100)
    student_admission_number: str = Field(..., min_length=1, max_length=50)
    amount: Decimal = Field(..., gt=0, decimal_places=2)
    payload: Optional[Dict[str, Any]] = None


class PaymentWebhookCreate(PaymentWebhookBase):
    pass


class PaymentWebhookResponse(PaymentWebhookBase):
    id: str
    tenant_id: str
    status: WebhookStatus
    created_at: datetime

    model_config = {"from_attributes": True}


class WebhookProcessRequest(BaseModel):
    """Request to process a payment webhook."""
    tenant_id: Optional[UUID] = None
    provider: PaymentProvider
    external_tx_id: str
    student_admission_number: str
    amount: Decimal = Field(..., gt=0, decimal_places=2)
    payload: Optional[Dict[str, Any]] = None
    signature: Optional[str] = None  # For signature verification


class WebhookProcessResponse(BaseModel):
    """Response from webhook processing."""
    webhook_id: str
    status: WebhookStatus
    message: str
    invoice_updated: bool = False
    ledger_entry_id: Optional[str] = None