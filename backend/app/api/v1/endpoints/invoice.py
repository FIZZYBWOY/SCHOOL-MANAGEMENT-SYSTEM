from typing import List
from uuid import UUID
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.rbac import require_bursar_or_above
from app.core.security import get_current_user, get_current_tenant
from app.models.invoice import Invoice
from app.models.tenant import Tenant
from app.models.user import User
from app.schemas.invoice import (
    InvoiceCreate,
    InvoiceResponse,
    InvoiceUpdate,
    InvoiceWithBalance,
)
from app.services.invoice import InvoiceService

router = APIRouter(prefix="/invoices", tags=["invoices"])

invoice_service = InvoiceService()


@router.post(
    "",
    response_model=InvoiceResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new invoice",
)
async def create_invoice(
    data: InvoiceCreate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_bursar_or_above),
    tenant: Tenant = Depends(get_current_tenant),
):
    """Create a new invoice for a student. Requires bursar role or above."""
    from app.models.student import Student
    from app.models.fee_structure import FeeStructure
    from sqlalchemy import select

    # Verify student exists in tenant
    student_result = await db.execute(
        select(Student).where(
            Student.id == data.student_id,
            Student.tenant_id == tenant.id,
        )
    )
    student = student_result.scalar_one_or_none()
    if not student:
        raise HTTPException(status_code=404, detail="Student not found in this tenant")

    invoice_data = data.model_dump()

    # Verify fee structure if provided and derive total_amount if omitted
    if data.fee_structure_id:
        fs_result = await db.execute(
            select(FeeStructure).where(
                FeeStructure.id == data.fee_structure_id,
                FeeStructure.tenant_id == tenant.id,
                FeeStructure.is_active == True,
            )
        )
        fee_structure = fs_result.scalar_one_or_none()
        if not fee_structure:
            raise HTTPException(status_code=404, detail="Fee structure not found or inactive")
        if invoice_data.get("total_amount") is None:
            invoice_data["total_amount"] = fee_structure.amount
    elif invoice_data.get("total_amount") is None:
        raise HTTPException(
            status_code=400,
            detail="total_amount is required when fee_structure_id is not provided",
        )

    # Check for duplicate invoice number if provided
    if data.invoice_number:
        existing = await db.execute(
            select(Invoice).where(
                Invoice.tenant_id == tenant.id,
                Invoice.invoice_number == data.invoice_number,
            )
        )
        if existing.scalar_one_or_none():
            raise HTTPException(
                status_code=409,
                detail="Invoice number already exists in this tenant",
            )

    ip_address = request.client.host if request.client else None
    invoice = await invoice_service.create(
        db=db,
        tenant_id=tenant.id,
        actor_id=current_user.id,
        data=invoice_data,
        ip_address=ip_address,
    )
    await db.commit()
    return invoice


@router.get(
    "",
    response_model=List[InvoiceResponse],
    summary="List invoices",
)
async def list_invoices(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    tenant: Tenant = Depends(get_current_tenant),
    student_id: UUID | None = Query(None, description="Filter by student"),
    status: str | None = Query(None, description="Filter by status"),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    """List invoices for the current tenant.

    Parents may only list invoices for a student linked to their guardian.
    """
    from sqlalchemy import select
    from app.models.invoice import Invoice, InvoiceStatus

    if current_user.role and current_user.role.name == "parent":
        from app.api.v1.endpoints.parent import parent_linked_student_ids

        linked = await parent_linked_student_ids(db, tenant.id, current_user.id)
        if student_id is None or student_id not in linked:
            raise HTTPException(
                status_code=403,
                detail="You are not linked to this student.",
            )

    stmt = select(Invoice).where(Invoice.tenant_id == tenant.id)

    if student_id:
        stmt = stmt.where(Invoice.student_id == student_id)
    if status:
        try:
            status_enum = InvoiceStatus(status)
            stmt = stmt.where(Invoice.status == status_enum)
        except ValueError:
            raise HTTPException(status_code=400, detail=f"Invalid status: {status}")

    stmt = stmt.order_by(Invoice.created_at.desc()).limit(limit).offset(offset)
    result = await db.execute(stmt)
    invoices = result.scalars().all()
    return invoices


@router.get(
    "/{invoice_id}",
    response_model=InvoiceWithBalance,
    summary="Get an invoice by ID with balance",
)
async def get_invoice(
    invoice_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    tenant: Tenant = Depends(get_current_tenant),
):
    """Get an invoice by ID with computed balance."""
    invoice_data = await invoice_service.get_invoice_with_balance(db, tenant.id, invoice_id)
    if not invoice_data:
        raise HTTPException(status_code=404, detail="Invoice not found")

    if current_user.role and current_user.role.name == "parent":
        from app.api.v1.endpoints.parent import ensure_parent_student_access

        await ensure_parent_student_access(
            db, tenant, current_user, invoice_data["invoice"].student_id
        )

    invoice = invoice_data["invoice"]
    return InvoiceWithBalance(
        id=str(invoice.id),
        tenant_id=str(invoice.tenant_id),
        student_id=str(invoice.student_id),
        fee_structure_id=str(invoice.fee_structure_id) if invoice.fee_structure_id else None,
        invoice_number=invoice.invoice_number,
        total_amount=invoice.total_amount,
        status=invoice_data["status"],
        due_date=invoice.due_date,
        created_at=invoice.created_at,
        paid_amount=invoice_data["paid_amount"],
        balance=invoice_data["balance"],
    )


@router.patch(
    "/{invoice_id}",
    response_model=InvoiceResponse,
    summary="Update an invoice",
)
async def update_invoice(
    invoice_id: UUID,
    data: InvoiceUpdate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_bursar_or_above),
    tenant: Tenant = Depends(get_current_tenant),
):
    """Update an invoice. Requires bursar role or above."""
    invoice = await invoice_service.get_by_id(db, tenant.id, invoice_id)
    if not invoice:
        raise HTTPException(status_code=404, detail="Invoice not found")

    ip_address = request.client.host if request.client else None
    update_data = data.model_dump(exclude_unset=True)
    invoice = await invoice_service.update(
        db=db,
        tenant_id=tenant.id,
        actor_id=current_user.id,
        obj=invoice,
        data=update_data,
        ip_address=ip_address,
    )
    await db.commit()
    return invoice


@router.post(
    "/{invoice_id}/void",
    response_model=InvoiceResponse,
    summary="Void an invoice",
)
async def void_invoice(
    invoice_id: UUID,
    reason: str = Query(..., min_length=1, max_length=500, description="Reason for voiding"),
    request: Request = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_bursar_or_above),
    tenant: Tenant = Depends(get_current_tenant),
):
    """Void an invoice by creating a reversal ledger entry. Requires bursar role or above."""
    ip_address = request.client.host if request.client else None
    try:
        invoice = await invoice_service.void_invoice(
            db=db,
            tenant_id=tenant.id,
            actor_id=current_user.id,
            invoice_id=invoice_id,
            reason=reason,
            ip_address=ip_address,
        )
        await db.commit()
        return invoice
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get(
    "/student/{student_id}",
    response_model=List[InvoiceWithBalance],
    summary="Get all invoices for a student with balances",
)
async def get_student_invoices(
    student_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    tenant: Tenant = Depends(get_current_tenant),
):
    """Get all invoices for a student with computed balances."""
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

    invoices = await invoice_service.get_student_invoices(db, tenant.id, student_id)

    result = []
    for invoice in invoices:
        invoice_data = await invoice_service.get_invoice_with_balance(db, tenant.id, invoice.id)
        if invoice_data:
            inv = invoice_data["invoice"]
            result.append(InvoiceWithBalance(
                id=str(inv.id),
                tenant_id=str(inv.tenant_id),
                student_id=str(inv.student_id),
                fee_structure_id=str(inv.fee_structure_id) if inv.fee_structure_id else None,
                invoice_number=inv.invoice_number,
                total_amount=inv.total_amount,
                status=invoice_data["status"],
                due_date=inv.due_date,
                created_at=inv.created_at,
                paid_amount=invoice_data["paid_amount"],
                balance=invoice_data["balance"],
            ))

    return result