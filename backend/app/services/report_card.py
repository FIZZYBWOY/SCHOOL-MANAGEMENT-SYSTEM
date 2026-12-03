import logging
import secrets
from typing import Optional
from uuid import UUID
from datetime import date, datetime, timezone
from decimal import Decimal
from sqlalchemy import select, func, and_, or_, update, desc
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload, joinedload

from app.models.report_card import ReportCard, ReportCardSubject, ReportCardStatus
from app.models.student import Student
from app.models.subject import Subject
from app.models.assessment import Assessment
from app.models.mark import Mark
from app.models.grading_scheme import GradingScheme, GradingSchemeType
from app.models.academic_year import AcademicYear
from app.models.term import Term
from app.models.class_ import Class
from app.schemas.report_card import (
    ReportCardCreate, ReportCardUpdate, ReportCardGenerateRequest,
    ReportCardPublishRequest, ReportCardSubjectCreate
)
from app.services.base import TenantScopedService
from app.services.mark import MarkService
from app.services.grading_scheme import GradingSchemeService

logger = logging.getLogger(__name__)


class ReportCardSubjectService(TenantScopedService[ReportCardSubject]):
    def __init__(self):
        super().__init__(ReportCardSubject)


class ReportCardService(TenantScopedService[ReportCard]):
    def __init__(self):
        super().__init__(ReportCard)
        self.mark_service = MarkService()
        self.grading_service = GradingSchemeService()
        self.subject_service = ReportCardSubjectService()

    async def get_by_tenant(
        self,
        db: AsyncSession,
        tenant_id: UUID,
        *,
        skip: int = 0,
        limit: int = 100,
        student_id: Optional[UUID] = None,
        academic_year_id: Optional[UUID] = None,
        term_id: Optional[UUID] = None,
        status: Optional[ReportCardStatus] = None,
    ) -> tuple[list[ReportCard], int]:
        stmt = select(ReportCard).where(ReportCard.tenant_id == tenant_id)

        if student_id:
            stmt = stmt.where(ReportCard.student_id == student_id)
        if academic_year_id:
            stmt = stmt.where(ReportCard.academic_year_id == academic_year_id)
        if term_id:
            stmt = stmt.where(ReportCard.term_id == term_id)
        if status:
            stmt = stmt.where(ReportCard.status == status)

        count_stmt = select(func.count()).select_from(stmt.subquery())
        total = (await db.execute(count_stmt)).scalar_one()

        stmt = (
            stmt.options(selectinload(ReportCard.subjects))
            .order_by(desc(ReportCard.created_at))
            .offset(skip)
            .limit(limit)
        )
        result = await db.execute(stmt)
        report_cards = result.scalars().all()

        return list(report_cards), total

    async def get_with_details(
        self, db: AsyncSession, tenant_id: UUID, report_card_id: UUID
    ) -> Optional[ReportCard]:
        stmt = (
            select(ReportCard)
            .options(
                joinedload(ReportCard.student).joinedload(Student.class_),
                joinedload(ReportCard.academic_year),
                joinedload(ReportCard.term),
                joinedload(ReportCard.grading_scheme),
                selectinload(ReportCard.subjects).joinedload(ReportCardSubject.subject),
            )
            .where(ReportCard.tenant_id == tenant_id, ReportCard.id == report_card_id)
        )
        result = await db.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_verification_token(self, db: AsyncSession, token: str) -> Optional[ReportCard]:
        stmt = select(ReportCard).where(ReportCard.verification_token == token)
        result = await db.execute(stmt)
        return result.scalar_one_or_none()

    async def generate_report_cards(
        self, db: AsyncSession, tenant_id: UUID, request: ReportCardGenerateRequest
    ) -> list[ReportCard]:
        """Generate report cards for multiple students"""
        generated = []

        # Get grading scheme
        scheme = None
        if request.grading_scheme_id:
            scheme = await self.grading_service.get_by_id(db, tenant_id, request.grading_scheme_id)
        else:
            # Try to find default scheme for the class level
            # We'll get it from the first student's class
            if request.student_ids:
                stmt = select(Student).where(
                    Student.tenant_id == tenant_id,
                    Student.id.in_(request.student_ids),
                )
                result = await db.execute(stmt)
                students = result.scalars().all()
                if students and students[0].class_id:
                    stmt = select(Class).where(Class.id == students[0].class_id)
                    result = await db.execute(stmt)
                    class_ = result.scalar_one_or_none()
                    if class_:
                        scheme = await self.grading_service.get_default_for_level(db, tenant_id, class_.level_category)

        if not scheme:
            # Fallback to any active scheme
            stmt = select(GradingScheme).where(
                GradingScheme.tenant_id == tenant_id,
                GradingScheme.is_active == True,
            ).limit(1)
            result = await db.execute(stmt)
            scheme = result.scalar_one_or_none()

        for student_id in request.student_ids:
            student = await db.get(Student, student_id)
            if not student or student.tenant_id != tenant_id:
                continue

            # Check if report card already exists
            stmt = select(ReportCard).where(
                ReportCard.tenant_id == tenant_id,
                ReportCard.student_id == student_id,
                ReportCard.academic_year_id == request.academic_year_id,
                ReportCard.term_id == request.term_id,
            )
            result = await db.execute(stmt)
            existing = result.scalar_one_or_none()

            if existing:
                # Update existing report card
                report_card = existing
                report_card.grading_scheme_id = scheme.id if scheme else None
                report_card.class_teacher_comment = request.class_teacher_comment
                report_card.headteacher_comment = request.headteacher_comment
                report_card.next_term_begins = request.next_term_begins
                report_card.school_reopens = request.school_reopens
                report_card.status = ReportCardStatus.GENERATED
                report_card.generated_at = datetime.now(timezone.utc)
            else:
                report_card = ReportCard(
                    tenant_id=tenant_id,
                    student_id=student_id,
                    academic_year_id=request.academic_year_id,
                    term_id=request.term_id,
                    grading_scheme_id=scheme.id if scheme else None,
                    class_teacher_comment=request.class_teacher_comment,
                    headteacher_comment=request.headteacher_comment,
                    next_term_begins=request.next_term_begins,
                    school_reopens=request.school_reopens,
                    status=ReportCardStatus.GENERATED,
                    generated_at=datetime.now(timezone.utc),
                )
                db.add(report_card)

            await db.flush()
            await db.refresh(report_card)

            # Generate subject breakdown
            await self._generate_subject_breakdown(db, report_card, scheme)
            await db.flush()

            # Calculate mean grade and points before ranking
            subj_res = await db.execute(
                select(ReportCardSubject).where(ReportCardSubject.report_card_id == report_card.id)
            )
            rc_subjects = list(subj_res.scalars().all())
            if rc_subjects:
                pts = [float(s.grade_points) for s in rc_subjects if s.grade_points is not None]
                if pts:
                    report_card.mean_points = Decimal(str(round(sum(pts) / len(pts), 2)))
                grades = [s.grade for s in rc_subjects if s.grade]
                if grades:
                    report_card.mean_grade = grades[0]
            await db.flush()

            # Calculate ranks
            await self._calculate_ranks(db, report_card)

            # Generate verification token
            report_card.verification_token = secrets.token_urlsafe(32)
            report_card.qr_code_data = f"verify:{report_card.verification_token}"

            await db.flush()
            detailed = await self.get_with_details(db, tenant_id, report_card.id)
            generated.append(detailed or report_card)

        await db.flush()
        return generated

    async def _generate_subject_breakdown(
        self, db: AsyncSession, report_card: ReportCard, scheme: Optional[GradingScheme]
    ) -> None:
        """Generate subject breakdown for a report card"""
        # Get all marks for this student in this term
        marks = await self.mark_service.get_student_marks_for_term(
            db, report_card.tenant_id,
            report_card.student_id,
            report_card.term_id,
        )

        # Group by subject
        subject_data = {}
        for mark in marks:
            assessment = mark.assessment
            subject_id = assessment.subject_id
            if subject_id not in subject_data:
                subject_data[subject_id] = {
                    "subject_id": subject_id,
                    "continuous_marks": [],
                    "exam_marks": [],
                }

            percentage = float(mark.marks_obtained) / float(assessment.max_marks) * 100 if mark.marks_obtained else 0

            if assessment.assessment_type.is_exam:
                subject_data[subject_id]["exam_marks"].append(percentage)
            else:
                subject_data[subject_id]["continuous_marks"].append(percentage)

        # Create report card subjects
        for subject_id, data in subject_data.items():
            # Calculate weighted averages
            continuous_avg = sum(data["continuous_marks"]) / len(data["continuous_marks"]) if data["continuous_marks"] else 0
            exam_avg = sum(data["exam_marks"]) / len(data["exam_marks"]) if data["exam_marks"] else 0

            # Weight: continuous 40%, exam 60% (configurable later)
            total_marks = (continuous_avg * 0.4) + (exam_avg * 0.6)

            # Get grade from scheme
            grade = None
            grade_points = None
            competency_level = None
            if scheme:
                grade, points, competency = await self.grading_service.calculate_grade(scheme, total_marks)
                grade = grade
                grade_points = Decimal(str(points)) if points is not None else None
                competency_level = competency

            # Check if subject already exists in report card
            stmt = select(ReportCardSubject).where(
                ReportCardSubject.report_card_id == report_card.id,
                ReportCardSubject.subject_id == subject_id,
            )
            result = await db.execute(stmt)
            existing = result.scalar_one_or_none()

            subject_obj = await db.get(Subject, subject_id)

            if existing:
                existing.continuous_marks = Decimal(str(round(continuous_avg, 2))) if data["continuous_marks"] else None
                existing.exam_marks = Decimal(str(round(exam_avg, 2))) if data["exam_marks"] else None
                existing.total_marks = Decimal(str(round(total_marks, 2)))
                existing.grade = grade
                existing.grade_points = grade_points
                existing.competency_level = competency_level
            else:
                rc_subject = ReportCardSubject(
                    report_card_id=report_card.id,
                    subject_id=subject_id,
                    continuous_marks=Decimal(str(round(continuous_avg, 2))) if data["continuous_marks"] else None,
                    exam_marks=Decimal(str(round(exam_avg, 2))) if data["exam_marks"] else None,
                    total_marks=Decimal(str(round(total_marks, 2))),
                    grade=grade,
                    grade_points=grade_points,
                    competency_level=competency_level,
                )
                db.add(rc_subject)

    async def _calculate_ranks(self, db: AsyncSession, report_card: ReportCard) -> None:
        """Calculate class and stream ranks"""
        # Get student's class
        student = await db.get(Student, report_card.student_id)
        if not student or not student.class_id:
            return

        # Get all report cards for this class in this term
        stmt = (
            select(ReportCard)
            .join(Student)
            .where(
                ReportCard.tenant_id == report_card.tenant_id,
                ReportCard.academic_year_id == report_card.academic_year_id,
                ReportCard.term_id == report_card.term_id,
                Student.class_id == student.class_id,
                ReportCard.mean_points.is_not(None),
            )
            .order_by(desc(ReportCard.mean_points))
        )
        result = await db.execute(stmt)
        class_report_cards = result.scalars().all()

        # Assign class rank
        for idx, rc in enumerate(class_report_cards):
            if rc.id == report_card.id:
                report_card.class_rank = idx + 1
            rc.class_rank = idx + 1
            rc.total_students_in_class = len(class_report_cards)

        report_card.total_students_in_class = len(class_report_cards)

    async def publish_report_cards(
        self,
        db: AsyncSession,
        tenant_id: UUID,
        request: ReportCardPublishRequest,
        actor_id: Optional[UUID] = None,
        ip_address: Optional[str] = None,
    ) -> int:
        """Publish multiple report cards and notify guardians gracefully."""
        stmt = select(ReportCard).where(
            ReportCard.tenant_id == tenant_id,
            ReportCard.id.in_(request.report_card_ids),
        )
        result = await db.execute(stmt)
        report_cards = result.scalars().all()

        newly_published: list[ReportCard] = []
        for rc in report_cards:
            if rc.status != ReportCardStatus.PUBLISHED:
                rc.status = ReportCardStatus.PUBLISHED
                rc.published_at = datetime.now(timezone.utc)
                newly_published.append(rc)

        await db.flush()

        if newly_published:
            from app.services.notification import NotificationService

            notif_service = NotificationService()
            for rc in newly_published:
                try:
                    async with db.begin_nested():
                        await notif_service.notify_report_card_published(
                            db=db,
                            tenant_id=tenant_id,
                            report_card_id=rc.id,
                            actor_id=actor_id,
                            ip_address=ip_address,
                        )
                except Exception as exc:
                    logger.warning("Non-blocking report card notification failed: %s", exc)

        return len(newly_published)

    async def verify_report_card(self, db: AsyncSession, token: str) -> Optional[dict]:
        """Verify a report card by QR code token"""
        report_card = await self.get_by_verification_token(db, token)
        if not report_card:
            return None

        # Load full details
        report_card = await self.get_with_details(db, report_card.tenant_id, report_card.id)
        if not report_card:
            return None

        student = report_card.student
        academic_year = report_card.academic_year
        term = report_card.term

        return {
            "valid": True,
            "student_name": f"{student.first_name} {student.last_name}",
            "admission_number": student.admission_number,
            "academic_year": academic_year.name if academic_year else None,
            "term": term.name if term else None,
            "mean_grade": report_card.mean_grade,
            "mean_points": report_card.mean_points,
            "class_rank": report_card.class_rank,
            "verification_timestamp": datetime.now(timezone.utc),
            "report_card_data": {
                "subjects": [
                    {
                        "subject": s.subject.name if s.subject else None,
                        "continuous_marks": float(s.continuous_marks) if s.continuous_marks else None,
                        "exam_marks": float(s.exam_marks) if s.exam_marks else None,
                        "total_marks": float(s.total_marks) if s.total_marks else None,
                        "grade": s.grade,
                        "grade_points": float(s.grade_points) if s.grade_points else None,
                        "competency_level": s.competency_level,
                    }
                    for s in report_card.subjects
                ],
                "class_teacher_comment": report_card.class_teacher_comment,
                "headteacher_comment": report_card.headteacher_comment,
            }
        }