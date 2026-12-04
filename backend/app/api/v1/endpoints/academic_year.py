from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.rbac import require_headteacher_or_above, require_teacher_or_above
from app.core.security import get_current_user, get_current_tenant
from app.models.academic_year import AcademicYear
from app.schemas.academic_year import (
    AcademicYearCreate,
    AcademicYearResponse,
    AcademicYearUpdate,
)
from app.services.academic_year import AcademicYearService

router = APIRouter(prefix="/academic-years", tags=["academic-years"])

academic_year_service = AcademicYearService()


@router.post("", response_model=AcademicYearResponse, status_code=status.HTTP_201_CREATED)
async def create_academic_year(
    request: Request,
    academic_year_data: AcademicYearCreate,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[UUID, Depends(require_headteacher_or_above)],
    tenant: Annotated[UUID, Depends(get_current_tenant)],
) -> AcademicYearResponse:
    """Create a new academic year."""
    academic_year = await academic_year_service.create(
        db=db,
        tenant_id=tenant.id,
        actor_id=current_user.id,
        data=academic_year_data.model_dump(),
        ip_address=request.client.host if request.client else None,
    )
    return AcademicYearResponse.model_validate(academic_year)


@router.get("", response_model=list[AcademicYearResponse])
async def list_academic_years(
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[UUID, Depends(require_teacher_or_above)],
    tenant: Annotated[UUID, Depends(get_current_tenant)],
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
) -> list[AcademicYearResponse]:
    """List academic years for the current tenant."""
    academic_years = await academic_year_service.list(db, tenant.id, skip, limit)
    return [AcademicYearResponse.model_validate(ay) for ay in academic_years]


@router.get("/{academic_year_id}", response_model=AcademicYearResponse)
async def get_academic_year(
    academic_year_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[UUID, Depends(require_teacher_or_above)],
    tenant: Annotated[UUID, Depends(get_current_tenant)],
) -> AcademicYearResponse:
    """Get an academic year by ID."""
    academic_year = await academic_year_service.get_by_id(db, tenant.id, academic_year_id)
    if not academic_year:
        raise HTTPException(status_code=404, detail="Academic year not found")
    return AcademicYearResponse.model_validate(academic_year)


@router.patch("/{academic_year_id}", response_model=AcademicYearResponse)
async def update_academic_year(
    request: Request,
    academic_year_id: UUID,
    academic_year_data: AcademicYearUpdate,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[UUID, Depends(require_headteacher_or_above)],
    tenant: Annotated[UUID, Depends(get_current_tenant)],
) -> AcademicYearResponse:
    """Update an academic year."""
    update_data = academic_year_data.model_dump(exclude_unset=True)
    academic_year = await academic_year_service.update(
        db=db,
        tenant_id=tenant.id,
        actor_id=current_user.id,
        id=academic_year_id,
        data=update_data,
        ip_address=request.client.host if request.client else None,
    )
    if not academic_year:
        raise HTTPException(status_code=404, detail="Academic year not found")
    return AcademicYearResponse.model_validate(academic_year)


@router.post("/{academic_year_id}/set-current", response_model=AcademicYearResponse)
async def set_current_academic_year(
    request: Request,
    academic_year_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[UUID, Depends(require_headteacher_or_above)],
    tenant: Annotated[UUID, Depends(get_current_tenant)],
) -> AcademicYearResponse:
    """Set an academic year as the current one."""
    academic_year = await academic_year_service.set_current(
        db=db,
        tenant_id=tenant.id,
        actor_id=current_user.id,
        academic_year_id=academic_year_id,
        ip_address=request.client.host if request.client else None,
    )
    if not academic_year:
        raise HTTPException(status_code=404, detail="Academic year not found")
    return AcademicYearResponse.model_validate(academic_year)


@router.delete("/{academic_year_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_academic_year(
    request: Request,
    academic_year_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[UUID, Depends(require_headteacher_or_above)],
    tenant: Annotated[UUID, Depends(get_current_tenant)],
) -> None:
    """Delete an academic year."""
    deleted = await academic_year_service.delete(
        db=db,
        tenant_id=tenant.id,
        actor_id=current_user.id,
        id=academic_year_id,
        ip_address=request.client.host if request.client else None,
    )
    if not deleted:
        raise HTTPException(status_code=404, detail="Academic year not found")