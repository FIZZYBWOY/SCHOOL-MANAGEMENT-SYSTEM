import logging
from datetime import datetime, timezone
from typing import Any
from uuid import UUID
from decimal import Decimal

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.ledger_entry import LedgerEntry, LedgerEntryType, LedgerEntrySource
from app.models.invoice import Invoice, InvoiceStatus
from app.models.student import Student
from app.models.tenant import Tenant
from app.models.user import User
from app.services.audit import log_audit
from app.services.base import TenantScopedService
from app.schemas.ledger_entry import StudentBalanceResponse

logger = logging.getLogger(__name__)


class LedgerService(TenantScopedService[LedgerEntry]):
    def __init__(self):
        super().__init__(LedgerEntry)

    def _serialize_for_audit(self, data: dict[str, Any]) -> dict[str, Any]:
        """Convert data to JSON-serializable format for audit logs."""
        from decimal import Decimal
        from uuid import UUID
        result = {}
        for key, value in data.items():
            if isinstance(value, datetime):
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

    async def create_manual_entry(
        self,
        db: AsyncSession,
        tenant_id: UUID,
        actor_id: UUID | None,
        student_id: UUID,
        entry_type: LedgerEntryType,
        amount: Decimal,
        source: LedgerEntrySource,
        reference_id: str,
        description: str | None = None,
        invoice_id: UUID | None = None,
        ip_address: str | None = None,
    ) -> LedgerEntry:
        """Create a manual ledger entry (payment, bursary, adjustment) with audit logging."""
        # Verify student exists in tenant
        student_result = await db.execute(
            select(Student).where(
                Student.id == student_id,
                Student.tenant_id == tenant_id,
            )
        )
        student = student_result.scalar_one_or_none()
        if not student:
            raise ValueError("Student not found in this tenant")

        # Verify invoice if provided
        if invoice_id:
            invoice_result = await db.execute(
                select(Invoice).where(
                    Invoice.id == invoice_id,
                    Invoice.tenant_id == tenant_id,
                    Invoice.student_id == student_id,
                )
            )
            if not invoice_result.scalar_one_or_none():
                raise ValueError("Invoice not found for this student")

        # Check for duplicate reference_id (idempotency)
        existing = await db.execute(
            select(LedgerEntry).where(
                LedgerEntry.tenant_id == tenant_id,
                LedgerEntry.reference_id == reference_id,
            )
        )
        if existing.scalar_one_or_none():
            raise ValueError(f"Ledger entry with reference_id {reference_id} already exists")

        obj = LedgerEntry(
            tenant_id=tenant_id,
            student_id=student_id,
            invoice_id=invoice_id,
            entry_type=entry_type,
            amount=amount,
            source=source,
            reference_id=reference_id,
            description=description,
            created_by_user_id=actor_id,
        )
        db.add(obj)
        await db.flush()

        await log_audit(
            db=db,
            tenant_id=tenant_id,
            actor_id=actor_id,
            action="create",
            resource_type=self.model.__tablename__,
            resource_id=obj.id,
            new_value=self._serialize_for_audit({
                "student_id": student_id,
                "invoice_id": invoice_id,
                "entry_type": entry_type.value,
                "amount": amount,
                "source": source.value,
                "reference_id": reference_id,
                "description": description,
            }),
            ip_address=ip_address,
        )

        # Update invoice status if linked
        if invoice_id:
            await self._update_invoice_status(db, tenant_id, invoice_id, actor_id)

        return obj

    async def record_payment(
        self,
        db: AsyncSession,
        tenant_id: UUID,
        actor_id: UUID | None,
        student_id: UUID,
        amount: Decimal,
        reference_id: str,
        description: str | None = None,
        invoice_id: UUID | None = None,
        ip_address: str | None = None,
    ) -> LedgerEntry:
        """Record a payment (credit) for a student and trigger receipt notification."""
        entry = await self.create_manual_entry(
            db=db,
            tenant_id=tenant_id,
            actor_id=actor_id,
            student_id=student_id,
            entry_type=LedgerEntryType.CREDIT,
            amount=amount,
            source=LedgerEntrySource.PAYMENT,
            reference_id=reference_id,
            description=description or "Payment received",
            invoice_id=invoice_id,
            ip_address=ip_address,
        )
        try:
            from app.services.notification import NotificationService

            balance_resp = await self.get_student_balance(db, tenant_id, student_id)
            async with db.begin_nested():
                await NotificationService().notify_payment_received(
                    db=db,
                    tenant_id=tenant_id,
                    student_id=student_id,
                    amount=amount,
                    reference_id=reference_id,
                    balance=balance_resp.balance,
                    actor_id=actor_id,
                    ip_address=ip_address,
                )
        except Exception as exc:
            logger.warning("Non-blocking payment notification failed: %s", exc)
        return entry

    async def record_bursary(
        self,
        db: AsyncSession,
        tenant_id: UUID,
        actor_id: UUID | None,
        student_id: UUID,
        amount: Decimal,
        reference_id: str,
        description: str | None = None,
        invoice_id: UUID | None = None,
        ip_address: str | None = None,
    ) -> LedgerEntry:
        """Record a bursary/discount (credit) for a student."""
        return await self.create_manual_entry(
            db=db,
            tenant_id=tenant_id,
            actor_id=actor_id,
            student_id=student_id,
            entry_type=LedgerEntryType.CREDIT,
            amount=amount,
            source=LedgerEntrySource.BURSARY,
            reference_id=reference_id,
            description=description or "Bursary applied",
            invoice_id=invoice_id,
            ip_address=ip_address,
        )

    async def record_adjustment(
        self,
        db: AsyncSession,
        tenant_id: UUID,
        actor_id: UUID | None,
        student_id: UUID,
        amount: Decimal,
        entry_type: LedgerEntryType,
        reference_id: str,
        description: str | None = None,
        invoice_id: UUID | None = None,
        ip_address: str | None = None,
    ) -> LedgerEntry:
        """Record an adjustment (debit or credit) for a student."""
        return await self.create_manual_entry(
            db=db,
            tenant_id=tenant_id,
            actor_id=actor_id,
            student_id=student_id,
            entry_type=entry_type,
            amount=amount,
            source=LedgerEntrySource.ADJUSTMENT,
            reference_id=reference_id,
            description=description or "Manual adjustment",
            invoice_id=invoice_id,
            ip_address=ip_address,
        )

    async def record_reversal(
        self,
        db: AsyncSession,
        tenant_id: UUID,
        actor_id: UUID | None,
        student_id: UUID,
        amount: Decimal,
        reference_id: str,
        description: str | None = None,
        invoice_id: UUID | None = None,
        original_entry_id: UUID | None = None,
        ip_address: str | None = None,
    ) -> LedgerEntry:
        """Record a reversal (opposite entry) for a previous ledger entry."""
        # Verify original entry exists
        if original_entry_id:
            original = await self.get_by_id(db, tenant_id, original_entry_id)
            if not original:
                raise ValueError("Original ledger entry not found")
            if original.student_id != student_id:
                raise ValueError("Original entry does not belong to this student")

        return await self.create_manual_entry(
            db=db,
            tenant_id=tenant_id,
            actor_id=actor_id,
            student_id=student_id,
            entry_type=LedgerEntryType.DEBIT if amount > 0 else LedgerEntryType.CREDIT,
            amount=abs(amount),
            source=LedgerEntrySource.REVERSAL,
            reference_id=reference_id,
            description=description or f"Reversal of entry {original_entry_id}",
            invoice_id=invoice_id,
            ip_address=ip_address,
        )

    async def get_student_balance(
        self,
        db: AsyncSession,
        tenant_id: UUID,
        student_id: UUID,
    ) -> StudentBalanceResponse:
        """Compute student balance from ledger entries (debits - credits)."""
        # Verify student exists
        student_result = await db.execute(
            select(Student).where(
                Student.id == student_id,
                Student.tenant_id == tenant_id,
            )
        )
        student = student_result.scalar_one_or_none()
        if not student:
            raise ValueError("Student not found in this tenant")

        # Sum debits
        debit_stmt = select(func.sum(LedgerEntry.amount)).where(
            LedgerEntry.tenant_id == tenant_id,
            LedgerEntry.student_id == student_id,
            LedgerEntry.entry_type == LedgerEntryType.DEBIT,
        )
        debit_result = await db.execute(debit_stmt)
        total_debits = Decimal(str(debit_result.scalar_one_or_none() or 0))

        # Sum credits
        credit_stmt = select(func.sum(LedgerEntry.amount)).where(
            LedgerEntry.tenant_id == tenant_id,
            LedgerEntry.student_id == student_id,
            LedgerEntry.entry_type == LedgerEntryType.CREDIT,
        )
        credit_result = await db.execute(credit_stmt)
        total_credits = Decimal(str(credit_result.scalar_one_or_none() or 0))

        balance = total_debits - total_credits

        return StudentBalanceResponse(
            student_id=str(student_id),
            tenant_id=str(tenant_id),
            total_debits=total_debits,
            total_credits=total_credits,
            balance=balance,
        )

    async def get_student_ledger(
        self,
        db: AsyncSession,
        tenant_id: UUID,
        student_id: UUID,
        limit: int = 100,
        offset: int = 0,
    ) -> list[LedgerEntry]:
        """Get ledger entries for a student."""
        stmt = select(LedgerEntry).where(
            LedgerEntry.tenant_id == tenant_id,
            LedgerEntry.student_id == student_id,
        ).order_by(LedgerEntry.created_at.desc()).limit(limit).offset(offset)
        result = await db.execute(stmt)
        return list(result.scalars().all())

    async def get_invoice_ledger(
        self,
        db: AsyncSession,
        tenant_id: UUID,
        invoice_id: UUID,
    ) -> list[LedgerEntry]:
        """Get ledger entries for an invoice."""
        stmt = select(LedgerEntry).where(
            LedgerEntry.tenant_id == tenant_id,
            LedgerEntry.invoice_id == invoice_id,
        ).order_by(LedgerEntry.created_at.asc())
        result = await db.execute(stmt)
        return list(result.scalars().all())

    async def get_entry_with_details(
        self,
        db: AsyncSession,
        tenant_id: UUID,
        entry_id: UUID,
    ) -> LedgerEntry | None:
        """Get a single ledger entry with student, invoice, and tenant details."""
        from sqlalchemy.orm import selectinload

        stmt = (
            select(LedgerEntry)
            .options(
                selectinload(LedgerEntry.student).selectinload(Student.class_),
                selectinload(LedgerEntry.invoice),
                selectinload(LedgerEntry.tenant),
                selectinload(LedgerEntry.created_by_user),
            )
            .where(LedgerEntry.tenant_id == tenant_id, LedgerEntry.id == entry_id)
        )
        result = await db.execute(stmt)
        return result.scalar_one_or_none()

    async def _update_invoice_status(
        self,
        db: AsyncSession,
        tenant_id: UUID,
        invoice_id: UUID,
        actor_id: UUID | None,
    ) -> None:
        """Update invoice status based on ledger entries."""
        invoice_result = await db.execute(
            select(Invoice).where(
                Invoice.id == invoice_id,
                Invoice.tenant_id == tenant_id,
            )
        )
        invoice = invoice_result.scalar_one_or_none()
        if not invoice:
            return

        # Calculate paid amount from credits (payments + bursaries)
        stmt = select(func.sum(LedgerEntry.amount)).where(
            LedgerEntry.tenant_id == tenant_id,
            LedgerEntry.invoice_id == invoice_id,
            LedgerEntry.entry_type == LedgerEntryType.CREDIT,
            LedgerEntry.source.in_([
                LedgerEntrySource.PAYMENT,
                LedgerEntrySource.BURSARY,
            ]),
        )
        result = await db.execute(stmt)
        paid_amount = Decimal(str(result.scalar_one_or_none() or 0))

        total_amount = Decimal(str(invoice.total_amount))
        old_status = invoice.status

        if paid_amount >= total_amount:
            new_status = InvoiceStatus.PAID
        elif paid_amount > 0:
            new_status = InvoiceStatus.PARTIALLY_PAID
        else:
            new_status = InvoiceStatus.UNPAID

        if new_status != old_status:
            invoice.status = new_status
            await db.flush()

            await log_audit(
                db=db,
                tenant_id=tenant_id,
                actor_id=actor_id,
                action="status_update",
                resource_type="invoices",
                resource_id=invoice.id,
                old_value={"status": old_status.value},
                new_value={"status": new_status.value},
            )