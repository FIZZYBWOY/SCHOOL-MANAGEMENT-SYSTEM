import enum
import uuid
from datetime import date, datetime, timezone
from decimal import Decimal
from sqlalchemy import String, Text, Integer, Numeric, ForeignKey, Enum, Date, DateTime, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.types import GUID


class ReportCardStatus(str, enum.Enum):
    DRAFT = "draft"
    GENERATED = "generated"
    PUBLISHED = "published"
    ARCHIVED = "archived"


class ReportCard(Base):
    __tablename__ = "report_cards"

    id: Mapped[uuid.UUID] = mapped_column(
        GUID(), primary_key=True, default=uuid.uuid4
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    student_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True
    )
    academic_year_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("academic_years.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    term_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("terms.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    grading_scheme_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), ForeignKey("grading_schemes.id", ondelete="SET NULL"), nullable=True
    )
    status: Mapped[ReportCardStatus] = mapped_column(
        Enum(
            ReportCardStatus, name="report_card_status_enum", native_enum=False,
            values_callable=lambda x: [e.value for e in x],
        ),
        nullable=False,
        default=ReportCardStatus.DRAFT,
        index=True,
    )
    pdf_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    qr_code_data: Mapped[str | None] = mapped_column(String(500), nullable=True)
    verification_token: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)
    class_rank: Mapped[int | None] = mapped_column(Integer, nullable=True)
    stream_rank: Mapped[int | None] = mapped_column(Integer, nullable=True)
    total_students_in_class: Mapped[int | None] = mapped_column(Integer, nullable=True)
    total_students_in_stream: Mapped[int | None] = mapped_column(Integer, nullable=True)
    mean_grade: Mapped[str | None] = mapped_column(String(10), nullable=True)
    mean_points: Mapped[Decimal | None] = mapped_column(Numeric(4, 2), nullable=True)
    class_teacher_comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    headteacher_comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    next_term_begins: Mapped[date | None] = mapped_column(Date, nullable=True)
    school_reopens: Mapped[date | None] = mapped_column(Date, nullable=True)
    generated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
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
    tenant = relationship("Tenant", back_populates="report_cards")
    student = relationship("Student", back_populates="report_cards")
    academic_year = relationship("AcademicYear", back_populates="report_cards")
    term = relationship("Term", back_populates="report_cards")
    grading_scheme = relationship("GradingScheme", back_populates="report_cards")
    subjects = relationship("ReportCardSubject", back_populates="report_card", cascade="all, delete-orphan")

    __table_args__ = (
        UniqueConstraint("tenant_id", "student_id", "academic_year_id", "term_id", name="uq_report_cards_tenant_student_year_term"),
    )


class ReportCardSubject(Base):
    __tablename__ = "report_card_subjects"

    id: Mapped[uuid.UUID] = mapped_column(
        GUID(), primary_key=True, default=uuid.uuid4
    )
    report_card_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("report_cards.id", ondelete="CASCADE"), nullable=False, index=True
    )
    subject_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("subjects.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    continuous_marks: Mapped[Decimal | None] = mapped_column(Numeric(6, 2), nullable=True)
    exam_marks: Mapped[Decimal | None] = mapped_column(Numeric(6, 2), nullable=True)
    total_marks: Mapped[Decimal | None] = mapped_column(Numeric(6, 2), nullable=True)
    grade: Mapped[str | None] = mapped_column(String(10), nullable=True)
    grade_points: Mapped[Decimal | None] = mapped_column(Numeric(4, 2), nullable=True)
    competency_level: Mapped[str | None] = mapped_column(String(50), nullable=True)
    subject_teacher_comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    subject_position: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    # Relationships
    report_card = relationship("ReportCard", back_populates="subjects")
    subject = relationship("Subject", back_populates="report_card_subjects")

    __table_args__ = (
        UniqueConstraint("report_card_id", "subject_id", name="uq_report_card_subjects_card_subject"),
    )