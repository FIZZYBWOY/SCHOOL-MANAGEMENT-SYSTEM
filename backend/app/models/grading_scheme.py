import enum
import uuid
from datetime import datetime, timezone
from sqlalchemy import String, Boolean, ForeignKey, Enum, DateTime, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.class_ import LevelCategory
from app.models.types import GUID, JSONBType


class GradingSchemeType(str, enum.Enum):
    UNEB_CBC = "uneb_cbc"
    UNEB_O_LEVEL = "uneb_o_level"
    UNEB_A_LEVEL = "uneb_a_level"
    CUSTOM_PERCENTAGE = "custom_percentage"
    CUSTOM_POINTS = "custom_points"


class GradingScheme(Base):
    __tablename__ = "grading_schemes"

    id: Mapped[uuid.UUID] = mapped_column(
        GUID(), primary_key=True, default=uuid.uuid4
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    scheme_type: Mapped[GradingSchemeType] = mapped_column(
        Enum(
            GradingSchemeType,
            name="grading_scheme_type_enum",
            native_enum=False,
            values_callable=lambda x: [e.value for e in x],
        ),
        nullable=False,
        index=True,
    )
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
    rules: Mapped[dict] = mapped_column(JSONBType, nullable=False)
    is_default: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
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
    tenant = relationship("Tenant", back_populates="grading_schemes")
    report_cards = relationship("ReportCard", back_populates="grading_scheme")

    __table_args__ = (
        UniqueConstraint("tenant_id", "name", "level_category", name="uq_grading_schemes_tenant_name_level"),
    )

    # Default UNEB CBC rules (competency-based: 1=Exceeds, 2=Meets, 3=Approaching, 4=Below)
    @staticmethod
    def default_uneb_cbc_rules() -> dict:
        return {
            "scheme": "uneb_cbc",
            "descriptors": {
                "1": {"label": "Exceeds Expectation", "description": "Learner exceeds the expected competency level"},
                "2": {"label": "Meets Expectation", "description": "Learner meets the expected competency level"},
                "3": {"label": "Approaching Expectation", "description": "Learner is approaching the expected competency level"},
                "4": {"label": "Below Expectation", "description": "Learner is below the expected competency level"},
            },
            "percentage_bands": {
                "1": {"min": 80, "max": 100},
                "2": {"min": 50, "max": 79},
                "3": {"min": 30, "max": 49},
                "4": {"min": 0, "max": 29},
            }
        }

    # Default UNEB O-Level rules (grades 1-9, points 1-9)
    @staticmethod
    def default_uneb_o_level_rules() -> dict:
        return {
            "scheme": "uneb_o_level",
            "grades": {
                "D1": {"min": 80, "max": 100, "points": 1},
                "D2": {"min": 75, "max": 79, "points": 2},
                "C3": {"min": 70, "max": 74, "points": 3},
                "C4": {"min": 65, "max": 69, "points": 4},
                "C5": {"min": 60, "max": 64, "points": 5},
                "C6": {"min": 55, "max": 59, "points": 6},
                "P7": {"min": 50, "max": 54, "points": 7},
                "P8": {"min": 40, "max": 49, "points": 8},
                "F9": {"min": 0, "max": 39, "points": 9},
            },
            "division_cutoffs": {
                "Division 1": 8,
                "Division 2": 16,
                "Division 3": 24,
                "Division 4": 33,
            }
        }

    # Default UNEB A-Level rules (A-E, points)
    @staticmethod
    def default_uneb_a_level_rules() -> dict:
        return {
            "scheme": "uneb_a_level",
            "grades": {
                "A": {"min": 80, "max": 100, "points": 6},
                "B": {"min": 70, "max": 79, "points": 5},
                "C": {"min": 60, "max": 69, "points": 4},
                "D": {"min": 50, "max": 59, "points": 3},
                "E": {"min": 40, "max": 49, "points": 2},
                "O": {"min": 35, "max": 39, "points": 1},
                "F": {"min": 0, "max": 34, "points": 0},
            },
            "principal_pass_cutoff": 2,  # Points >= 2 for principal pass
            "subsidiary_pass_cutoff": 1,
        }

    @staticmethod
    def default_custom_percentage_rules() -> dict:
        return {
            "scheme": "custom_percentage",
            "grades": {
                "A+": {"min": 90, "max": 100, "points": 4.0},
                "A": {"min": 80, "max": 89, "points": 3.7},
                "B+": {"min": 75, "max": 79, "points": 3.3},
                "B": {"min": 70, "max": 74, "points": 3.0},
                "C+": {"min": 65, "max": 69, "points": 2.7},
                "C": {"min": 60, "max": 64, "points": 2.3},
                "D": {"min": 50, "max": 59, "points": 1.7},
                "F": {"min": 0, "max": 49, "points": 0.0},
            }
        }

    @staticmethod
    def get_default_rules(scheme_type: "GradingSchemeType") -> dict:
        defaults = {
            GradingSchemeType.UNEB_CBC: GradingScheme.default_uneb_cbc_rules,
            GradingSchemeType.UNEB_O_LEVEL: GradingScheme.default_uneb_o_level_rules,
            GradingSchemeType.UNEB_A_LEVEL: GradingScheme.default_uneb_a_level_rules,
            GradingSchemeType.CUSTOM_PERCENTAGE: GradingScheme.default_custom_percentage_rules,
        }
        return defaults.get(scheme_type, GradingScheme.default_custom_percentage_rules)()