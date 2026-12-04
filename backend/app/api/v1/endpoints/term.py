from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.rbac import require_headteacher_or_above, require_teacher_or_above
from app.core.security import get_current_tenant
from app.models.term import Term
from app.schemas.term import TermCreate, TermResponse, TermUpdate
from app.services.term import TermService

router = APIRouter(prefix="/terms", tags=["terms"])

term_service = TermService()


@router.post("", response_model=TermResponse, status_code=status.HTTP_201_CREATED)
async def create_term(
    request: Request,
    term_data: TermCreate,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[UUID, Depends(require_headteacher_or_above)],
    tenant: Annotated[UUID, Depends(get_current_tenant)],
) -> TermResponse:
    """Create a new term."""
    # Verify academic year belongs to tenant
    result = await db.execute(
        select(Term).where(Term.id == term_data.academic_year_id)  # This is wrong, need AcademicYear
    )
    # Fix: we need to check AcademicYear
    from app.models.academic_year import AcademicYear
    ay_result = await db.execute(
        select(AcademicYear).where(
            AcademicYear.id == term_data.academic_year_id,
            AcademicYear.tenant_id == tenant.id,
        )
    )
    if not ay_result.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Academic year not found in this tenant")

    term = await term_service.create(
        db=db,
        tenant_id=tenant.id,
        actor_id=current_user.id,
        data=term_data.model_dump(),
        ip_address=request.client.host if request.client else None,
    )
    return TermResponse.model_validate(term)


@router.get("", response_model=list[TermResponse])
async def list_terms(
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[UUID, Depends(require_teacher_or_above)],
    tenant: Annotated[UUID, Depends(get_current_tenant)],
    academic_year_id: UUID | None = None,
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
) -> list[TermResponse]:
    """List terms for the current tenant."""
    from sqlalchemy import select
    query = select(Term).where(Term.tenant_id == tenant.id)
    if academic_year_id:
        query = query.where(Term.academic_year_id == academic_year_id)
    query = query.offset(skip).limit(limit).order_by(Term.start_date.desc())
    result = await db.execute(query)
    terms = result.scalars().all()
    return [TermResponse.model_validate(t) for t in terms]


@router.get("/{term_id}", response_model=TermResponse)
async def get_term(
    term_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[UUID, Depends(require_teacher_or_above)],
    tenant: Annotated[UUID, Depends(get_current_tenant)],
) -> TermResponse:
    """Get a term by ID."""
    term = await term_service.get_by_id(db, tenant.id, term_id)
    if not term:
        raise HTTPException(status_code=404, detail="Term not found")
    return TermResponse.model_validate(term)


@router.patch("/{term_id}", response_model=TermResponse)
async def update_term(
    request: Request,
    term_id: UUID,
    term_data: TermUpdate,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[UUID, Depends(require_headteacher_or_above)],
    tenant: Annotated[UUID, Depends(get_current_tenant)],
) -> TermResponse:
    """Update a term."""
    update_data = term_data.model_dump(exclude_unset=True)
    term = await term_service.update(
        db=db,
        tenant_id=tenant.id,
        actor_id=current_user.id,
        id=term_id,
        data=update_data,
        ip_address=request.client.host if request.client else None,
    )
    if not term:
        raise HTTPException(status_code=404, detail="Term not found")
    return TermResponse.model_validate(term)


@router.post("/{term_id}/set-current", response_model=TermResponse)
async def set_current_term(
    request: Request,
    term_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[UUID, Depends(require_headteacher_or_above)],
    tenant: Annotated[UUID, Depends(get_current_tenant)],
) -> TermResponse:
    """Set a term as the current one for its academic year."""
    term = await term_service.set_current(
        db=db,
        tenant_id=tenant.id,
        actor_id=current_user.id,
        term_id=term_id,
        ip_address=request.client.host if request.client else None,
    )
    if not term:
        raise HTTPException(status_code=404, detail="Term not found")
    return TermResponse.model_validate(term)


@router.delete("/{term_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_term(
    request: Request,
    term_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[UUID, Depends(require_headteacher_or_above)],
    tenant: Annotated[UUID, Depends(get_current_tenant)],
) -> None:
    """Delete a term."""
    deleted = await term_service.delete(
        db=db,
        tenant_id=tenant.id,
        actor_id=current_user.id,
        id=term_id,
        ip_address=request.client.host if request.client else None,
    )
    if not deleted:
        raise HTTPException(status_code=404, detail="Term not found")