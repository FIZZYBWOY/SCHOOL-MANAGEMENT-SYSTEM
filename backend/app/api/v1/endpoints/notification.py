from typing import List
from uuid import UUID
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.rbac import require_bursar_or_above, require_headteacher_or_above, require_any_authenticated
from app.core.security import get_current_user, get_current_tenant
from app.models.notification import NotificationChannel, NotificationEventType, NotificationProvider, NotificationStatus
from app.models.tenant import Tenant
from app.models.user import User
from app.schemas.notification import (
    BulkFeeReminderRequest,
    NotificationDispatchRequest,
    NotificationLogListResponse,
    NotificationLogResponse,
    NotificationTemplateCreate,
    NotificationTemplateListResponse,
    NotificationTemplateResponse,
    NotificationTemplateUpdate,
)
from app.services.notification import NotificationService, get_sms_provider, MockSMSProvider

router = APIRouter(prefix="/notifications", tags=["notifications"])

notification_service = NotificationService(sms_provider=MockSMSProvider())


# ------------------------------------------------------------------
# Template Management (bursar+ for write, any authenticated for read)
# ------------------------------------------------------------------

@router.post(
    "/templates",
    response_model=NotificationTemplateResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a notification template",
)
async def create_notification_template(
    data: NotificationTemplateCreate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_bursar_or_above),
    tenant: Tenant = Depends(get_current_tenant),
):
    """Create a new notification template for the current tenant. Requires bursar role or above."""
    ip_address = request.client.host if request.client else None
    template = await notification_service.create_template(
        db=db,
        tenant_id=tenant.id,
        actor_id=current_user.id,
        data=data.model_dump(),
        ip_address=ip_address,
    )
    await db.commit()
    return template


@router.get(
    "/templates",
    response_model=NotificationTemplateListResponse,
    summary="List notification templates",
)
async def list_notification_templates(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_any_authenticated),
    tenant: Tenant = Depends(get_current_tenant),
    event_type: NotificationEventType | None = Query(None, description="Filter by event type"),
    channel: NotificationChannel | None = Query(None, description="Filter by channel"),
    is_active: bool | None = Query(None, description="Filter by active status"),
    skip: int = Query(0, ge=0, description="Number of records to skip"),
    limit: int = Query(100, ge=1, le=500, description="Maximum number of records to return"),
):
    """List notification templates for the current tenant."""
    templates, total = await notification_service.list_templates(
        db=db,
        tenant_id=tenant.id,
        event_type=event_type,
        channel=channel,
        is_active=is_active,
        skip=skip,
        limit=limit,
    )
    return NotificationTemplateListResponse(
        templates=[NotificationTemplateResponse.model_validate(t) for t in templates],
        total=total,
    )


@router.get(
    "/templates/{template_id}",
    response_model=NotificationTemplateResponse,
    summary="Get a notification template by ID",
)
async def get_notification_template(
    template_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_any_authenticated),
    tenant: Tenant = Depends(get_current_tenant),
):
    """Get a notification template by ID."""
    from sqlalchemy import select
    from app.models.notification import NotificationTemplate

    stmt = select(NotificationTemplate).where(
        NotificationTemplate.id == template_id,
        NotificationTemplate.tenant_id == tenant.id,
    )
    template = (await db.execute(stmt)).scalar_one_or_none()
    if not template:
        raise HTTPException(status_code=404, detail="Template not found")
    return template


@router.patch(
    "/templates/{template_id}",
    response_model=NotificationTemplateResponse,
    summary="Update a notification template",
)
async def update_notification_template(
    template_id: UUID,
    data: NotificationTemplateUpdate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_bursar_or_above),
    tenant: Tenant = Depends(get_current_tenant),
):
    """Update a notification template. Requires bursar role or above."""
    ip_address = request.client.host if request.client else None
    template = await notification_service.update_template(
        db=db,
        tenant_id=tenant.id,
        actor_id=current_user.id,
        template_id=template_id,
        data=data.model_dump(exclude_unset=True),
        ip_address=ip_address,
    )
    if not template:
        raise HTTPException(status_code=404, detail="Template not found")
    await db.commit()
    return template


@router.delete(
    "/templates/{template_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a notification template",
)
async def delete_notification_template(
    template_id: UUID,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_bursar_or_above),
    tenant: Tenant = Depends(get_current_tenant),
):
    """Delete a notification template. Requires bursar role or above."""
    ip_address = request.client.host if request.client else None
    deleted = await notification_service.delete_template(
        db=db,
        tenant_id=tenant.id,
        actor_id=current_user.id,
        template_id=template_id,
        ip_address=ip_address,
    )
    if not deleted:
        raise HTTPException(status_code=404, detail="Template not found")
    await db.commit()


@router.post(
    "/templates/defaults",
    response_model=list[NotificationTemplateResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Create default notification templates",
)
async def create_default_templates(
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_bursar_or_above),
    tenant: Tenant = Depends(get_current_tenant),
):
    """Create default notification templates for the current tenant. Requires bursar role or above."""
    ip_address = request.client.host if request.client else None
    templates = await notification_service.create_default_templates(
        db=db,
        tenant_id=tenant.id,
        actor_id=current_user.id,
        ip_address=ip_address,
    )
    await db.commit()
    return templates


# ------------------------------------------------------------------
# Notification Dispatch
# ------------------------------------------------------------------

@router.post(
    "/send",
    response_model=NotificationLogResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Send a custom notification",
)
async def send_notification(
    data: NotificationDispatchRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_bursar_or_above),
    tenant: Tenant = Depends(get_current_tenant),
):
    """Send a custom notification. Requires bursar role or above."""
    ip_address = request.client.host if request.client else None

    # Validate: either student_id or guardian_id or recipient_phone must be provided
    if not data.student_id and not data.guardian_id and not data.recipient_phone:
        raise HTTPException(
            status_code=400,
            detail="At least one of student_id, guardian_id, or recipient_phone must be provided",
        )

    recipient_phone = data.recipient_phone
    student_id = data.student_id
    guardian_id = data.guardian_id

    # If student_id provided, look up primary guardian
    if student_id and not guardian_id and not recipient_phone:
        guardian = await notification_service.get_primary_guardian_for_student(
            db, tenant.id, student_id
        )
        if not guardian:
            raise HTTPException(status_code=404, detail="Student not found or has no primary guardian")
        recipient_phone = guardian.phone_number
        guardian_id = guardian.id

    # If guardian_id provided, look up guardian
    elif guardian_id and not recipient_phone:
        from app.models.guardian import Guardian
        from sqlalchemy import select
        stmt = select(Guardian).where(Guardian.id == guardian_id, Guardian.tenant_id == tenant.id)
        guardian = (await db.execute(stmt)).scalar_one_or_none()
        if not guardian:
            raise HTTPException(status_code=404, detail="Guardian not found")
        recipient_phone = guardian.phone_number

    if not recipient_phone:
        raise HTTPException(status_code=400, detail="Recipient phone number not available")

    # Build message body: use template if context provided, else use message_body directly
    if data.message_body:
        message_body = data.message_body
    elif data.context:
        message_body = await notification_service.render_template(
            db=db,
            tenant_id=tenant.id,
            event_type=data.event_type,
            context=data.context,
            channel=data.channel,
        )
    else:
        raise HTTPException(
            status_code=400,
            detail="Either message_body or context must be provided",
        )

    log = await notification_service.dispatch_notification(
        db=db,
        tenant_id=tenant.id,
        recipient_phone=recipient_phone,
        event_type=data.event_type,
        message_body=message_body,
        idempotency_key=data.idempotency_key,
        channel=data.channel,
        student_id=student_id,
        guardian_id=guardian_id,
        provider=data.provider,
        actor_id=current_user.id,
        ip_address=ip_address,
    )
    await db.commit()
    return NotificationLogResponse.model_validate(log)


@router.post(
    "/fee-reminders",
    response_model=list[NotificationLogResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Send bulk fee reminders",
)
async def send_bulk_fee_reminders(
    data: BulkFeeReminderRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_bursar_or_above),
    tenant: Tenant = Depends(get_current_tenant),
):
    """Send bulk fee reminders for multiple students. Requires bursar role or above."""
    ip_address = request.client.host if request.client else None

    results = []
    from app.services.ledger import LedgerService
    ledger_service = LedgerService()

    for student_id in data.student_ids:
        # Compute balance for this student
        balance_resp = await ledger_service.get_student_balance(db, tenant.id, student_id)
        if balance_resp.balance <= 0:
            # Skip students with zero or negative balance
            continue

        idempotency_key = f"{data.idempotency_prefix or 'fee_reminder'}:{student_id}"
        log = await notification_service.send_fee_reminder(
            db=db,
            tenant_id=tenant.id,
            student_id=student_id,
            balance=balance_resp.balance,
            idempotency_key=idempotency_key,
            channel=data.channel,
            provider=data.provider,
            actor_id=current_user.id,
            ip_address=ip_address,
        )
        if log:
            results.append(NotificationLogResponse.model_validate(log))

    await db.commit()
    return results


# ------------------------------------------------------------------
# Notification Logs
# ------------------------------------------------------------------

@router.get(
    "/logs",
    response_model=NotificationLogListResponse,
    summary="List notification delivery logs",
)
async def list_notification_logs(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_any_authenticated),
    tenant: Tenant = Depends(get_current_tenant),
    student_id: UUID | None = Query(None, description="Filter by student"),
    event_type: NotificationEventType | None = Query(None, description="Filter by event type"),
    status: NotificationStatus | None = Query(None, description="Filter by delivery status"),
    channel: NotificationChannel | None = Query(None, description="Filter by channel"),
    skip: int = Query(0, ge=0, description="Number of records to skip"),
    limit: int = Query(100, ge=1, le=500, description="Maximum number of records to return"),
):
    """List notification delivery logs for the current tenant.

    Parents only see logs for their own guardian account or linked children.
    """
    student_ids = None
    guardian_id = None
    if current_user.role and current_user.role.name == "parent":
        from app.api.v1.endpoints.parent import (
            get_parent_guardian,
            parent_linked_student_ids,
        )

        guardian = await get_parent_guardian(db, tenant.id, current_user.id)
        guardian_id = guardian.id if guardian else None
        student_ids = list(await parent_linked_student_ids(db, tenant.id, current_user.id))
        if student_id is not None and student_id not in student_ids:
            raise HTTPException(
                status_code=403,
                detail="You are not linked to this student.",
            )

    logs, total = await notification_service.list_logs(
        db=db,
        tenant_id=tenant.id,
        student_id=student_id,
        student_ids=student_ids,
        guardian_id=guardian_id,
        event_type=event_type,
        status=status,
        channel=channel,
        skip=skip,
        limit=limit,
    )
    return NotificationLogListResponse(
        logs=[NotificationLogResponse.model_validate(l) for l in logs],
        total=total,
    )


@router.get(
    "/logs/{log_id}",
    response_model=NotificationLogResponse,
    summary="Get a notification log by ID",
)
async def get_notification_log(
    log_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_any_authenticated),
    tenant: Tenant = Depends(get_current_tenant),
):
    """Get a notification log by ID."""
    from sqlalchemy import select
    from app.models.notification import NotificationLog

    stmt = select(NotificationLog).where(
        NotificationLog.id == log_id,
        NotificationLog.tenant_id == tenant.id,
    )
    log = (await db.execute(stmt)).scalar_one_or_none()
    if not log:
        raise HTTPException(status_code=404, detail="Notification log not found")

    if current_user.role and current_user.role.name == "parent":
        from app.api.v1.endpoints.parent import (
            get_parent_guardian,
            parent_linked_student_ids,
        )

        guardian = await get_parent_guardian(db, tenant.id, current_user.id)
        linked = await parent_linked_student_ids(db, tenant.id, current_user.id)
        own_guardian = guardian.id if guardian else None
        if log.guardian_id != own_guardian and (
            log.student_id is None or log.student_id not in linked
        ):
            raise HTTPException(status_code=403, detail="Not authorized to view this log")

    return NotificationLogResponse.model_validate(log)
