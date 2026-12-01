from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.rbac import require_teacher_or_above
from app.core.security import get_current_tenant
from app.models.report_card import ReportCardStatus
from app.models.tenant import Tenant
from app.models.user import User
from app.schemas.report_card import (
    ReportCardCreate,
    ReportCardGenerateRequest,
    ReportCardListResponse,
    ReportCardPublishRequest,
    ReportCardResponse,
    ReportCardUpdate,
    ReportCardVerificationResponse,
)
from app.services.report_card import ReportCardService

router = APIRouter(prefix="/report-cards", tags=["report-cards"])

report_card_service = ReportCardService()


@router.post(
    "",
    response_model=ReportCardResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_report_card(
    report_card_data: ReportCardCreate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_teacher_or_above),
    tenant: Tenant = Depends(get_current_tenant),
):
    """Create a new report card."""
    ip_address = request.client.host if request.client else None
    report_card = await report_card_service.create(
        db=db,
        tenant_id=tenant.id,
        actor_id=current_user.id,
        data=report_card_data.model_dump(),
        ip_address=ip_address,
    )
    await db.commit()
    detailed = await report_card_service.get_with_details(db, tenant.id, report_card.id)
    return detailed


@router.get(
    "",
    response_model=ReportCardListResponse,
)
async def list_report_cards(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    student_id: Optional[UUID] = Query(None),
    academic_year_id: Optional[UUID] = Query(None),
    term_id: Optional[UUID] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_teacher_or_above),
    tenant: Tenant = Depends(get_current_tenant),
):
    """List report cards for the current tenant."""
    status_enum = ReportCardStatus(status_filter) if status_filter else None

    report_cards, total = await report_card_service.get_by_tenant(
        db,
        tenant.id,
        skip=skip,
        limit=limit,
        student_id=student_id,
        academic_year_id=academic_year_id,
        term_id=term_id,
        status=status_enum,
    )
    return ReportCardListResponse(report_cards=report_cards, total=total)


@router.post(
    "/generate",
    response_model=list[ReportCardResponse],
    status_code=status.HTTP_201_CREATED,
)
async def generate_report_cards(
    request_body: ReportCardGenerateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_teacher_or_above),
    tenant: Tenant = Depends(get_current_tenant),
):
    """Generate report cards for multiple students."""
    report_cards = await report_card_service.generate_report_cards(db, tenant.id, request_body)
    await db.commit()
    return report_cards


@router.post(
    "/publish",
    response_model=dict,
)
async def publish_report_cards(
    request_body: ReportCardPublishRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_teacher_or_above),
    tenant: Tenant = Depends(get_current_tenant),
):
    """Publish multiple report cards."""
    count = await report_card_service.publish_report_cards(db, tenant.id, request_body)
    await db.commit()
    return {"published": count}


@router.get(
    "/verify/{token}",
    response_model=ReportCardVerificationResponse,
)
async def verify_report_card(
    token: str,
    db: AsyncSession = Depends(get_db),
):
    """Verify a report card by QR code token (public endpoint)."""
    result = await report_card_service.verify_report_card(db, token)
    if not result:
        raise HTTPException(status_code=404, detail="Invalid or expired verification token")
    return result


@router.get(
    "/{report_card_id}",
    response_model=ReportCardResponse,
)
async def get_report_card(
    report_card_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_teacher_or_above),
    tenant: Tenant = Depends(get_current_tenant),
):
    """Get a report card by ID with full details."""
    report_card = await report_card_service.get_with_details(db, tenant.id, report_card_id)
    if not report_card:
        raise HTTPException(status_code=404, detail="Report card not found")
    return report_card


@router.patch(
    "/{report_card_id}",
    response_model=ReportCardResponse,
)
async def update_report_card(
    report_card_id: UUID,
    report_card_data: ReportCardUpdate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_teacher_or_above),
    tenant: Tenant = Depends(get_current_tenant),
):
    """Update a report card."""
    ip_address = request.client.host if request.client else None
    report_card = await report_card_service.update(
        db=db,
        tenant_id=tenant.id,
        actor_id=current_user.id,
        id=report_card_id,
        data=report_card_data.model_dump(exclude_unset=True),
        ip_address=ip_address,
    )
    if not report_card:
        raise HTTPException(status_code=404, detail="Report card not found")
    await db.commit()
    detailed = await report_card_service.get_with_details(db, tenant.id, report_card.id)
    return detailed


@router.delete(
    "/{report_card_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_report_card(
    report_card_id: UUID,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_teacher_or_above),
    tenant: Tenant = Depends(get_current_tenant),
):
    """Delete a report card."""
    ip_address = request.client.host if request.client else None
    success = await report_card_service.delete(
        db=db,
        tenant_id=tenant.id,
        actor_id=current_user.id,
        id=report_card_id,
        ip_address=ip_address,
    )
    if not success:
        raise HTTPException(status_code=404, detail="Report card not found")
    await db.commit()
