import uuid
from datetime import datetime, timezone
from enum import Enum as PyEnum
from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, Numeric, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.types import GUID, JSONDict


class LedgerEntryType(str, PyEnum):
    DEBIT = "debit"
    CREDIT = "credit"


class LedgerEntrySource(str, PyEnum):
    INVOICE = "invoice"
    PAYMENT = "payment"
    BURSARY = "bursary"
    ADJUSTMENT = "adjustment"
    REVERSAL = "reversal"


class LedgerEntry(Base):
    __tablename__ = "ledger_entries"

    id: Mapped[uuid.UUID] = mapped_column(
        GUID(), primary_key=True, default=uuid.uuid4
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("tenants.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    student_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("students.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    invoice_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(),
        ForeignKey("invoices.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    entry_type: Mapped[LedgerEntryType] = mapped_column(
        Enum(
            LedgerEntryType, name="ledger_entry_type_enum", native_enum=False,
            values_callable=lambda x: [e.value for e in x],
        ),
        nullable=False,
        index=True,
    )
    amount: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False)
    source: Mapped[LedgerEntrySource] = mapped_column(
        Enum(
            LedgerEntrySource, name="ledger_entry_source_enum", native_enum=False,
            values_callable=lambda x: [e.value for e in x],
        ),
        nullable=False,
        index=True,
    )
    reference_id: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    description: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False, index=True
    )

    tenant: Mapped["Tenant"] = relationship("Tenant", back_populates="ledger_entries")
    student: Mapped["Student"] = relationship("Student", back_populates="ledger_entries")
    invoice: Mapped["Invoice | None"] = relationship("Invoice", back_populates="ledger_entries")
    created_by_user: Mapped["User | None"] = relationship("User")

    __table_args__ = (
        UniqueConstraint("tenant_id", "reference_id", name="uq_ledger_entries_tenant_reference_id"),
    )

    def __repr__(self) -> str:
        return f"<LedgerEntry(id={self.id}, student_id={self.student_id}, type={self.entry_type}, amount={self.amount})>"