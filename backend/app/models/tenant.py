import uuid
from datetime import datetime, timezone
from sqlalchemy import Boolean, DateTime, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.types import GUID


class Tenant(Base):
    __tablename__ = "tenants"

    id: Mapped[uuid.UUID] = mapped_column(
        GUID(), primary_key=True, default=uuid.uuid4
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    slug: Mapped[str] = mapped_column(String(100), nullable=False, unique=True, index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    users: Mapped[list["User"]] = relationship("User", back_populates="tenant")
    academic_years: Mapped[list["AcademicYear"]] = relationship("AcademicYear", back_populates="tenant")
    terms: Mapped[list["Term"]] = relationship("Term", back_populates="tenant")
    classes: Mapped[list["Class"]] = relationship("Class", back_populates="tenant")
    students: Mapped[list["Student"]] = relationship("Student", back_populates="tenant")
    guardians: Mapped[list["Guardian"]] = relationship("Guardian", back_populates="tenant")
    student_guardians: Mapped[list["StudentGuardian"]] = relationship("StudentGuardian", back_populates="tenant")
    fee_structures: Mapped[list["FeeStructure"]] = relationship("FeeStructure", back_populates="tenant")
    invoices: Mapped[list["Invoice"]] = relationship("Invoice", back_populates="tenant")
    ledger_entries: Mapped[list["LedgerEntry"]] = relationship("LedgerEntry", back_populates="tenant")
    payment_webhooks: Mapped[list["PaymentWebhook"]] = relationship("PaymentWebhook", back_populates="tenant")
    subjects: Mapped[list["Subject"]] = relationship("Subject", back_populates="tenant")
    grading_schemes: Mapped[list["GradingScheme"]] = relationship("GradingScheme", back_populates="tenant")
    assessment_types: Mapped[list["AssessmentType"]] = relationship("AssessmentType", back_populates="tenant")
    assessments: Mapped[list["Assessment"]] = relationship("Assessment", back_populates="tenant")
    marks: Mapped[list["Mark"]] = relationship("Mark", back_populates="tenant")
    report_cards: Mapped[list["ReportCard"]] = relationship("ReportCard", back_populates="tenant")
    notification_templates: Mapped[list["NotificationTemplate"]] = relationship(
        "NotificationTemplate", back_populates="tenant"
    )
    notification_logs: Mapped[list["NotificationLog"]] = relationship(
        "NotificationLog", back_populates="tenant"
    )
    audit_logs: Mapped[list["AuditLog"]] = relationship("AuditLog", back_populates="tenant")
    sync_mutations: Mapped[list["SyncMutation"]] = relationship("SyncMutation", back_populates="tenant")
    attendance_records: Mapped[list["Attendance"]] = relationship("Attendance", back_populates="tenant")

    __table_args__ = (
        UniqueConstraint("slug", name="uq_tenants_slug"),
    )

    def __repr__(self) -> str:
        return f"<Tenant(id={self.id}, name={self.name}, slug={self.slug})>"