from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.rbac import require_teacher_or_above
from app.core.security import get_current_tenant
from app.models.tenant import Tenant
from app.models.user import User
from app.schemas.mark import (
    BulkMarkCreate,
    MarkCreate,
    MarkEntryBatch,
    MarkEntryRequest,
    MarkListResponse,
    MarkResponse,
    MarkUpdate,
)
from app.services.mark import MarkService

router = APIRouter(prefix="/marks", tags=["marks"])

mark_service = MarkService()


@router.post(
    "",
    response_model=MarkResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_mark(
    mark_data: MarkCreate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_teacher_or_above),
    tenant: Tenant = Depends(get_current_tenant),
):
    """Create a new mark."""
    ip_address = request.client.host if request.client else None
    mark = await mark_service.create(
        db=db,
        tenant_id=tenant.id,
        actor_id=current_user.id,
        data=mark_data.model_dump(),
        ip_address=ip_address,
    )
    await db.commit()
    await db.refresh(mark)
    return mark


@router.get(
    "",
    response_model=MarkListResponse,
)
async def list_marks(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    student_id: Optional[UUID] = Query(None),
    assessment_id: Optional[UUID] = Query(None),
    subject_id: Optional[UUID] = Query(None),
    has_marks: Optional[bool] = Query(None),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_teacher_or_above),
    tenant: Tenant = Depends(get_current_tenant),
):
    """List marks for the current tenant."""
    marks, total = await mark_service.get_by_tenant(
        db,
        tenant.id,
        skip=skip,
        limit=limit,
        student_id=student_id,
        assessment_id=assessment_id,
        subject_id=subject_id,
        has_marks=has_marks,
    )
    return MarkListResponse(marks=marks, total=total)


@router.get(
    "/student/{student_id}/term/{term_id}",
    response_model=dict,
)
async def get_student_term_summary(
    student_id: UUID,
    term_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_teacher_or_above),
    tenant: Tenant = Depends(get_current_tenant),
):
    """Get mark summary for a student in a term."""
    summary = await mark_service.get_student_assessment_summary(
        db, tenant.id, student_id, term_id
    )
    return summary


@router.get(
    "/assessment/{assessment_id}",
    response_model=list[MarkResponse],
)
async def get_class_marks_for_assessment(
    assessment_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_teacher_or_above),
    tenant: Tenant = Depends(get_current_tenant),
):
    """Get all marks for a class assessment (for mark entry sheets)."""
    marks = await mark_service.get_class_marks_for_assessment(db, tenant.id, assessment_id)
    return marks


@router.post(
    "/entry",
    response_model=MarkResponse,
    status_code=status.HTTP_201_CREATED,
)
async def enter_mark(
    mark_data: MarkEntryRequest,
    request: Request,
    assessment_id: Optional[UUID] = Query(None),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_teacher_or_above),
    tenant: Tenant = Depends(get_current_tenant),
):
    """Enter/update a mark for a student in an assessment (idempotent)."""
    resolved_assessment_id = assessment_id or mark_data.assessment_id
    if not resolved_assessment_id:
        raise HTTPException(status_code=400, detail="assessment_id is required")
    mark_data.assessment_id = resolved_assessment_id
    ip_address = request.client.host if request.client else None
    mark = await mark_service.create_or_update_mark(
        db, tenant.id, mark_data, actor_id=current_user.id, ip_address=ip_address
    )
    await db.commit()
    await db.refresh(mark)
    return mark


@router.post(
    "/entry/batch",
    response_model=list[MarkResponse],
    status_code=status.HTTP_201_CREATED,
)
async def enter_marks_batch(
    batch: MarkEntryBatch,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_teacher_or_above),
    tenant: Tenant = Depends(get_current_tenant),
):
    """Enter/update multiple marks for an assessment."""
    ip_address = request.client.host if request.client else None
    marks = await mark_service.bulk_create_or_update(
        db, tenant.id, batch, actor_id=current_user.id, ip_address=ip_address
    )
    await db.commit()
    return marks


@router.post(
    "/bulk",
    response_model=list[MarkResponse],
    status_code=status.HTTP_201_CREATED,
)
async def create_bulk_marks(
    bulk_data: BulkMarkCreate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_teacher_or_above),
    tenant: Tenant = Depends(get_current_tenant),
):
    """Create multiple marks at once."""
    ip_address = request.client.host if request.client else None
    created = []
    for mark_data in bulk_data.marks:
        mark = await mark_service.create(
            db=db,
            tenant_id=tenant.id,
            actor_id=current_user.id,
            data=mark_data.model_dump(),
            ip_address=ip_address,
        )
        created.append(mark)
    await db.commit()
    for m in created:
        await db.refresh(m)
    return created


@router.post(
    "/auto-grade/{assessment_id}",
    response_model=dict,
)
async def auto_grade_assessment(
    assessment_id: UUID,
    request: Request,
    grading_scheme_id: UUID = Query(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_teacher_or_above),
    tenant: Tenant = Depends(get_current_tenant),
):
    """Auto-calculate grades for all marks in an assessment."""
    ip_address = request.client.host if request.client else None
    count = await mark_service.auto_grade_marks(
        db,
        tenant.id,
        assessment_id,
        grading_scheme_id,
        actor_id=current_user.id,
        ip_address=ip_address,
    )
    await db.commit()
    return {"graded": count}


@router.get(
    "/{mark_id}",
    response_model=MarkResponse,
)
async def get_mark(
    mark_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_teacher_or_above),
    tenant: Tenant = Depends(get_current_tenant),
):
    """Get a mark by ID."""
    mark = await mark_service.get_by_id(db, tenant.id, mark_id)
    if not mark:
        raise HTTPException(status_code=404, detail="Mark not found")
    return mark


@router.patch(
    "/{mark_id}",
    response_model=MarkResponse,
)
async def update_mark(
    mark_id: UUID,
    mark_data: MarkUpdate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_teacher_or_above),
    tenant: Tenant = Depends(get_current_tenant),
):
    """Update a mark."""
    ip_address = request.client.host if request.client else None
    mark = await mark_service.update(
        db=db,
        tenant_id=tenant.id,
        actor_id=current_user.id,
        id=mark_id,
        data=mark_data.model_dump(exclude_unset=True),
        ip_address=ip_address,
    )
    if not mark:
        raise HTTPException(status_code=404, detail="Mark not found")
    await db.commit()
    await db.refresh(mark)
    return mark


@router.delete(
    "/{mark_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_mark(
    mark_id: UUID,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_teacher_or_above),
    tenant: Tenant = Depends(get_current_tenant),
):
    """Delete a mark."""
    ip_address = request.client.host if request.client else None
    success = await mark_service.delete(
        db=db,
        tenant_id=tenant.id,
        actor_id=current_user.id,
        id=mark_id,
        ip_address=ip_address,
    )
    if not success:
        raise HTTPException(status_code=404, detail="Mark not found")
    await db.commit()
