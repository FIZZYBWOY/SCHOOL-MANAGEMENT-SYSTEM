import uuid
from datetime import datetime, timezone
from enum import Enum as PyEnum
from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, Numeric, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.types import GUID


class FeeStructure(Base):
    __tablename__ = "fee_structures"

    id: Mapped[uuid.UUID] = mapped_column(
        GUID(), primary_key=True, default=uuid.uuid4
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("tenants.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    academic_year_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("academic_years.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    term_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(),
        ForeignKey("terms.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    class_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(),
        ForeignKey("classes.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    boarding_status: Mapped[str | None] = mapped_column(String(50), nullable=True)
    amount: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    tenant: Mapped["Tenant"] = relationship("Tenant", back_populates="fee_structures")
    academic_year: Mapped["AcademicYear"] = relationship("AcademicYear", back_populates="fee_structures")
    term: Mapped["Term | None"] = relationship("Term", back_populates="fee_structures")
    class_: Mapped["Class | None"] = relationship("Class", back_populates="fee_structures")
    invoices: Mapped[list["Invoice"]] = relationship("Invoice", back_populates="fee_structure")

    __table_args__ = (
        UniqueConstraint("tenant_id", "name", "academic_year_id", "term_id", "class_id", "boarding_status",
                         name="uq_fee_structures_tenant_name_year_term_class_boarding"),
    )

    def __repr__(self) -> str:
        return f"<FeeStructure(id={self.id}, name={self.name}, amount={self.amount})>"