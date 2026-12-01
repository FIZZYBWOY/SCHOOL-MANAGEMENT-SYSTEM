from typing import Optional
from uuid import UUID
from datetime import date
from decimal import Decimal
from sqlalchemy import select, func, and_, or_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload, joinedload

from app.models.assessment import Assessment, AssessmentType, AssessmentTypeEnum
from app.models.subject import Subject
from app.models.class_ import Class
from app.models.academic_year import AcademicYear
from app.models.term import Term
from app.schemas.assessment import (
    AssessmentTypeCreate, AssessmentTypeUpdate,
    AssessmentCreate, AssessmentUpdate, BulkAssessmentCreate, AssessmentPublishRequest
)
from app.services.base import TenantScopedService


class AssessmentTypeService(TenantScopedService[AssessmentType]):
    def __init__(self):
        super().__init__(AssessmentType)

    async def get_by_tenant(
        self,
        db: AsyncSession,
        tenant_id: UUID,
        *,
        skip: int = 0,
        limit: int = 100,
        is_active: Optional[bool] = None,
        search: Optional[str] = None,
    ) -> tuple[list[AssessmentType], int]:
        stmt = select(AssessmentType).where(AssessmentType.tenant_id == tenant_id)

        if is_active is not None:
            stmt = stmt.where(AssessmentType.is_active == is_active)
        if search:
            stmt = stmt.where(
                or_(
                    AssessmentType.name.ilike(f"%{search}%"),
                    AssessmentType.code.ilike(f"%{search}%"),
                )
            )

        count_stmt = select(func.count()).select_from(stmt.subquery())
        total = (await db.execute(count_stmt)).scalar_one()

        stmt = stmt.order_by(AssessmentType.weight.desc(), AssessmentType.name).offset(skip).limit(limit)
        result = await db.execute(stmt)
        types = result.scalars().all()

        return list(types), total

    async def get_by_code(self, db: AsyncSession, tenant_id: UUID, code: str) -> Optional[AssessmentType]:
        stmt = select(AssessmentType).where(
            AssessmentType.tenant_id == tenant_id,
            AssessmentType.code == code,
        )
        result = await db.execute(stmt)
        return result.scalar_one_or_none()

    async def create_default_types(self, db: AsyncSession, tenant_id: UUID) -> list[AssessmentType]:
        """Create default assessment types for a new tenant"""
        created = []
        for type_data in AssessmentType.default_types():
            existing = await self.get_by_code(db, tenant_id, type_data["code"])
            if not existing:
                assessment_type = AssessmentType(
                    tenant_id=tenant_id,
                    **type_data,
                )
                db.add(assessment_type)
                created.append(assessment_type)

        if created:
            await db.flush()
            for t in created:
                await db.refresh(t)

        return created


class AssessmentService(TenantScopedService[Assessment]):
    def __init__(self):
        super().__init__(Assessment)

    async def get_by_tenant(
        self,
        db: AsyncSession,
        tenant_id: UUID,
        *,
        skip: int = 0,
        limit: int = 100,
        academic_year_id: Optional[UUID] = None,
        term_id: Optional[UUID] = None,
        class_id: Optional[UUID] = None,
        subject_id: Optional[UUID] = None,
        assessment_type_id: Optional[UUID] = None,
        is_published: Optional[bool] = None,
        search: Optional[str] = None,
    ) -> tuple[list[Assessment], int]:
        stmt = select(Assessment).where(Assessment.tenant_id == tenant_id)

        if academic_year_id:
            stmt = stmt.where(Assessment.academic_year_id == academic_year_id)
        if term_id:
            stmt = stmt.where(Assessment.term_id == term_id)
        if class_id:
            stmt = stmt.where(Assessment.class_id == class_id)
        if subject_id:
            stmt = stmt.where(Assessment.subject_id == subject_id)
        if assessment_type_id:
            stmt = stmt.where(Assessment.assessment_type_id == assessment_type_id)
        if is_published is not None:
            stmt = stmt.where(Assessment.is_published == is_published)
        if search:
            stmt = stmt.where(Assessment.name.ilike(f"%{search}%"))

        count_stmt = select(func.count()).select_from(stmt.subquery())
        total = (await db.execute(count_stmt)).scalar_one()

        stmt = stmt.order_by(Assessment.assessment_date.desc(), Assessment.name).offset(skip).limit(limit)
        result = await db.execute(stmt)
        assessments = result.scalars().all()

        return list(assessments), total

    async def get_with_details(
        self, db: AsyncSession, tenant_id: UUID, assessment_id: UUID
    ) -> Optional[Assessment]:
        stmt = (
            select(Assessment)
            .options(
                joinedload(Assessment.academic_year),
                joinedload(Assessment.term),
                joinedload(Assessment.class_),
                joinedload(Assessment.subject),
                joinedload(Assessment.assessment_type),
            )
            .where(Assessment.tenant_id == tenant_id, Assessment.id == assessment_id)
        )
        result = await db.execute(stmt)
        return result.scalar_one_or_none()

    async def get_class_assessments(
        self, db: AsyncSession, tenant_id: UUID, class_id: UUID, term_id: Optional[UUID] = None
    ) -> list[Assessment]:
        stmt = select(Assessment).where(
            Assessment.tenant_id == tenant_id,
            Assessment.class_id == class_id,
        )
        if term_id:
            stmt = stmt.where(Assessment.term_id == term_id)
        stmt = stmt.order_by(Assessment.assessment_date)
        result = await db.execute(stmt)
        return list(result.scalars().all())

    async def publish_assessments(self, db: AsyncSession, tenant_id: UUID, assessment_ids: list[UUID]) -> int:
        """Publish multiple assessments"""
        stmt = select(Assessment).where(
            Assessment.tenant_id == tenant_id,
            Assessment.id.in_(assessment_ids),
        )
        result = await db.execute(stmt)
        assessments = result.scalars().all()

        count = 0
        for assessment in assessments:
            if not assessment.is_published:
                assessment.is_published = True
                count += 1

        await db.flush()
        return count

    async def create_bulk(self, db: AsyncSession, tenant_id: UUID, data: BulkAssessmentCreate) -> list[Assessment]:
        """Create multiple assessments at once"""
        created = []
        for assessment_data in data.assessments:
            assessment = Assessment(
                tenant_id=tenant_id,
                **assessment_data.model_dump(),
            )
            db.add(assessment)
            created.append(assessment)

        await db.flush()
        for a in created:
            await db.refresh(a)

        return created