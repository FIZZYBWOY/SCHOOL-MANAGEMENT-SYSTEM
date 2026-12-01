from typing import Optional
from uuid import UUID
from sqlalchemy import select, func, or_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.subject import Subject
from app.models.class_ import LevelCategory
from app.schemas.subject import SubjectCreate, SubjectUpdate
from app.services.base import TenantScopedService


class SubjectService(TenantScopedService[Subject]):
    def __init__(self):
        super().__init__(Subject)

    async def get_by_tenant(
        self,
        db: AsyncSession,
        tenant_id: UUID,
        *,
        skip: int = 0,
        limit: int = 100,
        level_category: Optional[LevelCategory] = None,
        search: Optional[str] = None,
        is_core: Optional[bool] = None,
    ) -> tuple[list[Subject], int]:
        stmt = select(Subject).where(Subject.tenant_id == tenant_id)

        if level_category:
            stmt = stmt.where(Subject.level_category == level_category)
        if is_core is not None:
            stmt = stmt.where(Subject.is_core == is_core)
        if search:
            stmt = stmt.where(
                or_(
                    Subject.name.ilike(f"%{search}%"),
                    Subject.code.ilike(f"%{search}%"),
                )
            )

        # Get total count
        count_stmt = select(func.count()).select_from(stmt.subquery())
        total = (await db.execute(count_stmt)).scalar_one()

        # Get paginated results
        stmt = stmt.order_by(Subject.name).offset(skip).limit(limit)
        result = await db.execute(stmt)
        subjects = result.scalars().all()

        return list(subjects), total

    async def get_by_code(
        self,
        db: AsyncSession,
        tenant_id: UUID,
        code: str,
        level_category: Optional[LevelCategory] = None,
    ) -> Optional[Subject]:
        stmt = select(Subject).where(
            Subject.tenant_id == tenant_id,
            Subject.code == code,
        )
        if level_category is not None:
            stmt = stmt.where(Subject.level_category == level_category)
        result = await db.execute(stmt)
        return result.scalar_one_or_none()

    async def create_default_subjects(self, db: AsyncSession, tenant_id: UUID) -> list[Subject]:
        """Create default subjects for a new tenant based on UNEB curriculum"""
        default_subjects = [
            # Primary
            {"name": "English", "code": "ENG", "level_category": LevelCategory.PRIMARY, "is_core": True},
            {"name": "Mathematics", "code": "MAT", "level_category": LevelCategory.PRIMARY, "is_core": True},
            {"name": "Science", "code": "SCI", "level_category": LevelCategory.PRIMARY, "is_core": True},
            {"name": "Social Studies", "code": "SST", "level_category": LevelCategory.PRIMARY, "is_core": True},
            {"name": "Literacy", "code": "LIT", "level_category": LevelCategory.PRIMARY, "is_core": True},
            # CBC (Lower Secondary)
            {"name": "English", "code": "ENG", "level_category": LevelCategory.CBC, "is_core": True},
            {"name": "Mathematics", "code": "MAT", "level_category": LevelCategory.CBC, "is_core": True},
            {"name": "Integrated Science", "code": "ISC", "level_category": LevelCategory.CBC, "is_core": True},
            {"name": "Social Studies", "code": "SST", "level_category": LevelCategory.CBC, "is_core": True},
            {"name": "Kiswahili", "code": "KIS", "level_category": LevelCategory.CBC, "is_core": True},
            {"name": "Physical Education", "code": "PE", "level_category": LevelCategory.CBC, "is_core": False},
            {"name": "Creative Arts", "code": "ART", "level_category": LevelCategory.CBC, "is_core": False},
            {"name": "Religious Education", "code": "RE", "level_category": LevelCategory.CBC, "is_core": False},
            # O-Level
            {"name": "English Language", "code": "ENG", "level_category": LevelCategory.O_LEVEL, "is_core": True},
            {"name": "Mathematics", "code": "MAT", "level_category": LevelCategory.O_LEVEL, "is_core": True},
            {"name": "Biology", "code": "BIO", "level_category": LevelCategory.O_LEVEL, "is_core": True},
            {"name": "Chemistry", "code": "CHM", "level_category": LevelCategory.O_LEVEL, "is_core": True},
            {"name": "Physics", "code": "PHY", "level_category": LevelCategory.O_LEVEL, "is_core": True},
            {"name": "Geography", "code": "GEO", "level_category": LevelCategory.O_LEVEL, "is_core": False},
            {"name": "History", "code": "HIS", "level_category": LevelCategory.O_LEVEL, "is_core": False},
            {"name": "Commerce", "code": "COM", "level_category": LevelCategory.O_LEVEL, "is_core": False},
            {"name": "Kiswahili", "code": "KIS", "level_category": LevelCategory.O_LEVEL, "is_core": False},
            {"name": "Literature in English", "code": "LIT", "level_category": LevelCategory.O_LEVEL, "is_core": False},
            {"name": "Christian Religious Education", "code": "CRE", "level_category": LevelCategory.O_LEVEL, "is_core": False},
            {"name": "Islamic Religious Education", "code": "IRE", "level_category": LevelCategory.O_LEVEL, "is_core": False},
            {"name": "Agriculture", "code": "AGR", "level_category": LevelCategory.O_LEVEL, "is_core": False},
            {"name": "Computer Studies", "code": "CST", "level_category": LevelCategory.O_LEVEL, "is_core": False},
            {"name": "Art and Design", "code": "ART", "level_category": LevelCategory.O_LEVEL, "is_core": False},
            # A-Level
            {"name": "General Paper", "code": "GP", "level_category": LevelCategory.A_LEVEL, "is_core": True},
            {"name": "Subsidiary Mathematics", "code": "SM", "level_category": LevelCategory.A_LEVEL, "is_core": True},
            {"name": "Subsidiary ICT", "code": "SICT", "level_category": LevelCategory.A_LEVEL, "is_core": True},
            {"name": "Mathematics", "code": "MAT", "level_category": LevelCategory.A_LEVEL, "is_core": False},
            {"name": "Physics", "code": "PHY", "level_category": LevelCategory.A_LEVEL, "is_core": False},
            {"name": "Chemistry", "code": "CHM", "level_category": LevelCategory.A_LEVEL, "is_core": False},
            {"name": "Biology", "code": "BIO", "level_category": LevelCategory.A_LEVEL, "is_core": False},
            {"name": "Economics", "code": "ECO", "level_category": LevelCategory.A_LEVEL, "is_core": False},
            {"name": "Geography", "code": "GEO", "level_category": LevelCategory.A_LEVEL, "is_core": False},
            {"name": "History", "code": "HIS", "level_category": LevelCategory.A_LEVEL, "is_core": False},
            {"name": "Literature in English", "code": "LIT", "level_category": LevelCategory.A_LEVEL, "is_core": False},
            {"name": "Entrepreneurship", "code": "ENT", "level_category": LevelCategory.A_LEVEL, "is_core": False},
            {"name": "Art", "code": "ART", "level_category": LevelCategory.A_LEVEL, "is_core": False},
        ]

        created = []
        for subj_data in default_subjects:
            existing = await self.get_by_code(
                db, tenant_id, subj_data["code"], level_category=subj_data["level_category"]
            )
            if not existing:
                # Check if subject with same name and level_category exists
                stmt = select(Subject).where(
                    Subject.tenant_id == tenant_id,
                    Subject.name == subj_data["name"],
                    Subject.level_category == subj_data["level_category"],
                )
                result = await db.execute(stmt)
                existing = result.scalar_one_or_none()
                if not existing:
                    subject = Subject(
                        tenant_id=tenant_id,
                        **subj_data,
                    )
                    db.add(subject)
                    created.append(subject)

        if created:
            await db.flush()
            for s in created:
                await db.refresh(s)

        return created