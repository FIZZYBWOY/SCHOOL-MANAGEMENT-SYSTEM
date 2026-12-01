import uuid
from datetime import datetime, timezone
from sqlalchemy import Boolean, DateTime, ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.types import GUID


class StudentGuardian(Base):
    __tablename__ = "student_guardians"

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
        ForeignKey("students.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    guardian_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("guardians.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    is_primary_contact: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    tenant: Mapped["Tenant"] = relationship("Tenant", back_populates="student_guardians")
    student: Mapped["Student"] = relationship("Student", back_populates="guardians")
    guardian: Mapped["Guardian"] = relationship("Guardian", back_populates="students")

    __table_args__ = (
        UniqueConstraint("tenant_id", "student_id", "guardian_id", name="uq_student_guardians_tenant_student_guardian"),
    )

    def __repr__(self) -> str:
        return f"<StudentGuardian(student_id={self.student_id}, guardian_id={self.guardian_id}, primary={self.is_primary_contact})>"