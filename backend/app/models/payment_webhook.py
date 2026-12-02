import uuid
from datetime import datetime, timezone
from enum import Enum as PyEnum
from sqlalchemy import DateTime, Enum, ForeignKey, Numeric, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.types import GUID, JSONDict


class PaymentProvider(str, PyEnum):
    MTN_MOMO = "mtn_momo"
    AIRTEL_MONEY = "airtel_money"
    SCHOOLPAY = "schoolpay"
    BANK = "bank"
    MANUAL = "manual"


class WebhookStatus(str, PyEnum):
    PROCESSED = "processed"
    DUPLICATE = "duplicate"
    FAILED = "failed"


class PaymentWebhook(Base):
    __tablename__ = "payment_webhooks"

    id: Mapped[uuid.UUID] = mapped_column(
        GUID(), primary_key=True, default=uuid.uuid4
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("tenants.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    provider: Mapped[PaymentProvider] = mapped_column(
        Enum(
            PaymentProvider, name="payment_provider_enum", native_enum=False,
            values_callable=lambda x: [e.value for e in x],
        ),
        nullable=False,
        index=True,
    )
    external_tx_id: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    student_admission_number: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    amount: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False)
    payload: Mapped[dict | None] = mapped_column(JSONDict, nullable=True)
    status: Mapped[WebhookStatus] = mapped_column(
        Enum(
            WebhookStatus, name="webhook_status_enum", native_enum=False,
            values_callable=lambda x: [e.value for e in x],
        ),
        default=WebhookStatus.PROCESSED,
        nullable=False,
        index=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    tenant: Mapped["Tenant"] = relationship("Tenant", back_populates="payment_webhooks")

    __table_args__ = (
        UniqueConstraint("tenant_id", "provider", "external_tx_id",
                         name="uq_payment_webhooks_tenant_provider_external_tx"),
    )

    def __repr__(self) -> str:
        return f"<PaymentWebhook(id={self.id}, provider={self.provider}, external_tx_id={self.external_tx_id}, status={self.status})>"