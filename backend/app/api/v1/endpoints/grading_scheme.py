from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.rbac import require_teacher_or_above
from app.core.security import get_current_tenant
from app.models.class_ import LevelCategory
from app.models.grading_scheme import GradingScheme, GradingSchemeType
from app.models.tenant import Tenant
from app.models.user import User
from app.schemas.grading_scheme import (
    GradingSchemeCreate,
    GradingSchemeListResponse,
    GradingSchemeResponse,
    GradingSchemeUpdate,
)
from app.services.grading_scheme import GradingSchemeService

router = APIRouter(prefix="/grading-schemes", tags=["grading-schemes"])

grading_scheme_service = GradingSchemeService()


@router.post(
    "",
    response_model=GradingSchemeResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_grading_scheme(
    scheme_data: GradingSchemeCreate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_teacher_or_above),
    tenant: Tenant = Depends(get_current_tenant),
):
    """Create a new grading scheme."""
    stmt = select(GradingScheme).where(
        GradingScheme.tenant_id == tenant.id,
        GradingScheme.name == scheme_data.name,
        GradingScheme.level_category == scheme_data.level_category,
    )
    if (await db.execute(stmt)).scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Grading scheme with this name already exists for this level",
        )

    ip_address = request.client.host if request.client else None
    scheme = await grading_scheme_service.create(
        db=db,
        tenant_id=tenant.id,
        actor_id=current_user.id,
        data=scheme_data.model_dump(),
        ip_address=ip_address,
    )
    if scheme.is_default:
        await grading_scheme_service.set_as_default(db, tenant.id, scheme.id)
    await db.commit()
    await db.refresh(scheme)
    return scheme


@router.get(
    "",
    response_model=GradingSchemeListResponse,
)
async def list_grading_schemes(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    scheme_type: Optional[str] = Query(None),
    level_category: Optional[str] = Query(None),
    is_active: Optional[bool] = Query(None),
    search: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_teacher_or_above),
    tenant: Tenant = Depends(get_current_tenant),
):
    """List grading schemes for the current tenant."""
    s_type = GradingSchemeType(scheme_type) if scheme_type else None
    level_cat = LevelCategory(level_category) if level_category else None

    schemes, total = await grading_scheme_service.get_by_tenant(
        db,
        tenant.id,
        skip=skip,
        limit=limit,
        scheme_type=s_type,
        level_category=level_cat,
        is_active=is_active,
        search=search,
    )
    return GradingSchemeListResponse(grading_schemes=schemes, total=total)


@router.get(
    "/default",
    response_model=GradingSchemeResponse,
)
async def get_default_scheme(
    level_category: str = Query(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_teacher_or_above),
    tenant: Tenant = Depends(get_current_tenant),
):
    """Get default grading scheme for a level category."""
    scheme = await grading_scheme_service.get_default_for_level(
        db,
        tenant.id,
        LevelCategory(level_category),
    )
    if not scheme:
        raise HTTPException(status_code=404, detail="No default scheme found for this level")
    return scheme


@router.post(
    "/defaults",
    response_model=GradingSchemeListResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_default_schemes(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_teacher_or_above),
    tenant: Tenant = Depends(get_current_tenant),
):
    """Create default UNEB grading schemes for the tenant."""
    schemes = await grading_scheme_service.create_default_schemes(db, tenant.id)
    await db.commit()
    return GradingSchemeListResponse(grading_schemes=schemes, total=len(schemes))


@router.get(
    "/{scheme_id}",
    response_model=GradingSchemeResponse,
)
async def get_grading_scheme(
    scheme_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_teacher_or_above),
    tenant: Tenant = Depends(get_current_tenant),
):
    """Get a grading scheme by ID."""
    scheme = await grading_scheme_service.get_by_id(db, tenant.id, scheme_id)
    if not scheme:
        raise HTTPException(status_code=404, detail="Grading scheme not found")
    return scheme


@router.patch(
    "/{scheme_id}",
    response_model=GradingSchemeResponse,
)
async def update_grading_scheme(
    scheme_id: UUID,
    scheme_data: GradingSchemeUpdate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_teacher_or_above),
    tenant: Tenant = Depends(get_current_tenant),
):
    """Update a grading scheme."""
    ip_address = request.client.host if request.client else None
    scheme = await grading_scheme_service.update(
        db=db,
        tenant_id=tenant.id,
        actor_id=current_user.id,
        id=scheme_id,
        data=scheme_data.model_dump(exclude_unset=True),
        ip_address=ip_address,
    )
    if not scheme:
        raise HTTPException(status_code=404, detail="Grading scheme not found")
    await db.commit()
    await db.refresh(scheme)
    return scheme


@router.delete(
    "/{scheme_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_grading_scheme(
    scheme_id: UUID,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_teacher_or_above),
    tenant: Tenant = Depends(get_current_tenant),
):
    """Delete a grading scheme."""
    ip_address = request.client.host if request.client else None
    success = await grading_scheme_service.delete(
        db=db,
        tenant_id=tenant.id,
        actor_id=current_user.id,
        id=scheme_id,
        ip_address=ip_address,
    )
    if not success:
        raise HTTPException(status_code=404, detail="Grading scheme not found")
    await db.commit()


@router.post(
    "/{scheme_id}/set-default",
    response_model=GradingSchemeResponse,
)
async def set_default_scheme(
    scheme_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_teacher_or_above),
    tenant: Tenant = Depends(get_current_tenant),
):
    """Set a grading scheme as default for its level category."""
    scheme = await grading_scheme_service.set_as_default(db, tenant.id, scheme_id)
    if not scheme:
        raise HTTPException(status_code=404, detail="Grading scheme not found")
    await db.commit()
    await db.refresh(scheme)
    return scheme
