import uuid
from datetime import date

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token, hash_password
from app.models.academic_year import AcademicYear
from app.models.class_ import Class, LevelCategory
from app.models.role import Role
from app.models.subject import Subject
from app.models.tenant import Tenant
from app.models.term import Term
from app.models.user import User


async def _seed_academic_context(db: AsyncSession, suffix: str):
    role = (await db.execute(select(Role).where(Role.name == "teacher"))).scalar_one_or_none()
    if role is None:
        role = Role(name="teacher", description="Teacher")
        db.add(role)
        await db.flush()

    tenant = Tenant(
        name=f"Assess School {suffix}",
        slug=f"assess-{suffix}-{uuid.uuid4().hex[:6]}",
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
        name="Senior 1",
        level_category=LevelCategory.CBC,
        stream="East",
    )
    db.add(cls)
    await db.flush()

    subject = Subject(
        tenant_id=tenant.id,
        name="Mathematics",
        code="MAT",
        level_category=LevelCategory.CBC,
        is_core=True,
    )
    db.add(subject)
    await db.flush()

    token = create_access_token(subject=str(user.id), tenant_id=str(tenant.id), role=role.name)
    headers = {"Authorization": f"Bearer {token}"}
    return tenant, year, term, cls, subject, headers


class TestAssessmentTypes:
    @pytest.mark.asyncio
    async def test_assessment_type_crud_and_defaults(
        self, client: AsyncClient, teacher_auth_headers: dict[str, str]
    ):
        # Create custom type
        res = await client.post(
            "/api/v1/assessments/types",
            json={"name": "Project Work", "code": "PROJ", "weight": "10.00", "is_exam": False},
            headers=teacher_auth_headers,
        )
        assert res.status_code == 201
        type_id = res.json()["id"]

        # Duplicate code rejected
        dup = await client.post(
            "/api/v1/assessments/types",
            json={"name": "Another Project", "code": "PROJ", "weight": "10.00", "is_exam": False},
            headers=teacher_auth_headers,
        )
        assert dup.status_code == 409

        # Get & update
        get_res = await client.get(f"/api/v1/assessments/types/{type_id}", headers=teacher_auth_headers)
        assert get_res.status_code == 200
        assert get_res.json()["code"] == "PROJ"

        patch_res = await client.patch(
            f"/api/v1/assessments/types/{type_id}",
            json={"weight": "12.50"},
            headers=teacher_auth_headers,
        )
        assert patch_res.status_code == 200
        assert float(patch_res.json()["weight"]) == 12.5

        # Create defaults (idempotent)
        def_res = await client.post("/api/v1/assessments/types/defaults", headers=teacher_auth_headers)
        assert def_res.status_code == 201
        assert len(def_res.json()) == 5

        def_res_again = await client.post("/api/v1/assessments/types/defaults", headers=teacher_auth_headers)
        assert def_res_again.status_code == 201
        assert len(def_res_again.json()) == 0

        # Delete custom type
        del_res = await client.delete(f"/api/v1/assessments/types/{type_id}", headers=teacher_auth_headers)
        assert del_res.status_code == 204


class TestAssessments:
    @pytest.mark.asyncio
    async def test_assessment_crud_bulk_and_publish(self, client: AsyncClient, db_session: AsyncSession):
        _, year, term, cls, subject, headers = await _seed_academic_context(db_session, "main")
        await db_session.commit()

        # Create default types
        types_res = await client.post("/api/v1/assessments/types/defaults", headers=headers)
        assert types_res.status_code == 201
        cat1 = next(t for t in types_res.json() if t["code"] == "CAT1")
        endterm = next(t for t in types_res.json() if t["code"] == "ENDTERM")

        # Single create
        create_res = await client.post(
            "/api/v1/assessments",
            json={
                "academic_year_id": str(year.id),
                "term_id": str(term.id),
                "class_id": str(cls.id),
                "subject_id": str(subject.id),
                "assessment_type_id": cat1["id"],
                "name": "Term 1 CAT 1",
                "max_marks": "30.00",
                "assessment_date": "2026-03-01",
            },
            headers=headers,
        )
        assert create_res.status_code == 201
        assess_id = create_res.json()["id"]
        assert create_res.json()["is_published"] is False

        # Bulk create
        bulk_res = await client.post(
            "/api/v1/assessments/bulk",
            json={
                "assessments": [
                    {
                        "academic_year_id": str(year.id),
                        "term_id": str(term.id),
                        "class_id": str(cls.id),
                        "subject_id": str(subject.id),
                        "assessment_type_id": endterm["id"],
                        "name": "Term 1 Final Exam",
                        "max_marks": "100.00",
                        "assessment_date": "2026-04-20",
                    }
                ]
            },
            headers=headers,
        )
        assert bulk_res.status_code == 201
        bulk_id = bulk_res.json()[0]["id"]

        # List filtered
        list_res = await client.get(
            f"/api/v1/assessments?class_id={cls.id}&term_id={term.id}&is_published=false",
            headers=headers,
        )
        assert list_res.status_code == 200
        assert list_res.json()["total"] == 2

        # Publish both
        pub_res = await client.post(
            "/api/v1/assessments/publish",
            json={"assessment_ids": [assess_id, bulk_id]},
            headers=headers,
        )
        assert pub_res.status_code == 200
        assert pub_res.json()["published"] == 2

        # Republishing returns 0 newly published
        pub_again = await client.post(
            "/api/v1/assessments/publish",
            json={"assessment_ids": [assess_id, bulk_id]},
            headers=headers,
        )
        assert pub_again.json()["published"] == 0

        # Get details & update & delete
        get_res = await client.get(f"/api/v1/assessments/{assess_id}", headers=headers)
        assert get_res.status_code == 200
        assert get_res.json()["is_published"] is True

        patch_res = await client.patch(
            f"/api/v1/assessments/{assess_id}",
            json={"name": "Term 1 CAT 1 Updated"},
            headers=headers,
        )
        assert patch_res.status_code == 200
        assert patch_res.json()["name"] == "Term 1 CAT 1 Updated"

        del_res = await client.delete(f"/api/v1/assessments/{bulk_id}", headers=headers)
        assert del_res.status_code == 204

    @pytest.mark.asyncio
    async def test_assessments_tenant_isolated(self, client: AsyncClient, db_session: AsyncSession):
        _, year_a, term_a, cls_a, subj_a, headers_a = await _seed_academic_context(db_session, "ta")
        _, _, _, _, _, headers_b = await _seed_academic_context(db_session, "tb")
        await db_session.commit()

        types_res = await client.post("/api/v1/assessments/types/defaults", headers=headers_a)
        type_id = types_res.json()[0]["id"]

        create_res = await client.post(
            "/api/v1/assessments",
            json={
                "academic_year_id": str(year_a.id),
                "term_id": str(term_a.id),
                "class_id": str(cls_a.id),
                "subject_id": str(subj_a.id),
                "assessment_type_id": type_id,
                "name": "Tenant A Exam",
                "max_marks": "100.00",
                "assessment_date": "2026-04-15",
            },
            headers=headers_a,
        )
        assert create_res.status_code == 201
        assess_id = create_res.json()["id"]

        list_b = await client.get("/api/v1/assessments", headers=headers_b)
        assert list_b.status_code == 200
        assert list_b.json()["total"] == 0

        get_b = await client.get(f"/api/v1/assessments/{assess_id}", headers=headers_b)
        assert get_b.status_code == 404
