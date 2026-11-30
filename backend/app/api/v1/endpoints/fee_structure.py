from typing import List
from uuid import UUID
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.rbac import require_bursar_or_above
from app.core.security import get_current_user, get_current_tenant
from app.models.tenant import Tenant
from app.models.user import User
from app.schemas.fee_structure import (
    FeeStructureCreate,
    FeeStructureResponse,
    FeeStructureUpdate,
)
from app.services.fee_structure import FeeStructureService

router = APIRouter(prefix="/fee-structures", tags=["fee-structures"])

fee_structure_service = FeeStructureService()


@router.post(
    "",
    response_model=FeeStructureResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new fee structure",
)
async def create_fee_structure(
    data: FeeStructureCreate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_bursar_or_above),
    tenant: Tenant = Depends(get_current_tenant),
):
    """Create a new fee structure. Requires bursar role or above."""
    # Validate references
    is_valid, error = await fee_structure_service.validate_references(
        db=db,
        tenant_id=tenant.id,
        academic_year_id=data.academic_year_id,
        term_id=data.term_id,
        class_id=data.class_id,
    )
    if not is_valid:
        raise HTTPException(status_code=400, detail=error)

    # Check for duplicate
    existing = await fee_structure_service.get_by_name_year_term_class(
        db=db,
        tenant_id=tenant.id,
        name=data.name,
        academic_year_id=data.academic_year_id,
        term_id=data.term_id,
        class_id=data.class_id,
        boarding_status=data.boarding_status,
    )
    if existing:
        raise HTTPException(
            status_code=409,
            detail="Fee structure with these parameters already exists",
        )

    ip_address = request.client.host if request.client else None
    fee_structure = await fee_structure_service.create(
        db=db,
        tenant_id=tenant.id,
        actor_id=current_user.id,
        data=data.model_dump(),
        ip_address=ip_address,
    )
    await db.commit()
    return fee_structure


@router.get(
    "",
    response_model=List[FeeStructureResponse],
    summary="List fee structures",
)
async def list_fee_structures(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    tenant: Tenant = Depends(get_current_tenant),
    academic_year_id: UUID | None = Query(None, description="Filter by academic year"),
    term_id: UUID | None = Query(None, description="Filter by term"),
    class_id: UUID | None = Query(None, description="Filter by class"),
    is_active: bool | None = Query(None, description="Filter by active status"),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    """List fee structures for the current tenant."""
    from sqlalchemy import select
    from app.models.fee_structure import FeeStructure

    stmt = select(FeeStructure).where(FeeStructure.tenant_id == tenant.id)

    if academic_year_id:
        stmt = stmt.where(FeeStructure.academic_year_id == academic_year_id)
    if term_id:
        stmt = stmt.where(FeeStructure.term_id == term_id)
    if class_id:
        stmt = stmt.where(FeeStructure.class_id == class_id)
    if is_active is not None:
        stmt = stmt.where(FeeStructure.is_active == is_active)

    stmt = stmt.order_by(FeeStructure.created_at.desc()).limit(limit).offset(offset)
    result = await db.execute(stmt)
    fee_structures = result.scalars().all()
    return fee_structures


@router.get(
    "/{fee_structure_id}",
    response_model=FeeStructureResponse,
    summary="Get a fee structure by ID",
)
async def get_fee_structure(
    fee_structure_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    tenant: Tenant = Depends(get_current_tenant),
):
    """Get a fee structure by ID."""
    fee_structure = await fee_structure_service.get_by_id(db, tenant.id, fee_structure_id)
    if not fee_structure:
        raise HTTPException(status_code=404, detail="Fee structure not found")
    return fee_structure


@router.patch(
    "/{fee_structure_id}",
    response_model=FeeStructureResponse,
    summary="Update a fee structure",
)
async def update_fee_structure(
    fee_structure_id: UUID,
    data: FeeStructureUpdate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_bursar_or_above),
    tenant: Tenant = Depends(get_current_tenant),
):
    """Update a fee structure. Requires bursar role or above."""
    fee_structure = await fee_structure_service.get_by_id(db, tenant.id, fee_structure_id)
    if not fee_structure:
        raise HTTPException(status_code=404, detail="Fee structure not found")

    # Validate references if provided
    if data.academic_year_id or data.term_id or data.class_id:
        academic_year_id = data.academic_year_id or fee_structure.academic_year_id
        term_id = data.term_id if data.term_id is not None else fee_structure.term_id
        class_id = data.class_id if data.class_id is not None else fee_structure.class_id

        is_valid, error = await fee_structure_service.validate_references(
            db=db,
            tenant_id=tenant.id,
            academic_year_id=academic_year_id,
            term_id=term_id,
            class_id=class_id,
        )
        if not is_valid:
            raise HTTPException(status_code=400, detail=error)

    ip_address = request.client.host if request.client else None
    update_data = data.model_dump(exclude_unset=True)
    fee_structure = await fee_structure_service.update(
        db=db,
        tenant_id=tenant.id,
        actor_id=current_user.id,
        obj=fee_structure,
        data=update_data,
        ip_address=ip_address,
    )
    await db.commit()
    return fee_structure


@router.delete(
    "/{fee_structure_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a fee structure",
)
async def delete_fee_structure(
    fee_structure_id: UUID,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_bursar_or_above),
    tenant: Tenant = Depends(get_current_tenant),
):
    """Delete a fee structure. Requires bursar role or above."""
    fee_structure = await fee_structure_service.get_by_id(db, tenant.id, fee_structure_id)
    if not fee_structure:
        raise HTTPException(status_code=404, detail="Fee structure not found")

    ip_address = request.client.host if request.client else None
    await fee_structure_service.delete(
        db=db,
        tenant_id=tenant.id,
        actor_id=current_user.id,
        obj=fee_structure,
        ip_address=ip_address,
    )
    await db.commit()