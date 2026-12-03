import uuid
from datetime import datetime, timezone
from enum import Enum as PyEnum
from sqlalchemy import DateTime, Enum, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.types import GUID


class LevelCategory(str, PyEnum):
    PRIMARY = "primary"
    CBC = "cbc"
    O_LEVEL = "o_level"
    A_LEVEL = "a_level"


class Class(Base):
    __tablename__ = "classes"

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
    level_category: Mapped[LevelCategory] = mapped_column(
        Enum(
            LevelCategory,
            name="level_category_enum",
            native_enum=False,
            values_callable=lambda x: [e.value for e in x],
        ),
        nullable=False,
        index=True,
    )
    stream: Mapped[str | None] = mapped_column(String(50), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    tenant: Mapped["Tenant"] = relationship("Tenant", back_populates="classes")
    students: Mapped[list["Student"]] = relationship("Student", back_populates="class_")
    fee_structures: Mapped[list["FeeStructure"]] = relationship("FeeStructure", back_populates="class_")
    assessments: Mapped[list["Assessment"]] = relationship("Assessment", back_populates="class_")
    attendance_records: Mapped[list["Attendance"]] = relationship("Attendance", back_populates="class_")

    __table_args__ = (
        UniqueConstraint("tenant_id", "name", "stream", name="uq_classes_tenant_name_stream"),
    )

    def __repr__(self) -> str:
        return f"<Class(id={self.id}, name={self.name}, stream={self.stream}, level={self.level_category})>"