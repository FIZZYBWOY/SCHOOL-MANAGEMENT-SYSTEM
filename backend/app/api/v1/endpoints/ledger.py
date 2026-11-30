from typing import List
from uuid import UUID
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.rbac import require_bursar_or_above
from app.core.security import get_current_user, get_current_tenant
from app.models.user import User
from app.schemas.ledger_entry import (
    LedgerEntryCreate,
    LedgerEntryResponse,
    StudentBalanceResponse,
)
from app.services.ledger import LedgerService

router = APIRouter(prefix="/ledger", tags=["ledger"])

ledger_service = LedgerService()


@router.post(
    "/payment",
    response_model=LedgerEntryResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Record a manual payment",
)
async def record_payment(
    data: LedgerEntryCreate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_bursar_or_above),
    tenant_id: UUID = Depends(get_current_tenant),
):
    """Record a manual payment (credit) for a student. Requires bursar role or above."""
    if data.entry_type.value != "credit":
        raise HTTPException(status_code=400, detail="Payment must be a credit entry")
    if data.source.value != "payment":
        raise HTTPException(status_code=400, detail="Payment source must be 'payment'")

    ip_address = request.client.host if request.client else None
    try:
        entry = await ledger_service.record_payment(
            db=db,
            tenant_id=tenant_id,
            actor_id=current_user.id,
            student_id=data.student_id,
            amount=data.amount,
            reference_id=data.reference_id,
            description=data.description,
            invoice_id=data.invoice_id,
            ip_address=ip_address,
        )
        await db.commit()
        return entry
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post(
    "/bursary",
    response_model=LedgerEntryResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Record a bursary/discount",
)
async def record_bursary(
    data: LedgerEntryCreate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_bursar_or_above),
    tenant_id: UUID = Depends(get_current_tenant),
):
    """Record a bursary/discount (credit) for a student. Requires bursar role or above."""
    if data.entry_type.value != "credit":
        raise HTTPException(status_code=400, detail="Bursary must be a credit entry")
    if data.source.value != "bursary":
        raise HTTPException(status_code=400, detail="Bursary source must be 'bursary'")

    ip_address = request.client.host if request.client else None
    try:
        entry = await ledger_service.record_bursary(
            db=db,
            tenant_id=tenant_id,
            actor_id=current_user.id,
            student_id=data.student_id,
            amount=data.amount,
            reference_id=data.reference_id,
            description=data.description,
            invoice_id=data.invoice_id,
            ip_address=ip_address,
        )
        await db.commit()
        return entry
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post(
    "/adjustment",
    response_model=LedgerEntryResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Record a manual adjustment",
)
async def record_adjustment(
    data: LedgerEntryCreate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_bursar_or_above),
    tenant_id: UUID = Depends(get_current_tenant),
):
    """Record a manual adjustment (debit or credit) for a student. Requires bursar role or above."""
    if data.source.value != "adjustment":
        raise HTTPException(status_code=400, detail="Adjustment source must be 'adjustment'")

    ip_address = request.client.host if request.client else None
    try:
        entry = await ledger_service.record_adjustment(
            db=db,
            tenant_id=tenant_id,
            actor_id=current_user.id,
            student_id=data.student_id,
            amount=data.amount,
            entry_type=data.entry_type,
            reference_id=data.reference_id,
            description=data.description,
            invoice_id=data.invoice_id,
            ip_address=ip_address,
        )
        await db.commit()
        return entry
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post(
    "/reversal",
    response_model=LedgerEntryResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Record a reversal",
)
async def record_reversal(
    data: LedgerEntryCreate,
    original_entry_id: UUID = Query(..., description="ID of the original ledger entry to reverse"),
    request: Request = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_bursar_or_above),
    tenant_id: UUID = Depends(get_current_tenant),
):
    """Record a reversal for a previous ledger entry. Requires bursar role or above."""
    if data.source.value != "reversal":
        raise HTTPException(status_code=400, detail="Reversal source must be 'reversal'")

    ip_address = request.client.host if request.client else None
    try:
        entry = await ledger_service.record_reversal(
            db=db,
            tenant_id=tenant_id,
            actor_id=current_user.id,
            student_id=data.student_id,
            amount=data.amount,
            reference_id=data.reference_id,
            description=data.description,
            invoice_id=data.invoice_id,
            original_entry_id=original_entry_id,
            ip_address=ip_address,
        )
        await db.commit()
        return entry
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get(
    "/student/{student_id}/balance",
    response_model=StudentBalanceResponse,
    summary="Get student fee balance",
)
async def get_student_balance(
    student_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    tenant_id: UUID = Depends(get_current_tenant),
):
    """Get computed fee balance for a student (debits - credits)."""
    try:
        balance = await ledger_service.get_student_balance(db, tenant_id, student_id)
        return balance
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get(
    "/student/{student_id}",
    response_model=List[LedgerEntryResponse],
    summary="Get student ledger entries",
)
async def get_student_ledger(
    student_id: UUID,
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    tenant_id: UUID = Depends(get_current_tenant),
):
    """Get ledger entries for a student."""
    from app.models.student import Student
    from sqlalchemy import select

    # Verify student exists in tenant
    student_result = await db.execute(
        select(Student).where(
            Student.id == student_id,
            Student.tenant_id == tenant_id,
        )
    )
    if not student_result.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Student not found in this tenant")

    entries = await ledger_service.get_student_ledger(db, tenant_id, student_id, limit, offset)
    return entries


@router.get(
    "/invoice/{invoice_id}",
    response_model=List[LedgerEntryResponse],
    summary="Get invoice ledger entries",
)
async def get_invoice_ledger(
    invoice_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    tenant_id: UUID = Depends(get_current_tenant),
):
    """Get ledger entries for an invoice."""
    entries = await ledger_service.get_invoice_ledger(db, tenant_id, invoice_id)
    return entries