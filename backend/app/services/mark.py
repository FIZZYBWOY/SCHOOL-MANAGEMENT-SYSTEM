from typing import Optional
from uuid import UUID
from datetime import datetime
from decimal import Decimal
from sqlalchemy import select, func, and_, or_, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload, joinedload

from app.models.mark import Mark
from app.models.assessment import Assessment
from app.models.student import Student
from app.models.subject import Subject
from app.models.grading_scheme import GradingScheme, GradingSchemeType
from app.schemas.mark import MarkCreate, MarkUpdate, MarkEntryRequest, MarkEntryBatch, BulkMarkCreate
from app.services.audit import log_audit
from app.services.base import TenantScopedService
from app.services.grading_scheme import GradingSchemeService


class MarkService(TenantScopedService[Mark]):
    def __init__(self):
        super().__init__(Mark)
        self.grading_service = GradingSchemeService()

    async def get_by_tenant(
        self,
        db: AsyncSession,
        tenant_id: UUID,
        *,
        skip: int = 0,
        limit: int = 100,
        student_id: Optional[UUID] = None,
        assessment_id: Optional[UUID] = None,
        subject_id: Optional[UUID] = None,
        has_marks: Optional[bool] = None,
    ) -> tuple[list[Mark], int]:
        stmt = select(Mark).where(Mark.tenant_id == tenant_id)

        if student_id:
            stmt = stmt.where(Mark.student_id == student_id)
        if assessment_id:
            stmt = stmt.where(Mark.assessment_id == assessment_id)
        if subject_id:
            # Join with assessment to filter by subject
            stmt = stmt.join(Assessment).where(Assessment.subject_id == subject_id)
        if has_marks is not None:
            if has_marks:
                stmt = stmt.where(Mark.marks_obtained.is_not(None))
            else:
                stmt = stmt.where(Mark.marks_obtained.is_(None))

        count_stmt = select(func.count()).select_from(stmt.subquery())
        total = (await db.execute(count_stmt)).scalar_one()

        stmt = stmt.order_by(Mark.created_at.desc()).offset(skip).limit(limit)
        result = await db.execute(stmt)
        marks = result.scalars().all()

        return list(marks), total

    async def get_by_student_assessment(
        self, db: AsyncSession, tenant_id: UUID, student_id: UUID, assessment_id: UUID
    ) -> Optional[Mark]:
        stmt = select(Mark).where(
            Mark.tenant_id == tenant_id,
            Mark.student_id == student_id,
            Mark.assessment_id == assessment_id,
        )
        result = await db.execute(stmt)
        return result.scalar_one_or_none()

    async def get_student_marks_for_term(
        self, db: AsyncSession, tenant_id: UUID, student_id: UUID, term_id: UUID
    ) -> list[Mark]:
        stmt = (
            select(Mark)
            .join(Assessment)
            .options(
                joinedload(Mark.assessment).joinedload(Assessment.subject),
                joinedload(Mark.assessment).joinedload(Assessment.assessment_type),
            )
            .where(
                Mark.tenant_id == tenant_id,
                Mark.student_id == student_id,
                Assessment.term_id == term_id,
            )
            .order_by(Assessment.assessment_date)
        )
        result = await db.execute(stmt)
        return list(result.scalars().all())

    async def get_class_marks_for_assessment(
        self, db: AsyncSession, tenant_id: UUID, assessment_id: UUID
    ) -> list[Mark]:
        stmt = (
            select(Mark)
            .join(Student)
            .where(
                Mark.tenant_id == tenant_id,
                Mark.assessment_id == assessment_id,
            )
            .order_by(Student.last_name, Student.first_name)
        )
        result = await db.execute(stmt)
        return list(result.scalars().all())

    async def create_or_update_mark(
        self,
        db: AsyncSession,
        tenant_id: UUID,
        mark_data: MarkEntryRequest,
        actor_id: Optional[UUID] = None,
        ip_address: Optional[str] = None,
    ) -> Mark:
        """Create or update a mark (idempotent by client_mutation_id or student+assessment)"""
        # Check for existing mark by client_mutation_id first (for offline sync)
        if mark_data.client_mutation_id:
            stmt = select(Mark).where(
                Mark.tenant_id == tenant_id,
                Mark.client_mutation_id == mark_data.client_mutation_id,
            )
            result = await db.execute(stmt)
            existing = result.scalar_one_or_none()
            if existing:
                old_value = {
                    "marks_obtained": str(existing.marks_obtained) if existing.marks_obtained is not None else None,
                    "grade": existing.grade,
                }
                update_data = mark_data.model_dump(
                    exclude_unset=True,
                    exclude={"client_mutation_id", "client_timestamp", "assessment_id"},
                )
                for field, value in update_data.items():
                    setattr(existing, field, value)
                await db.flush()
                await db.refresh(existing)
                await log_audit(
                    db=db,
                    tenant_id=tenant_id,
                    actor_id=actor_id,
                    action="update",
                    resource_type="marks",
                    resource_id=existing.id,
                    old_value=old_value,
                    new_value={
                        "marks_obtained": str(existing.marks_obtained) if existing.marks_obtained is not None else None,
                        "grade": existing.grade,
                    },
                    ip_address=ip_address,
                )
                return existing

        # Check for existing mark by student+assessment
        stmt = select(Mark).where(
            Mark.tenant_id == tenant_id,
            Mark.student_id == mark_data.student_id,
            Mark.assessment_id == mark_data.assessment_id,
        )
        result = await db.execute(stmt)
        existing = result.scalar_one_or_none()

        if existing:
            old_value = {
                "marks_obtained": str(existing.marks_obtained) if existing.marks_obtained is not None else None,
                "grade": existing.grade,
            }
            update_data = mark_data.model_dump(
                exclude_unset=True,
                exclude={"client_mutation_id", "client_timestamp", "assessment_id"},
            )
            for field, value in update_data.items():
                setattr(existing, field, value)
            await db.flush()
            await db.refresh(existing)
            await log_audit(
                db=db,
                tenant_id=tenant_id,
                actor_id=actor_id,
                action="update",
                resource_type="marks",
                resource_id=existing.id,
                old_value=old_value,
                new_value={
                    "marks_obtained": str(existing.marks_obtained) if existing.marks_obtained is not None else None,
                    "grade": existing.grade,
                },
                ip_address=ip_address,
            )
            return existing

        # Create new
        create_payload = mark_data.model_dump(exclude_unset=True)
        mark = Mark(
            tenant_id=tenant_id,
            **create_payload,
        )
        db.add(mark)
        await db.flush()
        await db.refresh(mark)
        await log_audit(
            db=db,
            tenant_id=tenant_id,
            actor_id=actor_id,
            action="create",
            resource_type="marks",
            resource_id=mark.id,
            new_value={
                "student_id": str(mark.student_id),
                "assessment_id": str(mark.assessment_id),
                "marks_obtained": str(mark.marks_obtained) if mark.marks_obtained is not None else None,
                "grade": mark.grade,
            },
            ip_address=ip_address,
        )
        return mark

    async def bulk_create_or_update(
        self,
        db: AsyncSession,
        tenant_id: UUID,
        batch: MarkEntryBatch,
        actor_id: Optional[UUID] = None,
        ip_address: Optional[str] = None,
    ) -> list[Mark]:
        """Bulk create/update marks for an assessment"""
        results = []
        for mark_data in batch.marks:
            mark_data.assessment_id = batch.assessment_id
            mark = await self.create_or_update_mark(
                db, tenant_id, mark_data, actor_id=actor_id, ip_address=ip_address
            )
            results.append(mark)
        return results

    async def auto_grade_marks(
        self,
        db: AsyncSession,
        tenant_id: UUID,
        assessment_id: UUID,
        grading_scheme_id: UUID,
        actor_id: Optional[UUID] = None,
        ip_address: Optional[str] = None,
    ) -> int:
        """Auto-calculate grades for all marks in an assessment using grading scheme"""
        # Get assessment to find max_marks
        assessment = await db.get(Assessment, assessment_id)
        if not assessment or assessment.tenant_id != tenant_id:
            return 0

        # Get grading scheme
        scheme = await self.grading_service.get_by_id(db, tenant_id, grading_scheme_id)
        if not scheme:
            return 0

        # Get all marks for this assessment without grades
        stmt = select(Mark).where(
            Mark.tenant_id == tenant_id,
            Mark.assessment_id == assessment_id,
            Mark.marks_obtained.is_not(None),
            or_(Mark.grade.is_(None), Mark.grade == ""),
        )
        result = await db.execute(stmt)
        marks = result.scalars().all()

        count = 0
        for mark in marks:
            percentage = float(mark.marks_obtained) / float(assessment.max_marks) * 100
            grade, points, competency = await self.grading_service.calculate_grade(scheme, percentage)
            if grade:
                old_value = {"grade": mark.grade}
                mark.grade = grade
                mark.grade_points = Decimal(str(points)) if points is not None else None
                mark.competency_level = competency
                await log_audit(
                    db=db,
                    tenant_id=tenant_id,
                    actor_id=actor_id,
                    action="auto_grade",
                    resource_type="marks",
                    resource_id=mark.id,
                    old_value=old_value,
                    new_value={
                        "grade": mark.grade,
                        "grade_points": str(mark.grade_points) if mark.grade_points is not None else None,
                        "competency_level": mark.competency_level,
                    },
                    ip_address=ip_address,
                )
                count += 1

        await db.flush()
        return count

    async def get_student_assessment_summary(
        self, db: AsyncSession, tenant_id: UUID, student_id: UUID, term_id: UUID
    ) -> dict:
        """Get summary of marks for a student in a term"""
        marks = await self.get_student_marks_for_term(db, tenant_id, student_id, term_id)

        # Group by subject
        subject_marks = {}
        for mark in marks:
            assessment = mark.assessment
            subj_key = str(assessment.subject_id)
            if subj_key not in subject_marks:
                subject_marks[subj_key] = {
                    "subject_id": str(assessment.subject_id),
                    "subject_name": assessment.subject.name,
                    "subject_code": assessment.subject.code,
                    "continuous": [],
                    "exam": [],
                }

            entry = {
                "assessment_name": assessment.name,
                "marks": float(mark.marks_obtained) if mark.marks_obtained is not None else None,
                "max_marks": float(assessment.max_marks),
                "grade": mark.grade,
                "grade_points": float(mark.grade_points) if mark.grade_points is not None else None,
            }
            if assessment.assessment_type.is_exam:
                subject_marks[subj_key]["exam"].append(entry)
            else:
                subject_marks[subj_key]["continuous"].append(entry)

        return subject_marks