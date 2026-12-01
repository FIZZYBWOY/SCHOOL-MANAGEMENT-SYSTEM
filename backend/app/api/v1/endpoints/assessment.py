from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.rbac import require_teacher_or_above
from app.core.security import get_current_tenant
from app.models.tenant import Tenant
from app.models.user import User
from app.schemas.assessment import (
    AssessmentCreate,
    AssessmentListResponse,
    AssessmentPublishRequest,
    AssessmentResponse,
    AssessmentTypeCreate,
    AssessmentTypeResponse,
    AssessmentTypeUpdate,
    AssessmentUpdate,
    BulkAssessmentCreate,
)
from app.services.assessment import AssessmentService, AssessmentTypeService

router = APIRouter(prefix="/assessments", tags=["assessments"])

assessment_type_service = AssessmentTypeService()
assessment_service = AssessmentService()


# Assessment Type endpoints
@router.post(
    "/types",
    response_model=AssessmentTypeResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_assessment_type(
    type_data: AssessmentTypeCreate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_teacher_or_above),
    tenant: Tenant = Depends(get_current_tenant),
):
    """Create a new assessment type."""
    existing = await assessment_type_service.get_by_code(db, tenant.id, type_data.code)
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Assessment type with this code already exists",
        )

    ip_address = request.client.host if request.client else None
    assessment_type = await assessment_type_service.create(
        db=db,
        tenant_id=tenant.id,
        actor_id=current_user.id,
        data=type_data.model_dump(),
        ip_address=ip_address,
    )
    await db.commit()
    await db.refresh(assessment_type)
    return assessment_type


@router.get(
    "/types",
    response_model=list[AssessmentTypeResponse],
)
async def list_assessment_types(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    is_active: Optional[bool] = Query(None),
    search: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_teacher_or_above),
    tenant: Tenant = Depends(get_current_tenant),
):
    """List assessment types for the current tenant."""
    types, _ = await assessment_type_service.get_by_tenant(
        db,
        tenant.id,
        skip=skip,
        limit=limit,
        is_active=is_active,
        search=search,
    )
    return types


@router.post(
    "/types/defaults",
    response_model=list[AssessmentTypeResponse],
    status_code=status.HTTP_201_CREATED,
)
async def create_default_assessment_types(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_teacher_or_above),
    tenant: Tenant = Depends(get_current_tenant),
):
    """Create default assessment types for the tenant."""
    types = await assessment_type_service.create_default_types(db, tenant.id)
    await db.commit()
    return types


@router.get(
    "/types/{type_id}",
    response_model=AssessmentTypeResponse,
)
async def get_assessment_type(
    type_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_teacher_or_above),
    tenant: Tenant = Depends(get_current_tenant),
):
    """Get an assessment type by ID."""
    assessment_type = await assessment_type_service.get_by_id(db, tenant.id, type_id)
    if not assessment_type:
        raise HTTPException(status_code=404, detail="Assessment type not found")
    return assessment_type


@router.patch(
    "/types/{type_id}",
    response_model=AssessmentTypeResponse,
)
async def update_assessment_type(
    type_id: UUID,
    type_data: AssessmentTypeUpdate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_teacher_or_above),
    tenant: Tenant = Depends(get_current_tenant),
):
    """Update an assessment type."""
    ip_address = request.client.host if request.client else None
    assessment_type = await assessment_type_service.update(
        db=db,
        tenant_id=tenant.id,
        actor_id=current_user.id,
        id=type_id,
        data=type_data.model_dump(exclude_unset=True),
        ip_address=ip_address,
    )
    if not assessment_type:
        raise HTTPException(status_code=404, detail="Assessment type not found")
    await db.commit()
    await db.refresh(assessment_type)
    return assessment_type


@router.delete(
    "/types/{type_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_assessment_type(
    type_id: UUID,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_teacher_or_above),
    tenant: Tenant = Depends(get_current_tenant),
):
    """Delete an assessment type."""
    ip_address = request.client.host if request.client else None
    success = await assessment_type_service.delete(
        db=db,
        tenant_id=tenant.id,
        actor_id=current_user.id,
        id=type_id,
        ip_address=ip_address,
    )
    if not success:
        raise HTTPException(status_code=404, detail="Assessment type not found")
    await db.commit()


# Assessment endpoints
@router.post(
    "",
    response_model=AssessmentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_assessment(
    assessment_data: AssessmentCreate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_teacher_or_above),
    tenant: Tenant = Depends(get_current_tenant),
):
    """Create a new assessment."""
    ip_address = request.client.host if request.client else None
    assessment = await assessment_service.create(
        db=db,
        tenant_id=tenant.id,
        actor_id=current_user.id,
        data=assessment_data.model_dump(),
        ip_address=ip_address,
    )
    await db.commit()
    await db.refresh(assessment)
    return assessment


@router.get(
    "",
    response_model=AssessmentListResponse,
)
async def list_assessments(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    academic_year_id: Optional[UUID] = Query(None),
    term_id: Optional[UUID] = Query(None),
    class_id: Optional[UUID] = Query(None),
    subject_id: Optional[UUID] = Query(None),
    assessment_type_id: Optional[UUID] = Query(None),
    is_published: Optional[bool] = Query(None),
    search: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_teacher_or_above),
    tenant: Tenant = Depends(get_current_tenant),
):
    """List assessments for the current tenant."""
    assessments, total = await assessment_service.get_by_tenant(
        db,
        tenant.id,
        skip=skip,
        limit=limit,
        academic_year_id=academic_year_id,
        term_id=term_id,
        class_id=class_id,
        subject_id=subject_id,
        assessment_type_id=assessment_type_id,
        is_published=is_published,
        search=search,
    )
    return AssessmentListResponse(assessments=assessments, total=total)


@router.post(
    "/bulk",
    response_model=list[AssessmentResponse],
    status_code=status.HTTP_201_CREATED,
)
async def create_bulk_assessments(
    bulk_data: BulkAssessmentCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_teacher_or_above),
    tenant: Tenant = Depends(get_current_tenant),
):
    """Create multiple assessments at once."""
    assessments = await assessment_service.create_bulk(db, tenant.id, bulk_data)
    await db.commit()
    return assessments


@router.post(
    "/publish",
    response_model=dict,
)
async def publish_assessments(
    publish_data: AssessmentPublishRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_teacher_or_above),
    tenant: Tenant = Depends(get_current_tenant),
):
    """Publish multiple assessments."""
    count = await assessment_service.publish_assessments(db, tenant.id, publish_data.assessment_ids)
    await db.commit()
    return {"published": count}


@router.get(
    "/{assessment_id}",
    response_model=AssessmentResponse,
)
async def get_assessment(
    assessment_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_teacher_or_above),
    tenant: Tenant = Depends(get_current_tenant),
):
    """Get an assessment by ID with details."""
    assessment = await assessment_service.get_with_details(db, tenant.id, assessment_id)
    if not assessment:
        raise HTTPException(status_code=404, detail="Assessment not found")
    return assessment


@router.patch(
    "/{assessment_id}",
    response_model=AssessmentResponse,
)
async def update_assessment(
    assessment_id: UUID,
    assessment_data: AssessmentUpdate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_teacher_or_above),
    tenant: Tenant = Depends(get_current_tenant),
):
    """Update an assessment."""
    ip_address = request.client.host if request.client else None
    assessment = await assessment_service.update(
        db=db,
        tenant_id=tenant.id,
        actor_id=current_user.id,
        id=assessment_id,
        data=assessment_data.model_dump(exclude_unset=True),
        ip_address=ip_address,
    )
    if not assessment:
        raise HTTPException(status_code=404, detail="Assessment not found")
    await db.commit()
    await db.refresh(assessment)
    return assessment


@router.delete(
    "/{assessment_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_assessment(
    assessment_id: UUID,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_teacher_or_above),
    tenant: Tenant = Depends(get_current_tenant),
):
    """Delete an assessment."""
    ip_address = request.client.host if request.client else None
    success = await assessment_service.delete(
        db=db,
        tenant_id=tenant.id,
        actor_id=current_user.id,
        id=assessment_id,
        ip_address=ip_address,
    )
    if not success:
        raise HTTPException(status_code=404, detail="Assessment not found")
    await db.commit()
