import hashlib
import hmac
import json
from datetime import datetime, timezone
from typing import Any
from uuid import UUID
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.payment_webhook import PaymentWebhook, PaymentProvider, WebhookStatus
from app.models.student import Student
from app.models.invoice import Invoice
from app.services.ledger import LedgerService
from app.services.audit import log_audit
from app.services.base import TenantScopedService


class PaymentWebhookService(TenantScopedService[PaymentWebhook]):
    def __init__(self):
        super().__init__(PaymentWebhook)
        self.ledger_service = LedgerService()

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

    def _verify_signature(
        self,
        provider: PaymentProvider,
        payload: dict[str, Any],
        signature: str,
        secret: str | None,
    ) -> bool:
        """Verify webhook signature based on provider."""
        if not secret:
            # If no secret configured, skip verification (for testing)
            return True

        if provider == PaymentProvider.MTN_MOMO:
            # MTN MoMo uses HMAC-SHA256 with the secret
            expected = hmac.new(
                secret.encode(),
                json.dumps(payload, separators=(',', ':')).encode(),
                hashlib.sha256
            ).hexdigest()
            return hmac.compare_digest(expected, signature)

        elif provider == PaymentProvider.AIRTEL_MONEY:
            # Airtel Money uses HMAC-SHA256
            expected = hmac.new(
                secret.encode(),
                json.dumps(payload, separators=(',', ':')).encode(),
                hashlib.sha256
            ).hexdigest()
            return hmac.compare_digest(expected, signature)

        elif provider == PaymentProvider.SCHOOLPAY:
            # SchoolPay uses HMAC-SHA256
            expected = hmac.new(
                secret.encode(),
                json.dumps(payload, separators=(',', ':')).encode(),
                hashlib.sha256
            ).hexdigest()
            return hmac.compare_digest(expected, signature)

        elif provider == PaymentProvider.BANK:
            # Bank webhooks - implement based on specific bank API
            return True  # Placeholder

        return True  # Manual or unknown - skip

    def _get_provider_secret(self, provider: PaymentProvider) -> str | None:
        """Get provider secret from settings."""
        secrets = {
            PaymentProvider.MTN_MOMO: getattr(settings, 'MTN_MOMO_WEBHOOK_SECRET', None),
            PaymentProvider.AIRTEL_MONEY: getattr(settings, 'AIRTEL_MONEY_WEBHOOK_SECRET', None),
            PaymentProvider.SCHOOLPAY: getattr(settings, 'SCHOOLPAY_WEBHOOK_SECRET', None),
            PaymentProvider.BANK: getattr(settings, 'BANK_WEBHOOK_SECRET', None),
        }
        return secrets.get(provider)

    async def process_webhook(
        self,
        db: AsyncSession,
        tenant_id: UUID,
        provider: PaymentProvider,
        external_tx_id: str,
        student_admission_number: str,
        amount: Decimal,
        payload: dict[str, Any] | None = None,
        signature: str | None = None,
        ip_address: str | None = None,
        actor_id: UUID | None = None,
    ) -> dict[str, Any]:
        """Process a payment webhook with idempotency and signature verification."""
        # 1. Check for duplicate (idempotency)
        existing = await db.execute(
            select(PaymentWebhook).where(
                PaymentWebhook.tenant_id == tenant_id,
                PaymentWebhook.provider == provider,
                PaymentWebhook.external_tx_id == external_tx_id,
            )
        )
        existing_webhook = existing.scalar_one_or_none()

        if existing_webhook:
            # Return existing result without double-processing
            return {
                "webhook_id": str(existing_webhook.id),
                "status": existing_webhook.status.value,
                "message": "Duplicate webhook - already processed",
                "invoice_updated": False,
                "ledger_entry_id": None,
            }

        # 2. Verify signature
        secret = self._get_provider_secret(provider)
        if payload and signature:
            if not self._verify_signature(provider, payload, signature, secret):
                # Record failed webhook
                failed_webhook = PaymentWebhook(
                    tenant_id=tenant_id,
                    provider=provider,
                    external_tx_id=external_tx_id,
                    student_admission_number=student_admission_number,
                    amount=amount,
                    payload=payload,
                    status=WebhookStatus.FAILED,
                )
                db.add(failed_webhook)
                await db.flush()

                await log_audit(
                    db=db,
                    tenant_id=tenant_id,
                    actor_id=actor_id,
                    action="webhook_failed",
                    resource_type="payment_webhooks",
                    resource_id=failed_webhook.id,
                    new_value=self._serialize_for_audit({
                        "provider": provider.value,
                        "external_tx_id": external_tx_id,
                        "student_admission_number": student_admission_number,
                        "amount": amount,
                        "error": "Invalid signature",
                    }),
                    ip_address=ip_address,
                )

                return {
                    "webhook_id": str(failed_webhook.id),
                    "status": WebhookStatus.FAILED.value,
                    "message": "Invalid signature",
                    "invoice_updated": False,
                    "ledger_entry_id": None,
                }

        # 3. Find student by admission number
        student_result = await db.execute(
            select(Student).where(
                Student.tenant_id == tenant_id,
                Student.admission_number == student_admission_number,
            )
        )
        student = student_result.scalar_one_or_none()

        if not student:
            # Record failed webhook
            failed_webhook = PaymentWebhook(
                tenant_id=tenant_id,
                provider=provider,
                external_tx_id=external_tx_id,
                student_admission_number=student_admission_number,
                amount=amount,
                payload=payload,
                status=WebhookStatus.FAILED,
            )
            db.add(failed_webhook)
            await db.flush()

            await log_audit(
                db=db,
                tenant_id=tenant_id,
                actor_id=actor_id,
                action="webhook_failed",
                resource_type="payment_webhooks",
                resource_id=failed_webhook.id,
                new_value=self._serialize_for_audit({
                    "provider": provider.value,
                    "external_tx_id": external_tx_id,
                    "student_admission_number": student_admission_number,
                    "amount": amount,
                    "error": "Student not found",
                }),
                ip_address=ip_address,
            )

            return {
                "webhook_id": str(failed_webhook.id),
                "status": WebhookStatus.FAILED.value,
                "message": f"Student with admission number {student_admission_number} not found",
                "invoice_updated": False,
                "ledger_entry_id": None,
            }

        # 4. Find outstanding invoice for student (oldest unpaid/partially_paid)
        invoice_result = await db.execute(
            select(Invoice).where(
                Invoice.tenant_id == tenant_id,
                Invoice.student_id == student.id,
                Invoice.status.in_([
                    Invoice.status.type.python_type.UNPAID if hasattr(Invoice.status.type, 'python_type') else "unpaid",
                    "partially_paid",
                ]),
            ).order_by(Invoice.due_date.asc())
        )
        # Handle enum comparison properly
        from app.models.invoice import InvoiceStatus
        invoice_result = await db.execute(
            select(Invoice).where(
                Invoice.tenant_id == tenant_id,
                Invoice.student_id == student.id,
                Invoice.status.in_([InvoiceStatus.UNPAID, InvoiceStatus.PARTIALLY_PAID]),
            ).order_by(Invoice.due_date.asc())
        )
        invoice = invoice_result.scalar_one_or_none()

        # 5. Create webhook record
        webhook = PaymentWebhook(
            tenant_id=tenant_id,
            provider=provider,
            external_tx_id=external_tx_id,
            student_admission_number=student_admission_number,
            amount=amount,
            payload=payload,
            status=WebhookStatus.PROCESSED,
        )
        db.add(webhook)
        await db.flush()

        # 6. Record payment in ledger
        reference_id = f"WEBHOOK-{provider.value.upper()}-{external_tx_id}"
        description = f"Payment via {provider.value} (tx: {external_tx_id})"

        ledger_entry = await self.ledger_service.record_payment(
            db=db,
            tenant_id=tenant_id,
            actor_id=actor_id,
            student_id=student.id,
            amount=amount,
            reference_id=reference_id,
            description=description,
            invoice_id=invoice.id if invoice else None,
            ip_address=ip_address,
        )

        # 7. Check if invoice was updated
        invoice_updated = False
        if invoice:
            invoice_updated = True

        await log_audit(
            db=db,
            tenant_id=tenant_id,
            actor_id=actor_id,
            action="webhook_processed",
            resource_type="payment_webhooks",
            resource_id=webhook.id,
            new_value=self._serialize_for_audit({
                "provider": provider.value,
                "external_tx_id": external_tx_id,
                "student_id": str(student.id),
                "student_admission_number": student_admission_number,
                "amount": amount,
                "invoice_id": str(invoice.id) if invoice else None,
                "ledger_entry_id": str(ledger_entry.id),
            }),
            ip_address=ip_address,
        )

        return {
            "webhook_id": str(webhook.id),
            "status": WebhookStatus.PROCESSED.value,
            "message": "Payment processed successfully",
            "invoice_updated": invoice_updated,
            "ledger_entry_id": str(ledger_entry.id),
        }