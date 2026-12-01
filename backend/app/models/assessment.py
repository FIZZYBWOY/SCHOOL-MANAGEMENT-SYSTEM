import enum
import uuid
from datetime import date, datetime, timezone
from decimal import Decimal
from sqlalchemy import String, Numeric, Boolean, ForeignKey, Date, DateTime, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.class_ import LevelCategory
from app.models.types import GUID


class AssessmentTypeEnum(str, enum.Enum):
    CONTINUOUS = "continuous"
    MIDTERM = "midterm"
    ENDTERM = "endterm"
    MOCK = "mock"
    PROJECT = "project"
    PRACTICAL = "practical"


class AssessmentType(Base):
    __tablename__ = "assessment_types"

    id: Mapped[uuid.UUID] = mapped_column(
        GUID(), primary_key=True, default=uuid.uuid4
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    code: Mapped[str] = mapped_column(String(20), nullable=False)
    weight: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, default=Decimal("1.00"))
    is_exam: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    # Relationships
    tenant = relationship("Tenant", back_populates="assessment_types")
    assessments = relationship("Assessment", back_populates="assessment_type")

    __table_args__ = (
        UniqueConstraint("tenant_id", "code", name="uq_assessment_types_tenant_code"),
    )

    # Default assessment types for UNEB curriculum
    @staticmethod
    def default_types() -> list[dict]:
        return [
            {"code": "CAT1", "name": "Continuous Assessment 1", "weight": Decimal("15.00"), "is_exam": False},
            {"code": "CAT2", "name": "Continuous Assessment 2", "weight": Decimal("15.00"), "is_exam": False},
            {"code": "CAT3", "name": "Continuous Assessment 3", "weight": Decimal("10.00"), "is_exam": False},
            {"code": "MIDTERM", "name": "Midterm Exam", "weight": Decimal("20.00"), "is_exam": True},
            {"code": "ENDTERM", "name": "End of Term Exam", "weight": Decimal("40.00"), "is_exam": True},
        ]


class Assessment(Base):
    __tablename__ = "assessments"

    id: Mapped[uuid.UUID] = mapped_column(
        GUID(), primary_key=True, default=uuid.uuid4
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    academic_year_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("academic_years.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    term_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("terms.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    class_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("classes.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    subject_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("subjects.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    assessment_type_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("assessment_types.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    max_marks: Mapped[Decimal] = mapped_column(Numeric(6, 2), nullable=False, default=Decimal("100.00"))
    assessment_date: Mapped[date] = mapped_column(Date, nullable=False)
    is_published: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    # Relationships
    tenant = relationship("Tenant", back_populates="assessments")
    academic_year = relationship("AcademicYear", back_populates="assessments")
    term = relationship("Term", back_populates="assessments")
    class_ = relationship("Class", back_populates="assessments")
    subject = relationship("Subject", back_populates="assessments")
    assessment_type = relationship("AssessmentType", back_populates="assessments")
    marks = relationship("Mark", back_populates="assessment")