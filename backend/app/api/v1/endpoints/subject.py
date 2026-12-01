from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.rbac import require_teacher_or_above
from app.core.security import get_current_tenant
from app.models.class_ import LevelCategory
from app.models.subject import Subject
from app.models.tenant import Tenant
from app.models.user import User
from app.schemas.subject import (
    SubjectCreate,
    SubjectListResponse,
    SubjectResponse,
    SubjectUpdate,
)
from app.services.subject import SubjectService

router = APIRouter(prefix="/subjects", tags=["subjects"])

subject_service = SubjectService()


@router.post(
    "",
    response_model=SubjectResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_subject(
    subject_data: SubjectCreate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_teacher_or_above),
    tenant: Tenant = Depends(get_current_tenant),
):
    """Create a new subject."""
    existing = await subject_service.get_by_code(
        db, tenant.id, subject_data.code, level_category=subject_data.level_category
    )
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Subject with this code already exists for this level",
        )

    stmt = select(Subject).where(
        Subject.tenant_id == tenant.id,
        Subject.name == subject_data.name,
        Subject.level_category == subject_data.level_category,
    )
    if (await db.execute(stmt)).scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Subject with this name already exists for this level",
        )

    ip_address = request.client.host if request.client else None
    subject = await subject_service.create(
        db=db,
        tenant_id=tenant.id,
        actor_id=current_user.id,
        data=subject_data.model_dump(),
        ip_address=ip_address,
    )
    await db.commit()
    await db.refresh(subject)
    return subject


@router.get(
    "",
    response_model=SubjectListResponse,
)
async def list_subjects(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    level_category: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    is_core: Optional[bool] = Query(None),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_teacher_or_above),
    tenant: Tenant = Depends(get_current_tenant),
):
    """List subjects for the current tenant."""
    level_cat = LevelCategory(level_category) if level_category else None

    subjects, total = await subject_service.get_by_tenant(
        db,
        tenant.id,
        skip=skip,
        limit=limit,
        level_category=level_cat,
        search=search,
        is_core=is_core,
    )
    return SubjectListResponse(subjects=subjects, total=total)


@router.post(
    "/defaults",
    response_model=SubjectListResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_default_subjects(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_teacher_or_above),
    tenant: Tenant = Depends(get_current_tenant),
):
    """Create default UNEB subjects for the tenant."""
    subjects = await subject_service.create_default_subjects(db, tenant.id)
    await db.commit()
    return SubjectListResponse(subjects=subjects, total=len(subjects))


@router.get(
    "/{subject_id}",
    response_model=SubjectResponse,
)
async def get_subject(
    subject_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_teacher_or_above),
    tenant: Tenant = Depends(get_current_tenant),
):
    """Get a subject by ID."""
    subject = await subject_service.get_by_id(db, tenant.id, subject_id)
    if not subject:
        raise HTTPException(status_code=404, detail="Subject not found")
    return subject


@router.patch(
    "/{subject_id}",
    response_model=SubjectResponse,
)
async def update_subject(
    subject_id: UUID,
    subject_data: SubjectUpdate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_teacher_or_above),
    tenant: Tenant = Depends(get_current_tenant),
):
    """Update a subject."""
    ip_address = request.client.host if request.client else None
    subject = await subject_service.update(
        db=db,
        tenant_id=tenant.id,
        actor_id=current_user.id,
        id=subject_id,
        data=subject_data.model_dump(exclude_unset=True),
        ip_address=ip_address,
    )
    if not subject:
        raise HTTPException(status_code=404, detail="Subject not found")
    await db.commit()
    await db.refresh(subject)
    return subject


@router.delete(
    "/{subject_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_subject(
    subject_id: UUID,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_teacher_or_above),
    tenant: Tenant = Depends(get_current_tenant),
):
    """Delete a subject."""
    ip_address = request.client.host if request.client else None
    success = await subject_service.delete(
        db=db,
        tenant_id=tenant.id,
        actor_id=current_user.id,
        id=subject_id,
        ip_address=ip_address,
    )
    if not success:
        raise HTTPException(status_code=404, detail="Subject not found")
    await db.commit()
