import uuid
from datetime import date, datetime, timezone
from sqlalchemy import Boolean, Date, DateTime, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.types import GUID


class Term(Base):
    __tablename__ = "terms"

    id: Mapped[uuid.UUID] = mapped_column(
        GUID(), primary_key=True, default=uuid.uuid4
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("tenants.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    academic_year_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("academic_years.id", ondelete="CASCADE"),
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

    tenant: Mapped["Tenant"] = relationship("Tenant", back_populates="terms")
    academic_year: Mapped["AcademicYear"] = relationship("AcademicYear", back_populates="terms")
    fee_structures: Mapped[list["FeeStructure"]] = relationship("FeeStructure", back_populates="term")
    assessments: Mapped[list["Assessment"]] = relationship("Assessment", back_populates="term")
    report_cards: Mapped[list["ReportCard"]] = relationship("ReportCard", back_populates="term")

    __table_args__ = (
        UniqueConstraint("tenant_id", "academic_year_id", "name", name="uq_terms_tenant_year_name"),
    )

    def __repr__(self) -> str:
        return f"<Term(id={self.id}, name={self.name}, academic_year_id={self.academic_year_id})>"