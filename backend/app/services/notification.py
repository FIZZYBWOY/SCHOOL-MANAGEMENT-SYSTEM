import logging
import uuid
from abc import ABC, abstractmethod
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Optional
from uuid import UUID

import httpx
from sqlalchemy import desc, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app.core.config import settings
from app.models.guardian import Guardian
from app.models.notification import (
    NotificationChannel,
    NotificationEventType,
    NotificationLog,
    NotificationProvider,
    NotificationStatus,
    NotificationTemplate,
)
from app.models.report_card import ReportCard
from app.models.student import Student
from app.models.student_guardian import StudentGuardian
from app.services.audit import log_audit
from app.services.base import TenantScopedService

logger = logging.getLogger(__name__)


@dataclass
class SMSDeliveryResult:
    """Normalized result returned by SMS provider adapters."""

    success: bool
    provider_message_id: str | None = None
    error_message: str | None = None


class SMSProvider(ABC):
    """Abstract SMS provider adapter interface."""

    provider_type: NotificationProvider

    @abstractmethod
    async def send_sms(self, recipient_phone: str, message: str) -> SMSDeliveryResult:
        """Send an SMS to recipient_phone and return a delivery result."""


class MockSMSProvider(SMSProvider):
    """Default in-memory mock SMS provider for development and tests."""

    provider_type = NotificationProvider.MOCK

    def __init__(self) -> None:
        self.sent_messages: list[dict[str, str]] = []

    async def send_sms(self, recipient_phone: str, message: str) -> SMSDeliveryResult:
        msg_id = f"mock-{uuid.uuid4().hex[:12]}"
        self.sent_messages.append(
            {
                "recipient_phone": recipient_phone,
                "message": message,
                "provider_message_id": msg_id,
            }
        )
        return SMSDeliveryResult(success=True, provider_message_id=msg_id)


class AfricasTalkingSMSProvider(SMSProvider):
    """Africa's Talking REST SMS adapter stub."""

    provider_type = NotificationProvider.AFRICASTALKING
    API_URL = "https://api.africastalking.com/version1/messaging"

    def __init__(
        self,
        username: str | None = None,
        api_key: str | None = None,
        sender_id: str | None = None,
    ) -> None:
        self.username = username or settings.AFRICASTALKING_USERNAME
        self.api_key = api_key or settings.AFRICASTALKING_API_KEY
        self.sender_id = sender_id or settings.AFRICASTALKING_SENDER_ID

    async def send_sms(self, recipient_phone: str, message: str) -> SMSDeliveryResult:
        if not self.username or not self.api_key:
            return SMSDeliveryResult(
                success=False,
                error_message="Africa's Talking credentials not configured",
            )
        payload: dict[str, Any] = {
            "username": self.username,
            "to": recipient_phone,
            "message": message,
        }
        if self.sender_id:
            payload["from"] = self.sender_id
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.post(
                    self.API_URL,
                    data=payload,
                    headers={
                        "apiKey": self.api_key,
                        "Accept": "application/json",
                    },
                )
                if response.status_code >= 400:
                    return SMSDeliveryResult(
                        success=False,
                        error_message=f"HTTP {response.status_code}: {response.text}",
                    )
                data = response.json()
                recipients = data.get("SMSMessageData", {}).get("Recipients", [])
                msg_id = recipients[0].get("messageId") if recipients else None
                return SMSDeliveryResult(success=True, provider_message_id=msg_id)
        except Exception as exc:
            return SMSDeliveryResult(success=False, error_message=str(exc))


class MTNSMSProvider(SMSProvider):
    """MTN SMS gateway adapter stub."""

    provider_type = NotificationProvider.MTN_SMS

    def __init__(
        self,
        api_key: str | None = None,
        sender_id: str | None = None,
    ) -> None:
        self.api_key = api_key or settings.MTN_SMS_API_KEY
        self.sender_id = sender_id or settings.MTN_SMS_SENDER_ID

    async def send_sms(self, recipient_phone: str, message: str) -> SMSDeliveryResult:
        if not self.api_key:
            return SMSDeliveryResult(
                success=False,
                error_message="MTN SMS credentials not configured",
            )
        return SMSDeliveryResult(
            success=False,
            error_message="MTN SMS HTTP endpoint not configured for this environment",
        )


class AirtelSMSProvider(SMSProvider):
    """Airtel SMS gateway adapter stub."""

    provider_type = NotificationProvider.AIRTEL_SMS

    def __init__(
        self,
        api_key: str | None = None,
        sender_id: str | None = None,
    ) -> None:
        self.api_key = api_key or settings.AIRTEL_SMS_API_KEY
        self.sender_id = sender_id or settings.AIRTEL_SMS_SENDER_ID

    async def send_sms(self, recipient_phone: str, message: str) -> SMSDeliveryResult:
        if not self.api_key:
            return SMSDeliveryResult(
                success=False,
                error_message="Airtel SMS credentials not configured",
            )
        return SMSDeliveryResult(
            success=False,
            error_message="Airtel SMS HTTP endpoint not configured for this environment",
        )


def get_sms_provider(
    provider: NotificationProvider | str | None = None,
) -> SMSProvider:
    """Resolve an SMS provider adapter instance from explicit choice or settings."""
    raw = provider.value if isinstance(provider, NotificationProvider) else (provider or settings.SMS_PROVIDER)
    normalized = raw.lower()
    if normalized == NotificationProvider.AFRICASTALKING.value:
        return AfricasTalkingSMSProvider()
    if normalized == NotificationProvider.MTN_SMS.value:
        return MTNSMSProvider()
    if normalized == NotificationProvider.AIRTEL_SMS.value:
        return AirtelSMSProvider()
    return MockSMSProvider()


class NotificationService(TenantScopedService[NotificationTemplate]):
    """Tenant-scoped service for notification templates, dispatch, and delivery logs."""

    def __init__(self, sms_provider: SMSProvider | None = None) -> None:
        super().__init__(NotificationTemplate)
        self.sms_provider = sms_provider

    # ------------------------------------------------------------------
    # Template management (tenant-isolated + audited)
    # ------------------------------------------------------------------

    async def list_templates(
        self,
        db: AsyncSession,
        tenant_id: UUID,
        *,
        event_type: NotificationEventType | None = None,
        channel: NotificationChannel | None = None,
        is_active: bool | None = None,
        skip: int = 0,
        limit: int = 100,
    ) -> tuple[list[NotificationTemplate], int]:
        stmt = select(NotificationTemplate).where(NotificationTemplate.tenant_id == tenant_id)
        if event_type is not None:
            stmt = stmt.where(NotificationTemplate.event_type == event_type)
        if channel is not None:
            stmt = stmt.where(NotificationTemplate.channel == channel)
        if is_active is not None:
            stmt = stmt.where(NotificationTemplate.is_active == is_active)

        total = (
            await db.execute(select(func.count()).select_from(stmt.subquery()))
        ).scalar_one()

        stmt = stmt.order_by(NotificationTemplate.created_at.desc()).offset(skip).limit(limit)
        templates = list((await db.execute(stmt)).scalars().all())
        return templates, total

    async def get_active_template(
        self,
        db: AsyncSession,
        tenant_id: UUID,
        event_type: NotificationEventType,
        channel: NotificationChannel = NotificationChannel.SMS,
    ) -> NotificationTemplate | None:
        stmt = select(NotificationTemplate).where(
            NotificationTemplate.tenant_id == tenant_id,
            NotificationTemplate.event_type == event_type,
            NotificationTemplate.channel == channel,
            NotificationTemplate.is_active == True,
        )
        return (await db.execute(stmt)).scalar_one_or_none()

    async def create_template(
        self,
        db: AsyncSession,
        tenant_id: UUID,
        actor_id: UUID | None,
        data: dict[str, Any],
        ip_address: str | None = None,
    ) -> NotificationTemplate:
        return await self.create(
            db=db,
            tenant_id=tenant_id,
            actor_id=actor_id,
            data=data,
            ip_address=ip_address,
            resource_type="notification_templates",
        )

    async def update_template(
        self,
        db: AsyncSession,
        tenant_id: UUID,
        actor_id: UUID | None,
        template_id: UUID,
        data: dict[str, Any],
        ip_address: str | None = None,
    ) -> NotificationTemplate | None:
        return await self.update(
            db=db,
            tenant_id=tenant_id,
            actor_id=actor_id,
            id=template_id,
            data=data,
            ip_address=ip_address,
            resource_type="notification_templates",
        )

    async def delete_template(
        self,
        db: AsyncSession,
        tenant_id: UUID,
        actor_id: UUID | None,
        template_id: UUID,
        ip_address: str | None = None,
    ) -> bool:
        return await self.delete(
            db=db,
            tenant_id=tenant_id,
            actor_id=actor_id,
            id=template_id,
            ip_address=ip_address,
            resource_type="notification_templates",
        )

    async def create_default_templates(
        self,
        db: AsyncSession,
        tenant_id: UUID,
        actor_id: UUID | None = None,
        ip_address: str | None = None,
    ) -> list[NotificationTemplate]:
        created: list[NotificationTemplate] = []
        for event_type, body in NotificationTemplate.default_templates().items():
            existing = await db.execute(
                select(NotificationTemplate).where(
                    NotificationTemplate.tenant_id == tenant_id,
                    NotificationTemplate.event_type == event_type,
                    NotificationTemplate.channel == NotificationChannel.SMS,
                )
            )
            if existing.scalar_one_or_none():
                continue
            tmpl = await self.create_template(
                db=db,
                tenant_id=tenant_id,
                actor_id=actor_id,
                data={
                    "event_type": event_type,
                    "channel": NotificationChannel.SMS,
                    "body_template": body,
                    "is_active": True,
                },
                ip_address=ip_address,
            )
            created.append(tmpl)
        return created

    async def render_template(
        self,
        db: AsyncSession,
        tenant_id: UUID,
        event_type: NotificationEventType,
        context: dict[str, Any],
        channel: NotificationChannel = NotificationChannel.SMS,
    ) -> str:
        tmpl = await self.get_active_template(db, tenant_id, event_type, channel)
        raw_template = (
            tmpl.body_template
            if tmpl
            else NotificationTemplate.default_templates().get(event_type, "")
        )
        safe_context = defaultdict(str, {k: "" if v is None else str(v) for k, v in context.items()})
        return raw_template.format_map(safe_context)

    # ------------------------------------------------------------------
    # Recipient lookup & idempotent dispatch
    # ------------------------------------------------------------------

    async def get_primary_guardian_for_student(
        self,
        db: AsyncSession,
        tenant_id: UUID,
        student_id: UUID,
    ) -> Guardian | None:
        stmt = (
            select(StudentGuardian)
            .options(joinedload(StudentGuardian.guardian))
            .where(
                StudentGuardian.tenant_id == tenant_id,
                StudentGuardian.student_id == student_id,
            )
            .order_by(desc(StudentGuardian.is_primary_contact), StudentGuardian.created_at.asc())
        )
        link = (await db.execute(stmt)).scalars().first()
        return link.guardian if link else None

    async def get_log_by_idempotency_key(
        self,
        db: AsyncSession,
        tenant_id: UUID,
        idempotency_key: str,
    ) -> NotificationLog | None:
        stmt = select(NotificationLog).where(
            NotificationLog.tenant_id == tenant_id,
            NotificationLog.idempotency_key == idempotency_key,
        )
        return (await db.execute(stmt)).scalar_one_or_none()

    async def list_logs(
        self,
        db: AsyncSession,
        tenant_id: UUID,
        *,
        student_id: UUID | None = None,
        student_ids: list[UUID] | None = None,
        guardian_id: UUID | None = None,
        event_type: NotificationEventType | None = None,
        status: NotificationStatus | None = None,
        channel: NotificationChannel | None = None,
        skip: int = 0,
        limit: int = 100,
    ) -> tuple[list[NotificationLog], int]:
        stmt = select(NotificationLog).where(NotificationLog.tenant_id == tenant_id)
        if student_id is not None:
            stmt = stmt.where(NotificationLog.student_id == student_id)
        # Ownership scoping (used for parent role): logs for any linked
        # student OR for the parent's own guardian account.
        ownership_clauses = []
        if student_ids is not None:
            ownership_clauses.append(NotificationLog.student_id.in_(student_ids))
        if guardian_id is not None:
            ownership_clauses.append(NotificationLog.guardian_id == guardian_id)
        if ownership_clauses:
            stmt = stmt.where(or_(*ownership_clauses))
        if event_type is not None:
            stmt = stmt.where(NotificationLog.event_type == event_type)
        if status is not None:
            stmt = stmt.where(NotificationLog.status == status)
        if channel is not None:
            stmt = stmt.where(NotificationLog.channel == channel)

        total = (
            await db.execute(select(func.count()).select_from(stmt.subquery()))
        ).scalar_one()

        stmt = stmt.order_by(desc(NotificationLog.created_at)).offset(skip).limit(limit)
        logs = list((await db.execute(stmt)).scalars().all())
        return logs, total

    async def dispatch_notification(
        self,
        db: AsyncSession,
        tenant_id: UUID,
        *,
        recipient_phone: str,
        event_type: NotificationEventType,
        message_body: str,
        idempotency_key: str,
        channel: NotificationChannel = NotificationChannel.SMS,
        student_id: UUID | None = None,
        guardian_id: UUID | None = None,
        provider: NotificationProvider | str | None = None,
        actor_id: UUID | None = None,
        ip_address: str | None = None,
    ) -> NotificationLog:
        """Dispatch a notification idempotently by (tenant_id, idempotency_key) and audit it."""
        existing = await self.get_log_by_idempotency_key(db, tenant_id, idempotency_key)
        if existing:
            return existing

        adapter = self.sms_provider if self.sms_provider and provider is None else get_sms_provider(provider)
        log = NotificationLog(
            tenant_id=tenant_id,
            student_id=student_id,
            guardian_id=guardian_id,
            recipient_phone=recipient_phone,
            event_type=event_type,
            channel=channel,
            message_body=message_body,
            provider=adapter.provider_type,
            idempotency_key=idempotency_key,
            status=NotificationStatus.QUEUED,
        )
        db.add(log)
        await db.flush()

        if channel == NotificationChannel.IN_APP:
            log.status = NotificationStatus.SENT
            log.sent_at = datetime.now(timezone.utc)
        else:
            result = await adapter.send_sms(recipient_phone, message_body)
            if result.success:
                log.status = NotificationStatus.SENT
                log.provider_message_id = result.provider_message_id
                log.sent_at = datetime.now(timezone.utc)
            else:
                log.status = NotificationStatus.FAILED
                log.error_message = result.error_message

        await db.flush()
        await db.refresh(log)

        await log_audit(
            db=db,
            tenant_id=tenant_id,
            actor_id=actor_id,
            action="dispatch" if log.status == NotificationStatus.SENT else "dispatch_failed",
            resource_type="notification_logs",
            resource_id=log.id,
            new_value={
                "student_id": str(student_id) if student_id else None,
                "guardian_id": str(guardian_id) if guardian_id else None,
                "recipient_phone": recipient_phone,
                "event_type": event_type.value,
                "channel": channel.value,
                "provider": log.provider.value,
                "status": log.status.value,
                "idempotency_key": idempotency_key,
                "provider_message_id": log.provider_message_id,
                "error_message": log.error_message,
            },
            ip_address=ip_address,
        )
        return log

    # ------------------------------------------------------------------
    # Domain event hooks
    # ------------------------------------------------------------------

    async def notify_payment_received(
        self,
        db: AsyncSession,
        tenant_id: UUID,
        *,
        student_id: UUID,
        amount: Decimal,
        reference_id: str,
        balance: Decimal | None = None,
        actor_id: UUID | None = None,
        ip_address: str | None = None,
    ) -> NotificationLog | None:
        student = (
            await db.execute(
                select(Student).where(Student.id == student_id, Student.tenant_id == tenant_id)
            )
        ).scalar_one_or_none()
        if not student:
            return None

        guardian = await self.get_primary_guardian_for_student(db, tenant_id, student_id)
        if not guardian or not guardian.phone_number:
            return None

        message_body = await self.render_template(
            db,
            tenant_id,
            NotificationEventType.PAYMENT_RECEIVED,
            {
                "guardian_name": guardian.full_name,
                "student_name": f"{student.first_name} {student.last_name}",
                "admission_number": student.admission_number,
                "amount": f"{Decimal(str(amount)):,.2f}",
                "reference_id": reference_id,
                "balance": f"{Decimal(str(balance)):,.2f}" if balance is not None else "0.00",
            },
        )
        return await self.dispatch_notification(
            db=db,
            tenant_id=tenant_id,
            recipient_phone=guardian.phone_number,
            event_type=NotificationEventType.PAYMENT_RECEIVED,
            message_body=message_body,
            idempotency_key=f"payment_received:{reference_id}",
            student_id=student.id,
            guardian_id=guardian.id,
            actor_id=actor_id,
            ip_address=ip_address,
        )

    async def notify_report_card_published(
        self,
        db: AsyncSession,
        tenant_id: UUID,
        *,
        report_card_id: UUID,
        actor_id: UUID | None = None,
        ip_address: str | None = None,
    ) -> NotificationLog | None:
        stmt = (
            select(ReportCard)
            .options(
                joinedload(ReportCard.student),
                joinedload(ReportCard.academic_year),
                joinedload(ReportCard.term),
            )
            .where(ReportCard.id == report_card_id, ReportCard.tenant_id == tenant_id)
        )
        report_card = (await db.execute(stmt)).scalar_one_or_none()
        if not report_card or not report_card.student:
            return None

        student = report_card.student
        guardian = await self.get_primary_guardian_for_student(db, tenant_id, student.id)
        if not guardian or not guardian.phone_number:
            return None

        token = report_card.verification_token or ""
        verification_url = f"/api/v1/report-cards/verify/{token}" if token else "N/A"
        message_body = await self.render_template(
            db,
            tenant_id,
            NotificationEventType.REPORT_CARD_PUBLISHED,
            {
                "guardian_name": guardian.full_name,
                "student_name": f"{student.first_name} {student.last_name}",
                "admission_number": student.admission_number,
                "academic_year_name": report_card.academic_year.name if report_card.academic_year else "",
                "term_name": report_card.term.name if report_card.term else "",
                "mean_grade": report_card.mean_grade or "N/A",
                "mean_points": str(report_card.mean_points) if report_card.mean_points is not None else "N/A",
                "class_rank": str(report_card.class_rank) if report_card.class_rank is not None else "N/A",
                "verification_token": token,
                "verification_url": verification_url,
            },
        )
        return await self.dispatch_notification(
            db=db,
            tenant_id=tenant_id,
            recipient_phone=guardian.phone_number,
            event_type=NotificationEventType.REPORT_CARD_PUBLISHED,
            message_body=message_body,
            idempotency_key=f"report_card_published:{report_card.id}",
            student_id=student.id,
            guardian_id=guardian.id,
            actor_id=actor_id,
            ip_address=ip_address,
        )

    async def send_fee_reminder(
        self,
        db: AsyncSession,
        tenant_id: UUID,
        *,
        student_id: UUID,
        balance: Decimal,
        idempotency_key: str,
        channel: NotificationChannel = NotificationChannel.SMS,
        provider: NotificationProvider | str | None = None,
        actor_id: UUID | None = None,
        ip_address: str | None = None,
    ) -> NotificationLog | None:
        student = (
            await db.execute(
                select(Student).where(Student.id == student_id, Student.tenant_id == tenant_id)
            )
        ).scalar_one_or_none()
        if not student:
            return None

        guardian = await self.get_primary_guardian_for_student(db, tenant_id, student_id)
        if not guardian or not guardian.phone_number:
            return None

        message_body = await self.render_template(
            db,
            tenant_id,
            NotificationEventType.FEE_REMINDER,
            {
                "guardian_name": guardian.full_name,
                "student_name": f"{student.first_name} {student.last_name}",
                "admission_number": student.admission_number,
                "balance": f"{Decimal(str(balance)):,.2f}",
            },
            channel=channel,
        )
        return await self.dispatch_notification(
            db=db,
            tenant_id=tenant_id,
            recipient_phone=guardian.phone_number,
            event_type=NotificationEventType.FEE_REMINDER,
            message_body=message_body,
            idempotency_key=idempotency_key,
            channel=channel,
            student_id=student.id,
            guardian_id=guardian.id,
            provider=provider,
            actor_id=actor_id,
            ip_address=ip_address,
        )
