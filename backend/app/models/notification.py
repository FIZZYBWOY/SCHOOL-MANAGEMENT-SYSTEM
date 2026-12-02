import enum
import uuid
from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.types import GUID


class NotificationEventType(str, enum.Enum):
    PAYMENT_RECEIVED = "payment_received"
    FEE_REMINDER = "fee_reminder"
    REPORT_CARD_PUBLISHED = "report_card_published"


class NotificationChannel(str, enum.Enum):
    SMS = "sms"
    IN_APP = "in_app"


class NotificationProvider(str, enum.Enum):
    AFRICASTALKING = "africastalking"
    MTN_SMS = "mtn_sms"
    AIRTEL_SMS = "airtel_sms"
    MOCK = "mock"


class NotificationStatus(str, enum.Enum):
    QUEUED = "queued"
    SENT = "sent"
    FAILED = "failed"


class NotificationTemplate(Base):
    __tablename__ = "notification_templates"

    id: Mapped[uuid.UUID] = mapped_column(
        GUID(), primary_key=True, default=uuid.uuid4
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("tenants.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    event_type: Mapped[NotificationEventType] = mapped_column(
        Enum(
            NotificationEventType,
            name="notification_event_type_enum",
            native_enum=False,
            values_callable=lambda x: [e.value for e in x],
        ),
        nullable=False,
        index=True,
    )
    channel: Mapped[NotificationChannel] = mapped_column(
        Enum(
            NotificationChannel,
            name="notification_channel_enum",
            native_enum=False,
            values_callable=lambda x: [e.value for e in x],
        ),
        nullable=False,
        default=NotificationChannel.SMS,
    )
    body_template: Mapped[str] = mapped_column(Text, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    tenant = relationship("Tenant", back_populates="notification_templates")

    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "event_type",
            "channel",
            name="uq_notification_templates_tenant_event_channel",
        ),
    )

    @staticmethod
    def default_templates() -> dict[NotificationEventType, str]:
        return {
            NotificationEventType.PAYMENT_RECEIVED: (
                "Dear {guardian_name}, payment of UGX {amount} for {student_name} "
                "({admission_number}) has been received (Ref: {reference_id}). "
                "Current balance: UGX {balance}."
            ),
            NotificationEventType.FEE_REMINDER: (
                "Dear {guardian_name}, reminder that {student_name} ({admission_number}) "
                "has an outstanding fee balance of UGX {balance}."
            ),
            NotificationEventType.REPORT_CARD_PUBLISHED: (
                "Dear {guardian_name}, {term_name} ({academic_year_name}) report card for "
                "{student_name} ({admission_number}) is published. Mean grade: {mean_grade}. "
                "Verify: {verification_url}"
            ),
        }


class NotificationLog(Base):
    __tablename__ = "notification_logs"

    id: Mapped[uuid.UUID] = mapped_column(
        GUID(), primary_key=True, default=uuid.uuid4
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("tenants.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    student_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(),
        ForeignKey("students.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    guardian_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(),
        ForeignKey("guardians.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    recipient_phone: Mapped[str] = mapped_column(String(30), nullable=False)
    event_type: Mapped[NotificationEventType] = mapped_column(
        Enum(
            NotificationEventType,
            name="notification_event_type_enum",
            native_enum=False,
            values_callable=lambda x: [e.value for e in x],
        ),
        nullable=False,
        index=True,
    )
    channel: Mapped[NotificationChannel] = mapped_column(
        Enum(
            NotificationChannel,
            name="notification_channel_enum",
            native_enum=False,
            values_callable=lambda x: [e.value for e in x],
        ),
        nullable=False,
        default=NotificationChannel.SMS,
    )
    message_body: Mapped[str] = mapped_column(Text, nullable=False)
    provider: Mapped[NotificationProvider] = mapped_column(
        Enum(
            NotificationProvider,
            name="notification_provider_enum",
            native_enum=False,
            values_callable=lambda x: [e.value for e in x],
        ),
        nullable=False,
        default=NotificationProvider.MOCK,
    )
    provider_message_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    idempotency_key: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[NotificationStatus] = mapped_column(
        Enum(
            NotificationStatus,
            name="notification_status_enum",
            native_enum=False,
            values_callable=lambda x: [e.value for e in x],
        ),
        nullable=False,
        default=NotificationStatus.QUEUED,
        index=True,
    )
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    tenant = relationship("Tenant", back_populates="notification_logs")
    student = relationship("Student")
    guardian = relationship("Guardian")

    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "idempotency_key",
            name="uq_notification_logs_tenant_idempotency",
        ),
    )
