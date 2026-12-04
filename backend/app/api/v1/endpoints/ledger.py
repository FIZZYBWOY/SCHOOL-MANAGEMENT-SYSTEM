from typing import List
from uuid import UUID
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.rbac import require_bursar_or_above, require_parent_or_above
from app.core.security import get_current_user, get_current_tenant
from app.models.tenant import Tenant
from app.models.user import User
from app.models.ledger_entry import LedgerEntrySource
from app.schemas.ledger_entry import (
    LedgerEntryCreate,
    LedgerEntryResponse,
    StudentBalanceResponse,
)
from app.services.ledger import LedgerService
from app.services.pdf_export import build_payment_receipt_pdf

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
    tenant: Tenant = Depends(get_current_tenant),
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
            tenant_id=tenant.id,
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
    tenant: Tenant = Depends(get_current_tenant),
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
            tenant_id=tenant.id,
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
    tenant: Tenant = Depends(get_current_tenant),
):
    """Record a manual adjustment (debit or credit) for a student. Requires bursar role or above."""
    if data.source.value != "adjustment":
        raise HTTPException(status_code=400, detail="Adjustment source must be 'adjustment'")

    ip_address = request.client.host if request.client else None
    try:
        entry = await ledger_service.record_adjustment(
            db=db,
            tenant_id=tenant.id,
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
    tenant: Tenant = Depends(get_current_tenant),
):
    """Record a reversal for a previous ledger entry. Requires bursar role or above."""
    if data.source.value != "reversal":
        raise HTTPException(status_code=400, detail="Reversal source must be 'reversal'")

    ip_address = request.client.host if request.client else None
    try:
        entry = await ledger_service.record_reversal(
            db=db,
            tenant_id=tenant.id,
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
    tenant: Tenant = Depends(get_current_tenant),
):
    """Get computed fee balance for a student (debits - credits)."""
    if current_user.role and current_user.role.name == "parent":
        from app.api.v1.endpoints.parent import ensure_parent_student_access

        await ensure_parent_student_access(db, tenant, current_user, student_id)
    try:
        balance = await ledger_service.get_student_balance(db, tenant.id, student_id)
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
    tenant: Tenant = Depends(get_current_tenant),
):
    """Get ledger entries for a student."""
    from app.models.student import Student
    from sqlalchemy import select

    if current_user.role and current_user.role.name == "parent":
        from app.api.v1.endpoints.parent import ensure_parent_student_access

        await ensure_parent_student_access(db, tenant, current_user, student_id)

    # Verify student exists in tenant
    student_result = await db.execute(
        select(Student).where(
            Student.id == student_id,
            Student.tenant_id == tenant.id,
        )
    )
    if not student_result.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Student not found in this tenant")

    entries = await ledger_service.get_student_ledger(db, tenant.id, student_id, limit, offset)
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
    tenant: Tenant = Depends(get_current_tenant),
):
    """Get ledger entries for an invoice."""
    if current_user.role and current_user.role.name == "parent":
        from sqlalchemy import select as _select
        from app.models.invoice import Invoice as _Invoice
        from app.api.v1.endpoints.parent import ensure_parent_student_access

        inv = (
            await db.execute(
                _select(_Invoice).where(
                    _Invoice.id == invoice_id,
                    _Invoice.tenant_id == tenant.id,
                )
            )
        ).scalar_one_or_none()
        if not inv:
            raise HTTPException(status_code=404, detail="Invoice not found")
        await ensure_parent_student_access(db, tenant, current_user, inv.student_id)

    entries = await ledger_service.get_invoice_ledger(db, tenant.id, invoice_id)
    return entries


@router.get(
    "/entries/{entry_id}/pdf",
    response_class=StreamingResponse,
    summary="Download payment receipt as PDF",
)
async def download_payment_receipt_pdf(
    entry_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_parent_or_above),
    tenant: Tenant = Depends(get_current_tenant),
):
    """
    Download a payment receipt as a PDF file.

    Requires parent role or above (bursar, headteacher, director, super_admin, parent, student).
    Returns the PDF inline for viewing in browser.
    """
    # Get ledger entry with details
    entry = await ledger_service.get_entry_with_details(db, tenant.id, entry_id)
    if not entry:
        raise HTTPException(status_code=404, detail="Ledger entry not found")

    # Verify this is a payment entry
    if entry.source != LedgerEntrySource.PAYMENT:
        raise HTTPException(status_code=400, detail="This endpoint is only for payment entries")

    student = entry.student
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")

    if current_user.role and current_user.role.name == "parent":
        from app.api.v1.endpoints.parent import ensure_parent_student_access

        await ensure_parent_student_access(db, tenant, current_user, student.id)

    # Get invoice if linked
    invoice = entry.invoice

    # Calculate balance before/after this payment
    # We need to compute balance before this specific payment
    balance_response = await ledger_service.get_student_balance(db, tenant.id, student.id)
    balance_after = balance_response.balance

    # Balance before = balance after + amount (since payment is a credit reducing the balance)
    balance_before = balance_after + Decimal(str(entry.amount))

    # Prepare filename
    safe_student_name = f"{student.first_name}_{student.last_name}".replace(" ", "_")
    filename = f"receipt_{safe_student_name}_{student.admission_number}_{entry_id}.pdf"

    # Generate PDF
    pdf_buffer = build_payment_receipt_pdf(
        school_name=tenant.name,
        receipt_number=f"RCT-{entry.reference_id}",
        receipt_date=entry.created_at,
        student_name=f"{student.first_name} {student.last_name}",
        admission_number=student.admission_number,
        class_name=student.class_.name if student.class_ else "N/A",
        stream=student.class_.stream if student.class_ else None,
        amount=Decimal(str(entry.amount)),
        currency="UGX",
        payment_source=entry.source.value.replace("_", " ").title(),
        payment_channel=entry.source.value.replace("_", " ").title(),
        transaction_reference=entry.reference_id,
        invoice_number=invoice.invoice_number if invoice else None,
        balance_before=balance_before,
        balance_after=balance_after,
        paid_by=entry.created_by_user.full_name if entry.created_by_user else None,
        phone_number=None,  # Not stored in ledger entry
        notes=entry.description,
    )

    # Return streaming response
    pdf_buffer.seek(0)
    return StreamingResponse(
        pdf_buffer,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{filename}"'},
    )