import uuid
from datetime import datetime, timezone
from sqlalchemy import String, Boolean, ForeignKey, Enum, DateTime, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.class_ import LevelCategory
from app.models.types import GUID


class Subject(Base):
    __tablename__ = "subjects"

    id: Mapped[uuid.UUID] = mapped_column(
        GUID(), primary_key=True, default=uuid.uuid4
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    code: Mapped[str] = mapped_column(String(20), nullable=False)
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
    is_core: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    # Relationships
    tenant = relationship("Tenant", back_populates="subjects")
    assessments = relationship("Assessment", back_populates="subject")
    report_card_subjects = relationship("ReportCardSubject", back_populates="subject")

    __table_args__ = (
        UniqueConstraint("tenant_id", "code", "level_category", name="uq_subjects_tenant_code_level"),
        UniqueConstraint("tenant_id", "name", "level_category", name="uq_subjects_tenant_name_level"),
    )