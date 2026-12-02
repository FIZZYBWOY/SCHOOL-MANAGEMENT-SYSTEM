from typing import Optional
from uuid import UUID
from sqlalchemy import select, func, or_, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.grading_scheme import GradingScheme, GradingSchemeType
from app.models.class_ import LevelCategory
from app.schemas.grading_scheme import GradingSchemeCreate, GradingSchemeUpdate, GradingSchemeDefaultRequest
from app.services.base import TenantScopedService


class GradingSchemeService(TenantScopedService[GradingScheme]):
    def __init__(self):
        super().__init__(GradingScheme)

    async def get_by_tenant(
        self,
        db: AsyncSession,
        tenant_id: UUID,
        *,
        skip: int = 0,
        limit: int = 100,
        scheme_type: Optional[GradingSchemeType] = None,
        level_category: Optional[LevelCategory] = None,
        is_active: Optional[bool] = None,
        search: Optional[str] = None,
    ) -> tuple[list[GradingScheme], int]:
        stmt = select(GradingScheme).where(GradingScheme.tenant_id == tenant_id)

        if scheme_type:
            stmt = stmt.where(GradingScheme.scheme_type == scheme_type)
        if level_category:
            stmt = stmt.where(GradingScheme.level_category == level_category)
        if is_active is not None:
            stmt = stmt.where(GradingScheme.is_active == is_active)
        if search:
            stmt = stmt.where(GradingScheme.name.ilike(f"%{search}%"))

        count_stmt = select(func.count()).select_from(stmt.subquery())
        total = (await db.execute(count_stmt)).scalar_one()

        stmt = stmt.order_by(GradingScheme.name).offset(skip).limit(limit)
        result = await db.execute(stmt)
        schemes = result.scalars().all()

        return list(schemes), total

    async def get_default_for_level(
        self, db: AsyncSession, tenant_id: UUID, level_category: LevelCategory
    ) -> Optional[GradingScheme]:
        stmt = select(GradingScheme).where(
            GradingScheme.tenant_id == tenant_id,
            GradingScheme.level_category == level_category,
            GradingScheme.is_default == True,
            GradingScheme.is_active == True,
        )
        result = await db.execute(stmt)
        return result.scalar_one_or_none()

    async def set_as_default(self, db: AsyncSession, tenant_id: UUID, scheme_id: UUID) -> Optional[GradingScheme]:
        # First, unset all other defaults for this tenant and level_category
        scheme = await self.get_by_id(db, tenant_id, scheme_id)
        if not scheme:
            return None

        # Unset other defaults for same level_category
        await db.execute(
            update(GradingScheme)
            .where(
                GradingScheme.tenant_id == tenant_id,
                GradingScheme.level_category == scheme.level_category,
                GradingScheme.is_default == True,
            )
            .values(is_default=False)
        )

        # Set this one as default
        scheme.is_default = True
        await db.flush()
        await db.refresh(scheme)
        return scheme

    async def create_default_schemes(self, db: AsyncSession, tenant_id: UUID) -> list[GradingScheme]:
        """Create default grading schemes for a new tenant (idempotent)"""
        default_schemes = [
            {
                "name": "UNEB CBC Competency Descriptors",
                "scheme_type": GradingSchemeType.UNEB_CBC,
                "level_category": LevelCategory.CBC,
                "rules": GradingScheme.default_uneb_cbc_rules(),
                "is_default": True,
                "is_active": True,
            },
            {
                "name": "UNEB CBC Competency Descriptors (Primary)",
                "scheme_type": GradingSchemeType.UNEB_CBC,
                "level_category": LevelCategory.PRIMARY,
                "rules": GradingScheme.default_uneb_cbc_rules(),
                "is_default": True,
                "is_active": True,
            },
            {
                "name": "UNEB O-Level Grading",
                "scheme_type": GradingSchemeType.UNEB_O_LEVEL,
                "level_category": LevelCategory.O_LEVEL,
                "rules": GradingScheme.default_uneb_o_level_rules(),
                "is_default": True,
                "is_active": True,
            },
            {
                "name": "UNEB A-Level Grading",
                "scheme_type": GradingSchemeType.UNEB_A_LEVEL,
                "level_category": LevelCategory.A_LEVEL,
                "rules": GradingScheme.default_uneb_a_level_rules(),
                "is_default": True,
                "is_active": True,
            },
            {
                "name": "Custom Percentage Grading",
                "scheme_type": GradingSchemeType.CUSTOM_PERCENTAGE,
                "level_category": LevelCategory.O_LEVEL,
                "rules": GradingScheme.default_custom_percentage_rules(),
                "is_default": False,
                "is_active": True,
            },
        ]

        created = []
        for scheme_data in default_schemes:
            # Check if scheme with same name and level_category exists
            stmt = select(GradingScheme).where(
                GradingScheme.tenant_id == tenant_id,
                GradingScheme.name == scheme_data["name"],
                GradingScheme.level_category == scheme_data["level_category"],
            )
            result = await db.execute(stmt)
            existing = result.scalar_one_or_none()
            if not existing:
                scheme = GradingScheme(tenant_id=tenant_id, **scheme_data)
                db.add(scheme)
                created.append(scheme)

        if created:
            await db.flush()
            for s in created:
                await db.refresh(s)

        return created

    async def calculate_grade(
        self, scheme: GradingScheme, percentage: float
    ) -> tuple[str | None, float | None, str | None]:
        """
        Calculate grade, points, and competency level from percentage using scheme rules.
        Returns (grade, grade_points, competency_level)
        """
        rules = scheme.rules
        scheme_type = scheme.scheme_type
        pct = round(percentage)

        if scheme_type == GradingSchemeType.UNEB_CBC:
            # CBC uses competency levels 1-4 based on percentage bands
            bands = rules.get("percentage_bands", {})
            for level, band in bands.items():
                if band["min"] <= pct <= band["max"]:
                    descriptor = rules.get("descriptors", {}).get(level, {})
                    return level, None, descriptor.get("label")

        elif scheme_type == GradingSchemeType.UNEB_O_LEVEL:
            grades = rules.get("grades", {})
            for grade, info in grades.items():
                if info["min"] <= pct <= info["max"]:
                    return grade, float(info["points"]), None

        elif scheme_type == GradingSchemeType.UNEB_A_LEVEL:
            grades = rules.get("grades", {})
            for grade, info in grades.items():
                if info["min"] <= pct <= info["max"]:
                    return grade, float(info["points"]), None

        elif scheme_type in (GradingSchemeType.CUSTOM_PERCENTAGE, GradingSchemeType.CUSTOM_POINTS):
            grades = rules.get("grades", {})
            for grade, info in grades.items():
                if info["min"] <= pct <= info["max"]:
                    points = info.get("points")
                    return grade, float(points) if points is not None else None, None

        return None, None, None