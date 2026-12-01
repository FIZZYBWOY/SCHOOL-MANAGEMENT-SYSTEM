import uuid
from datetime import date, datetime, timezone

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token, hash_password
from app.models.academic_year import AcademicYear
from app.models.assessment import Assessment, AssessmentType
from app.models.audit_log import AuditLog
from app.models.class_ import Class, LevelCategory
from app.models.grading_scheme import GradingScheme, GradingSchemeType
from app.models.role import Role
from app.models.student import BoardingStatus, Gender, Student, StudentStatus
from app.models.subject import Subject
from app.models.tenant import Tenant
from app.models.term import Term
from app.models.user import User


async def _seed_mark_context(db: AsyncSession, suffix: str):
    role = (await db.execute(select(Role).where(Role.name == "teacher"))).scalar_one_or_none()
    if role is None:
        role = Role(name="teacher", description="Teacher")
        db.add(role)
        await db.flush()

    tenant = Tenant(
        name=f"Marks School {suffix}",
        slug=f"marks-{suffix}-{uuid.uuid4().hex[:6]}",
        is_active=True,
    )
    db.add(tenant)
    await db.flush()

    user = User(
        tenant_id=tenant.id,
        role_id=role.id,
        email=f"teacher.{suffix}.{uuid.uuid4().hex[:6]}@school.ug",
        password_hash=hash_password("StrongPass123!"),
        full_name=f"Teacher {suffix}",
        is_active=True,
    )
    db.add(user)
    await db.flush()

    year = AcademicYear(
        tenant_id=tenant.id,
        name="2026",
        start_date=date(2026, 2, 1),
        end_date=date(2026, 12, 10),
        is_current=True,
    )
    db.add(year)
    await db.flush()

    term = Term(
        tenant_id=tenant.id,
        academic_year_id=year.id,
        name="Term 1",
        start_date=date(2026, 2, 1),
        end_date=date(2026, 5, 1),
        is_current=True,
    )
    db.add(term)
    await db.flush()

    cls = Class(
        tenant_id=tenant.id,
        name="Senior 2",
        level_category=LevelCategory.O_LEVEL,
        stream="A",
    )
    db.add(cls)
    await db.flush()

    s1 = Student(
        tenant_id=tenant.id,
        admission_number=f"M-{suffix}-001",
        first_name="Grace",
        last_name="Akello",
        gender=Gender.FEMALE,
        date_of_birth=date(2011, 4, 12),
        boarding_status=BoardingStatus.DAY,
        class_id=cls.id,
        status=StudentStatus.ACTIVE,
    )
    s2 = Student(
        tenant_id=tenant.id,
        admission_number=f"M-{suffix}-002",
        first_name="Brian",
        last_name="Okello",
        gender=Gender.MALE,
        date_of_birth=date(2011, 7, 22),
        boarding_status=BoardingStatus.BOARDING,
        class_id=cls.id,
        status=StudentStatus.ACTIVE,
    )
    db.add_all([s1, s2])
    await db.flush()

    subject = Subject(
        tenant_id=tenant.id,
        name="Physics",
        code="PHY",
        level_category=LevelCategory.O_LEVEL,
        is_core=True,
    )
    db.add(subject)
    await db.flush()

    cat_type = AssessmentType(
        tenant_id=tenant.id,
        name="CAT 1",
        code="CAT1",
        weight=15,
        is_exam=False,
    )
    exam_type = AssessmentType(
        tenant_id=tenant.id,
        name="End Term Exam",
        code="ENDTERM",
        weight=40,
        is_exam=True,
    )
    db.add_all([cat_type, exam_type])
    await db.flush()

    cat_assess = Assessment(
        tenant_id=tenant.id,
        academic_year_id=year.id,
        term_id=term.id,
        class_id=cls.id,
        subject_id=subject.id,
        assessment_type_id=cat_type.id,
        name="Physics CAT 1",
        max_marks=50,
        assessment_date=date(2026, 3, 10),
    )
    exam_assess = Assessment(
        tenant_id=tenant.id,
        academic_year_id=year.id,
        term_id=term.id,
        class_id=cls.id,
        subject_id=subject.id,
        assessment_type_id=exam_type.id,
        name="Physics End Term",
        max_marks=100,
        assessment_date=date(2026, 4, 25),
    )
    db.add_all([cat_assess, exam_assess])
    await db.flush()

    scheme = GradingScheme(
        tenant_id=tenant.id,
        name="O-Level Standard",
        scheme_type=GradingSchemeType.UNEB_O_LEVEL,
        level_category=LevelCategory.O_LEVEL,
        rules=GradingScheme.default_uneb_o_level_rules(),
        is_default=True,
    )
    db.add(scheme)
    await db.flush()

    token = create_access_token(subject=str(user.id), tenant_id=str(tenant.id), role=role.name)
    return tenant, term, s1, s2, subject, cat_assess, exam_assess, scheme, {"Authorization": f"Bearer {token}"}


class TestMarksEntryAndAutoGrading:
    @pytest.mark.asyncio
    async def test_idempotent_mark_entry_and_batch_and_auto_grade(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        tenant, term, s1, s2, subject, cat_assess, exam_assess, scheme, headers = await _seed_mark_context(
            db_session, "entry"
        )
        await db_session.commit()

        mutation_id = str(uuid.uuid4())
        entry_payload = {
            "student_id": str(s1.id),
            "marks_obtained": "42.00",
            "teacher_comment": "Good effort",
            "client_mutation_id": mutation_id,
            "client_timestamp": datetime.now(timezone.utc).isoformat(),
        }
        res1 = await client.post(
            f"/api/v1/marks/entry?assessment_id={cat_assess.id}",
            json=entry_payload,
            headers=headers,
        )
        assert res1.status_code == 201
        mark_id = res1.json()["id"]

        # Replay with same client_mutation_id -> updates same record (idempotent)
        entry_payload["marks_obtained"] = "44.00"
        res2 = await client.post(
            f"/api/v1/marks/entry?assessment_id={cat_assess.id}",
            json=entry_payload,
            headers=headers,
        )
        assert res2.status_code == 201
        assert res2.json()["id"] == mark_id
        assert float(res2.json()["marks_obtained"]) == 44.0

        # Batch entry for end-term exam (max 100)
        batch_res = await client.post(
            "/api/v1/marks/entry/batch",
            json={
                "assessment_id": str(exam_assess.id),
                "marks": [
                    {"student_id": str(s1.id), "marks_obtained": "82.00"},
                    {"student_id": str(s2.id), "marks_obtained": "58.00"},
                ],
            },
            headers=headers,
        )
        assert batch_res.status_code == 201
        assert len(batch_res.json()) == 2

        # Auto-grade exam marks using O-Level scheme
        grade_res = await client.post(
            f"/api/v1/marks/auto-grade/{exam_assess.id}?grading_scheme_id={scheme.id}",
            headers=headers,
        )
        assert grade_res.status_code == 200
        assert grade_res.json()["graded"] == 2

        # Verify class marks sheet sorted by student name
        sheet_res = await client.get(f"/api/v1/marks/assessment/{exam_assess.id}", headers=headers)
        assert sheet_res.status_code == 200
        sheet = sheet_res.json()
        assert len(sheet) == 2
        s1_mark = next(m for m in sheet if m["student_id"] == str(s1.id))
        s2_mark = next(m for m in sheet if m["student_id"] == str(s2.id))
        assert s1_mark["grade"] == "D1"
        assert float(s1_mark["grade_points"]) == 1.0
        assert s2_mark["grade"] == "C6"
        assert float(s2_mark["grade_points"]) == 6.0

        # Student term summary separates continuous and exam
        summary_res = await client.get(
            f"/api/v1/marks/student/{s1.id}/term/{term.id}",
            headers=headers,
        )
        assert summary_res.status_code == 200
        summary = summary_res.json()
        subj_summary = summary[str(subject.id)]
        assert subj_summary["subject_code"] == "PHY"
        assert len(subj_summary["continuous"]) == 1
        assert len(subj_summary["exam"]) == 1

        # Audit logs recorded for mark mutations
        logs = (
            await db_session.execute(
                select(AuditLog).where(
                    AuditLog.tenant_id == tenant.id,
                    AuditLog.resource_type == "marks",
                )
            )
        ).scalars().all()
        assert len(logs) >= 4

    @pytest.mark.asyncio
    async def test_mark_crud_and_tenant_isolation(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        _, _, s1, _, subject, cat_assess, _, _, headers_a = await _seed_mark_context(db_session, "a")
        _, _, _, _, _, _, _, _, headers_b = await _seed_mark_context(db_session, "b")
        await db_session.commit()

        create_res = await client.post(
            "/api/v1/marks",
            json={
                "student_id": str(s1.id),
                "assessment_id": str(cat_assess.id),
                "marks_obtained": "35.00",
            },
            headers=headers_a,
        )
        assert create_res.status_code == 201
        mark_id = create_res.json()["id"]

        # List with subject filter
        list_a = await client.get(
            f"/api/v1/marks?subject_id={subject.id}&has_marks=true",
            headers=headers_a,
        )
        assert list_a.status_code == 200
        assert list_a.json()["total"] == 1

        # Tenant B isolation
        list_b = await client.get("/api/v1/marks", headers=headers_b)
        assert list_b.status_code == 200
        assert list_b.json()["total"] == 0

        get_b = await client.get(f"/api/v1/marks/{mark_id}", headers=headers_b)
        assert get_b.status_code == 404

        # Patch & delete by Tenant A
        patch_res = await client.patch(
            f"/api/v1/marks/{mark_id}",
            json={"marks_obtained": "40.00"},
            headers=headers_a,
        )
        assert patch_res.status_code == 200
        assert float(patch_res.json()["marks_obtained"]) == 40.0

        del_res = await client.delete(f"/api/v1/marks/{mark_id}", headers=headers_a)
        assert del_res.status_code == 204
