import uuid
from datetime import date

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token, hash_password
from app.models.academic_year import AcademicYear
from app.models.assessment import Assessment, AssessmentType
from app.models.class_ import Class, LevelCategory
from app.models.grading_scheme import GradingScheme, GradingSchemeType
from app.models.mark import Mark
from app.models.role import Role
from app.models.student import BoardingStatus, Gender, Student, StudentStatus
from app.models.subject import Subject
from app.models.tenant import Tenant
from app.models.term import Term
from app.models.user import User


async def _seed_report_card_context(db: AsyncSession, suffix: str):
    role = (await db.execute(select(Role).where(Role.name == "teacher"))).scalar_one_or_none()
    if role is None:
        role = Role(name="teacher", description="Teacher")
        db.add(role)
        await db.flush()

    tenant = Tenant(
        name=f"Report School {suffix}",
        slug=f"rc-{suffix}-{uuid.uuid4().hex[:6]}",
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
        name="Senior 5",
        level_category=LevelCategory.A_LEVEL,
        stream="Science",
    )
    db.add(cls)
    await db.flush()

    s1 = Student(
        tenant_id=tenant.id,
        admission_number=f"RC-{suffix}-001",
        first_name="Sarah",
        last_name="Namukasa",
        gender=Gender.FEMALE,
        date_of_birth=date(2009, 3, 15),
        boarding_status=BoardingStatus.BOARDING,
        class_id=cls.id,
        status=StudentStatus.ACTIVE,
    )
    s2 = Student(
        tenant_id=tenant.id,
        admission_number=f"RC-{suffix}-002",
        first_name="David",
        last_name="Kato",
        gender=Gender.MALE,
        date_of_birth=date(2009, 6, 10),
        boarding_status=BoardingStatus.DAY,
        class_id=cls.id,
        status=StudentStatus.ACTIVE,
    )
    db.add_all([s1, s2])
    await db.flush()

    subj_math = Subject(
        tenant_id=tenant.id,
        name="Mathematics",
        code="MAT",
        level_category=LevelCategory.A_LEVEL,
        is_core=False,
    )
    subj_phy = Subject(
        tenant_id=tenant.id,
        name="Physics",
        code="PHY",
        level_category=LevelCategory.A_LEVEL,
        is_core=False,
    )
    db.add_all([subj_math, subj_phy])
    await db.flush()

    cat_type = AssessmentType(
        tenant_id=tenant.id,
        name="Continuous Assessment",
        code="CAT1",
        weight=40,
        is_exam=False,
    )
    exam_type = AssessmentType(
        tenant_id=tenant.id,
        name="End Term Exam",
        code="ENDTERM",
        weight=60,
        is_exam=True,
    )
    db.add_all([cat_type, exam_type])
    await db.flush()

    math_cat = Assessment(
        tenant_id=tenant.id,
        academic_year_id=year.id,
        term_id=term.id,
        class_id=cls.id,
        subject_id=subj_math.id,
        assessment_type_id=cat_type.id,
        name="Math CAT",
        max_marks=100,
        assessment_date=date(2026, 3, 15),
    )
    math_exam = Assessment(
        tenant_id=tenant.id,
        academic_year_id=year.id,
        term_id=term.id,
        class_id=cls.id,
        subject_id=subj_math.id,
        assessment_type_id=exam_type.id,
        name="Math End Term",
        max_marks=100,
        assessment_date=date(2026, 4, 20),
    )
    phy_cat = Assessment(
        tenant_id=tenant.id,
        academic_year_id=year.id,
        term_id=term.id,
        class_id=cls.id,
        subject_id=subj_phy.id,
        assessment_type_id=cat_type.id,
        name="Physics CAT",
        max_marks=100,
        assessment_date=date(2026, 3, 18),
    )
    phy_exam = Assessment(
        tenant_id=tenant.id,
        academic_year_id=year.id,
        term_id=term.id,
        class_id=cls.id,
        subject_id=subj_phy.id,
        assessment_type_id=exam_type.id,
        name="Physics End Term",
        max_marks=100,
        assessment_date=date(2026, 4, 22),
    )
    db.add_all([math_cat, math_exam, phy_cat, phy_exam])
    await db.flush()

    # s1 scores ~85% (A = 6 pts), s2 scores ~55% (D = 3 pts)
    db.add_all(
        [
            Mark(tenant_id=tenant.id, student_id=s1.id, assessment_id=math_cat.id, marks_obtained=80),
            Mark(tenant_id=tenant.id, student_id=s1.id, assessment_id=math_exam.id, marks_obtained=90),
            Mark(tenant_id=tenant.id, student_id=s1.id, assessment_id=phy_cat.id, marks_obtained=85),
            Mark(tenant_id=tenant.id, student_id=s1.id, assessment_id=phy_exam.id, marks_obtained=85),
            Mark(tenant_id=tenant.id, student_id=s2.id, assessment_id=math_cat.id, marks_obtained=50),
            Mark(tenant_id=tenant.id, student_id=s2.id, assessment_id=math_exam.id, marks_obtained=60),
            Mark(tenant_id=tenant.id, student_id=s2.id, assessment_id=phy_cat.id, marks_obtained=55),
            Mark(tenant_id=tenant.id, student_id=s2.id, assessment_id=phy_exam.id, marks_obtained=55),
        ]
    )
    await db.flush()

    scheme = GradingScheme(
        tenant_id=tenant.id,
        name="A-Level Default",
        scheme_type=GradingSchemeType.UNEB_A_LEVEL,
        level_category=LevelCategory.A_LEVEL,
        rules=GradingScheme.default_uneb_a_level_rules(),
        is_default=True,
    )
    db.add(scheme)
    await db.flush()

    token = create_access_token(subject=str(user.id), tenant_id=str(tenant.id), role=role.name)
    return tenant, year, term, s1, s2, scheme, {"Authorization": f"Bearer {token}"}


class TestReportCardGenerationAndVerification:
    @pytest.mark.asyncio
    async def test_generate_rank_publish_and_verify_report_cards(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        _, year, term, s1, s2, scheme, headers = await _seed_report_card_context(db_session, "gen")
        await db_session.commit()

        gen_res = await client.post(
            "/api/v1/report-cards/generate",
            json={
                "academic_year_id": str(year.id),
                "term_id": str(term.id),
                "student_ids": [str(s1.id), str(s2.id)],
                "grading_scheme_id": str(scheme.id),
                "class_teacher_comment": "Keep up the hard work.",
                "headteacher_comment": "Promising term.",
                "next_term_begins": "2026-05-25",
            },
            headers=headers,
        )
        assert gen_res.status_code == 201
        cards = gen_res.json()
        assert len(cards) == 2

        card_s1 = next(c for c in cards if c["student_id"] == str(s1.id))
        card_s2 = next(c for c in cards if c["student_id"] == str(s2.id))

        # Check subject breakdown (continuous 40% + exam 60%: Math = 80*0.4 + 90*0.6 = 86)
        assert len(card_s1["subjects"]) == 2
        assert card_s1["status"] == "generated"
        assert float(card_s1["mean_points"]) == 6.0
        assert card_s1["mean_grade"] == "A"
        assert float(card_s2["mean_points"]) == 3.0
        assert card_s2["mean_grade"] == "D"

        # Check ranking (s1 should be rank 1, s2 rank 2; total_students_in_class == 2)
        s1_detail = (await client.get(f"/api/v1/report-cards/{card_s1['id']}", headers=headers)).json()
        s2_detail = (await client.get(f"/api/v1/report-cards/{card_s2['id']}", headers=headers)).json()
        assert s1_detail["class_rank"] == 1
        assert s2_detail["class_rank"] == 2
        assert s2_detail["total_students_in_class"] == 2

        # Publish report cards
        pub_res = await client.post(
            "/api/v1/report-cards/publish",
            json={"report_card_ids": [card_s1["id"], card_s2["id"]]},
            headers=headers,
        )
        assert pub_res.status_code == 200
        assert pub_res.json()["published"] == 2

        # Public QR verification endpoint (no auth headers)
        verify_token = card_s1["verification_token"]
        assert verify_token
        assert card_s1["qr_code_data"] == f"verify:{verify_token}"

        verify_res = await client.get(f"/api/v1/report-cards/verify/{verify_token}")
        assert verify_res.status_code == 200
        vdata = verify_res.json()
        assert vdata["valid"] is True
        assert vdata["student_name"] == "Sarah Namukasa"
        assert vdata["academic_year"] == "2026"
        assert vdata["term"] == "Term 1"
        assert len(vdata["report_card_data"]["subjects"]) == 2

        # Invalid verification token returns 404
        bad_verify = await client.get("/api/v1/report-cards/verify/nonexistent-token")
        assert bad_verify.status_code == 404


class TestReportCardCRUDAndTenantIsolation:
    @pytest.mark.asyncio
    async def test_report_card_crud_and_tenant_isolation(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        _, year_a, term_a, s1_a, _, scheme_a, headers_a = await _seed_report_card_context(db_session, "ra")
        _, _, _, _, _, _, headers_b = await _seed_report_card_context(db_session, "rb")
        await db_session.commit()

        create_res = await client.post(
            "/api/v1/report-cards",
            json={
                "student_id": str(s1_a.id),
                "academic_year_id": str(year_a.id),
                "term_id": str(term_a.id),
                "grading_scheme_id": str(scheme_a.id),
                "class_teacher_comment": "Initial draft",
            },
            headers=headers_a,
        )
        assert create_res.status_code == 201
        rc_id = create_res.json()["id"]

        # List with status filter
        list_a = await client.get("/api/v1/report-cards?status=draft", headers=headers_a)
        assert list_a.status_code == 200
        assert list_a.json()["total"] == 1

        # Tenant B isolation
        list_b = await client.get("/api/v1/report-cards", headers=headers_b)
        assert list_b.status_code == 200
        assert list_b.json()["total"] == 0

        get_b = await client.get(f"/api/v1/report-cards/{rc_id}", headers=headers_b)
        assert get_b.status_code == 404

        # Update & delete by Tenant A
        patch_res = await client.patch(
            f"/api/v1/report-cards/{rc_id}",
            json={"headteacher_comment": "Approved"},
            headers=headers_a,
        )
        assert patch_res.status_code == 200
        assert patch_res.json()["headteacher_comment"] == "Approved"

        del_res = await client.delete(f"/api/v1/report-cards/{rc_id}", headers=headers_a)
        assert del_res.status_code == 204
