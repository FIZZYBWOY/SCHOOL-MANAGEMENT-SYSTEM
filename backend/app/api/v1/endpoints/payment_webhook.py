from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.rbac import require_any_authenticated
from app.core.security import get_current_tenant
from app.models.tenant import Tenant
from app.schemas.payment_webhook import (
    WebhookProcessRequest,
    WebhookProcessResponse,
)
from app.services.payment_webhook import PaymentWebhookService

router = APIRouter(prefix="/payments", tags=["payments"])

webhook_service = PaymentWebhookService()


@router.post(
    "/webhook",
    response_model=WebhookProcessResponse,
    summary="Process payment webhook",
)
async def process_payment_webhook(
    request: Request,
    payload: WebhookProcessRequest,
    db: AsyncSession = Depends(get_db),
    x_signature: str | None = Header(None, alias="X-Signature"),
    x_webhook_source: str | None = Header(None, alias="X-Webhook-Source"),
):
    """
    Process a payment webhook from mobile money providers or manual entry.

    This endpoint is idempotent - duplicate requests with the same
    (tenant_id, provider, external_tx_id) will not double-credit the student.

    Signature verification is performed when provider secrets are configured.
    """
    if not payload.tenant_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="tenant_id is required in webhook payload",
        )

    tenant_result = await db.execute(
        select(Tenant).where(Tenant.id == payload.tenant_id, Tenant.is_active == True)
    )
    tenant = tenant_result.scalar_one_or_none()
    if not tenant:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Tenant not found or inactive",
        )

    ip_address = request.client.host if request.client else None

    result = await webhook_service.process_webhook(
        db=db,
        tenant_id=tenant.id,
        provider=payload.provider,
        external_tx_id=payload.external_tx_id,
        student_admission_number=payload.student_admission_number,
        amount=payload.amount,
        payload=payload.payload,
        signature=payload.signature or x_signature,
        ip_address=ip_address,
        actor_id=None,  # Webhooks are typically system-initiated
    )

    return WebhookProcessResponse(**result)


@router.post(
    "/webhook/manual",
    response_model=WebhookProcessResponse,
    summary="Process manual payment webhook (for testing/admin)",
)
async def process_manual_payment(
    payload: WebhookProcessRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(require_any_authenticated),
    tenant: Tenant = Depends(get_current_tenant),
):
    """
    Process a manual payment entry via webhook format.
    Requires authentication (unlike the provider webhook endpoint).
    """
    ip_address = request.client.host if request.client else None

    result = await webhook_service.process_webhook(
        db=db,
        tenant_id=tenant.id,
        provider=payload.provider,
        external_tx_id=payload.external_tx_id,
        student_admission_number=payload.student_admission_number,
        amount=payload.amount,
        payload=payload.payload,
        signature=payload.signature,
        ip_address=ip_address,
        actor_id=current_user.id,
    )

    return WebhookProcessResponse(**result)