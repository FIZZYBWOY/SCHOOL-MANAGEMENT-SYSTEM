from datetime import date, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.invoice import Invoice, InvoiceStatus
from app.models.student import Student
from app.models.fee_structure import FeeStructure
from app.models.ledger_entry import LedgerEntry, LedgerEntryType, LedgerEntrySource
from app.services.audit import log_audit
from app.services.base import TenantScopedService


class InvoiceService(TenantScopedService[Invoice]):
    def __init__(self):
        super().__init__(Invoice)

    def _serialize_for_audit(self, data: dict[str, Any]) -> dict[str, Any]:
        """Convert data to JSON-serializable format for audit logs."""
        from decimal import Decimal
        from uuid import UUID
        result = {}
        for key, value in data.items():
            if isinstance(value, (date, datetime)):
                result[key] = value.isoformat()
            elif isinstance(value, UUID):
                result[key] = str(value)
            elif isinstance(value, Decimal):
                result[key] = str(value)
            elif hasattr(value, 'value'):  # Enum
                result[key] = value.value
            else:
                result[key] = value
        return result

    async def create(
        self,
        db: AsyncSession,
        tenant_id: UUID,
        actor_id: UUID | None,
        data: dict[str, Any],
        ip_address: str | None = None,
    ) -> Invoice:
        """Create an invoice with audit logging and initial debit ledger entry."""
        resource_type = self.model.__tablename__

        # Generate invoice number if not provided
        if "invoice_number" not in data or not data["invoice_number"]:
            data["invoice_number"] = await self._generate_invoice_number(db, tenant_id)

        obj = self.model(**data, tenant_id=tenant_id)
        db.add(obj)
        await db.flush()

        # Create initial debit ledger entry for the invoice
        ledger_entry = LedgerEntry(
            tenant_id=tenant_id,
            student_id=obj.student_id,
            invoice_id=obj.id,
            entry_type=LedgerEntryType.DEBIT,
            amount=obj.total_amount,
            source=LedgerEntrySource.INVOICE,
            reference_id=f"INV-{obj.invoice_number}",
            description=f"Invoice {obj.invoice_number} created",
            created_by_user_id=actor_id,
        )
        db.add(ledger_entry)
        await db.flush()

        audit_data = self._serialize_for_audit(data)
        await log_audit(
            db=db,
            tenant_id=tenant_id,
            actor_id=actor_id,
            action="create",
            resource_type=resource_type,
            resource_id=obj.id,
            new_value=audit_data,
            ip_address=ip_address,
        )
        return obj

    async def update(
        self,
        db: AsyncSession,
        tenant_id: UUID,
        actor_id: UUID | None,
        obj: Invoice,
        data: dict[str, Any],
        ip_address: str | None = None,
    ) -> Invoice:
        """Update an invoice with audit logging."""
        resource_type = self.model.__tablename__
        old_data = self._serialize_for_audit({
            "student_id": obj.student_id,
            "fee_structure_id": obj.fee_structure_id,
            "invoice_number": obj.invoice_number,
            "total_amount": obj.total_amount,
            "status": obj.status,
            "due_date": obj.due_date,
        })

        old_total_amount = obj.total_amount
        old_status = obj.status

        for key, value in data.items():
            setattr(obj, key, value)

        await db.flush()

        # If total_amount changed, create adjustment ledger entry
        if "total_amount" in data and data["total_amount"] != old_total_amount:
            diff = data["total_amount"] - old_total_amount
            if diff != 0:
                adjustment = LedgerEntry(
                    tenant_id=tenant_id,
                    student_id=obj.student_id,
                    invoice_id=obj.id,
                    entry_type=LedgerEntryType.DEBIT if diff > 0 else LedgerEntryType.CREDIT,
                    amount=abs(diff),
                    source=LedgerEntrySource.ADJUSTMENT,
                    reference_id=f"ADJ-{obj.invoice_number}-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}",
                    description=f"Invoice amount adjusted from {old_total_amount} to {data['total_amount']}",
                    created_by_user_id=actor_id,
                )
                db.add(adjustment)
                await db.flush()

        new_data = self._serialize_for_audit(data)
        await log_audit(
            db=db,
            tenant_id=tenant_id,
            actor_id=actor_id,
            action="update",
            resource_type=resource_type,
            resource_id=obj.id,
            old_value=old_data,
            new_value=new_data,
            ip_address=ip_address,
        )
        return obj

    async def void_invoice(
        self,
        db: AsyncSession,
        tenant_id: UUID,
        actor_id: UUID | None,
        invoice_id: UUID,
        reason: str,
        ip_address: str | None = None,
    ) -> Invoice:
        """Void an invoice by creating a reversal ledger entry."""
        obj = await self.get_by_id(db, tenant_id, invoice_id)
        if not obj:
            raise ValueError("Invoice not found")

        if obj.status == InvoiceStatus.VOID:
            raise ValueError("Invoice already voided")

        # Create reversal ledger entry to cancel the original debit
        reversal = LedgerEntry(
            tenant_id=tenant_id,
            student_id=obj.student_id,
            invoice_id=obj.id,
            entry_type=LedgerEntryType.CREDIT,
            amount=obj.total_amount,
            source=LedgerEntrySource.REVERSAL,
            reference_id=f"REV-{obj.invoice_number}-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}",
            description=f"Invoice voided: {reason}",
            created_by_user_id=actor_id,
        )
        db.add(reversal)

        old_status = obj.status
        obj.status = InvoiceStatus.VOID
        await db.flush()

        await log_audit(
            db=db,
            tenant_id=tenant_id,
            actor_id=actor_id,
            action="void",
            resource_type=self.model.__tablename__,
            resource_id=obj.id,
            old_value={"status": old_status.value},
            new_value={"status": InvoiceStatus.VOID.value, "reason": reason},
            ip_address=ip_address,
        )
        return obj

    async def _generate_invoice_number(self, db: AsyncSession, tenant_id: UUID) -> str:
        """Generate unique invoice number."""
        # Get the latest invoice number for this tenant
        stmt = select(func.max(Invoice.invoice_number)).where(Invoice.tenant_id == tenant_id)
        result = await db.execute(stmt)
        max_number = result.scalar_one_or_none()

        if max_number:
            try:
                num = int(max_number.split('-')[-1]) + 1
            except (ValueError, IndexError):
                num = 1
        else:
            num = 1

        return f"INV-{num:06d}"

    async def get_student_invoices(
        self,
        db: AsyncSession,
        tenant_id: UUID,
        student_id: UUID,
    ) -> list[Invoice]:
        """Get all invoices for a student."""
        stmt = select(Invoice).where(
            Invoice.tenant_id == tenant_id,
            Invoice.student_id == student_id,
        ).order_by(Invoice.created_at.desc())
        result = await db.execute(stmt)
        return list(result.scalars().all())

    async def get_invoice_with_balance(
        self,
        db: AsyncSession,
        tenant_id: UUID,
        invoice_id: UUID,
    ) -> dict[str, Any] | None:
        """Get invoice with computed paid amount and balance."""
        invoice = await self.get_by_id(db, tenant_id, invoice_id)
        if not invoice:
            return None

        # Calculate paid amount from ledger entries
        stmt = select(
            func.sum(LedgerEntry.amount).label("paid")
        ).where(
            LedgerEntry.tenant_id == tenant_id,
            LedgerEntry.invoice_id == invoice_id,
            LedgerEntry.entry_type == LedgerEntryType.CREDIT,
            LedgerEntry.source.in_([
                LedgerEntrySource.PAYMENT,
                LedgerEntrySource.BURSARY,
            ]),
        )
        result = await db.execute(stmt)
        paid_amount = result.scalar_one_or_none() or 0

        balance = float(invoice.total_amount) - float(paid_amount)

        return {
            "invoice": invoice,
            "paid_amount": paid_amount,
            "balance": max(0, balance),
            "status": InvoiceStatus.PAID if balance <= 0 else (
                InvoiceStatus.PARTIALLY_PAID if paid_amount > 0 else InvoiceStatus.UNPAID
            ),
        }