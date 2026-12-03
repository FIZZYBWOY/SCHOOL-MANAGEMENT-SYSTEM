import uuid
from datetime import datetime, timezone
from sqlalchemy import String, Text, ForeignKey, DateTime, UniqueConstraint, Index
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.types import GUID


class SyncMutation(Base):
    """
    Immutable log of client mutations for offline-first sync.
    Each client mutation is stored once and never modified (idempotency).
    """
    __tablename__ = "sync_mutations"

    id: Mapped[uuid.UUID] = mapped_column(
        GUID(), primary_key=True, default=uuid.uuid4
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    client_mutation_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), nullable=False, index=True
    )
    entity_type: Mapped[str] = mapped_column(String(50), nullable=False)  # "mark", "attendance"
    entity_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), nullable=True, index=True)
    operation: Mapped[str] = mapped_column(String(20), nullable=False)  # "create", "update", "delete"
    payload: Mapped[str] = mapped_column(Text, nullable=False)  # JSON payload
    client_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    server_timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )
    processed: Mapped[bool] = mapped_column(default=False, nullable=False)
    result_entity_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), nullable=True)  # Server-side entity ID after processing
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Relationships
    tenant = relationship("Tenant", back_populates="sync_mutations")
    user = relationship("User", back_populates="sync_mutations")

    __table_args__ = (
        UniqueConstraint("tenant_id", "client_mutation_id", name="uq_sync_mutations_tenant_client_mutation"),
        Index("ix_sync_mutations_tenant_user_timestamp", "tenant_id", "user_id", "client_timestamp"),
    )


class Attendance(Base):
    """
    Attendance records for students.
    Supports offline-first entry with client_mutation_id for idempotent sync.
    """
    __tablename__ = "attendance"

    id: Mapped[uuid.UUID] = mapped_column(
        GUID(), primary_key=True, default=uuid.uuid4
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    student_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True
    )
    class_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("classes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    date: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False)  # "present", "absent", "late", "excused"
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    recorded_by_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    client_mutation_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), nullable=True, index=True)
    client_timestamp: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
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
    tenant = relationship("Tenant", back_populates="attendance_records")
    student = relationship("Student", back_populates="attendance_records")
    class_ = relationship("Class", back_populates="attendance_records")
    recorded_by = relationship("User", back_populates="attendance_recorded")

    __table_args__ = (
        UniqueConstraint("tenant_id", "student_id", "date", name="uq_attendance_tenant_student_date"),
        Index("ix_attendance_tenant_class_date", "tenant_id", "class_id", "date"),
    )