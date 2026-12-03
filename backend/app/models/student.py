import uuid
from datetime import date, datetime, timezone
from enum import Enum as PyEnum
from sqlalchemy import Date, DateTime, Enum, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.types import GUID


class Gender(str, PyEnum):
    MALE = "male"
    FEMALE = "female"
    OTHER = "other"


class BoardingStatus(str, PyEnum):
    DAY = "day"
    BOARDING = "boarding"


class StudentStatus(str, PyEnum):
    ACTIVE = "active"
    GRADUATED = "graduated"
    TRANSFERRED = "transferred"
    SUSPENDED = "suspended"


class Student(Base):
    __tablename__ = "students"

    id: Mapped[uuid.UUID] = mapped_column(
        GUID(), primary_key=True, default=uuid.uuid4
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("tenants.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    admission_number: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    first_name: Mapped[str] = mapped_column(String(100), nullable=False)
    last_name: Mapped[str] = mapped_column(String(100), nullable=False)
    other_names: Mapped[str | None] = mapped_column(String(200), nullable=True)
    gender: Mapped[Gender] = mapped_column(
        Enum(
            Gender, name="gender_enum", native_enum=False,
            values_callable=lambda x: [e.value for e in x],
        ),
        nullable=False,
    )
    date_of_birth: Mapped[date] = mapped_column(Date, nullable=False)
    boarding_status: Mapped[BoardingStatus] = mapped_column(
        Enum(
            BoardingStatus, name="boarding_status_enum", native_enum=False,
            values_callable=lambda x: [e.value for e in x],
        ),
        nullable=False,
    )
    class_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(),
        ForeignKey("classes.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    status: Mapped[StudentStatus] = mapped_column(
        Enum(
            StudentStatus, name="student_status_enum", native_enum=False,
            values_callable=lambda x: [e.value for e in x],
        ),
        default=StudentStatus.ACTIVE,
        nullable=False,
        index=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    tenant: Mapped["Tenant"] = relationship("Tenant", back_populates="students")
    class_: Mapped["Class | None"] = relationship("Class", back_populates="students")
    guardians: Mapped[list["StudentGuardian"]] = relationship(
        "StudentGuardian", back_populates="student", cascade="all, delete-orphan"
    )
    invoices: Mapped[list["Invoice"]] = relationship("Invoice", back_populates="student")
    ledger_entries: Mapped[list["LedgerEntry"]] = relationship("LedgerEntry", back_populates="student")
    marks: Mapped[list["Mark"]] = relationship("Mark", back_populates="student")
    report_cards: Mapped[list["ReportCard"]] = relationship("ReportCard", back_populates="student")
    attendance_records: Mapped[list["Attendance"]] = relationship("Attendance", back_populates="student")

    __table_args__ = (
        UniqueConstraint("tenant_id", "admission_number", name="uq_students_tenant_admission"),
    )

    def __repr__(self) -> str:
        return f"<Student(id={self.id}, admission_number={self.admission_number}, name={self.first_name} {self.last_name})>"