import uuid
from datetime import date, datetime, timezone
from sqlalchemy import Boolean, Date, DateTime, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.types import GUID


class AcademicYear(Base):
    __tablename__ = "academic_years"

    id: Mapped[uuid.UUID] = mapped_column(
        GUID(), primary_key=True, default=uuid.uuid4
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("tenants.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    is_current: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    tenant: Mapped["Tenant"] = relationship("Tenant", back_populates="academic_years")
    terms: Mapped[list["Term"]] = relationship("Term", back_populates="academic_year", cascade="all, delete-orphan")
    fee_structures: Mapped[list["FeeStructure"]] = relationship("FeeStructure", back_populates="academic_year")
    assessments: Mapped[list["Assessment"]] = relationship("Assessment", back_populates="academic_year")
    report_cards: Mapped[list["ReportCard"]] = relationship("ReportCard", back_populates="academic_year")

    __table_args__ = (
        UniqueConstraint("tenant_id", "name", name="uq_academic_years_tenant_name"),
    )

    def __repr__(self) -> str:
        return f"<AcademicYear(id={self.id}, name={self.name}, tenant_id={self.tenant_id})>"