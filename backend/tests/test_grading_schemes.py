import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token, hash_password
from app.models.class_ import LevelCategory
from app.models.grading_scheme import GradingScheme, GradingSchemeType
from app.models.role import Role
from app.models.tenant import Tenant
from app.models.user import User
from app.services.grading_scheme import GradingSchemeService


async def _seed_teacher(db: AsyncSession, suffix: str):
    role = (await db.execute(select(Role).where(Role.name == "teacher"))).scalar_one_or_none()
    if role is None:
        role = Role(name="teacher", description="Teacher")
        db.add(role)
        await db.flush()

    tenant = Tenant(
        name=f"Grading School {suffix}",
        slug=f"gs-{suffix}-{uuid.uuid4().hex[:6]}",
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

    token = create_access_token(subject=str(user.id), tenant_id=str(tenant.id), role=role.name)
    return tenant, user, {"Authorization": f"Bearer {token}"}


class TestGradingSchemeCRUD:
    @pytest.mark.asyncio
    async def test_create_list_update_delete_grading_scheme(
        self, client: AsyncClient, teacher_auth_headers: dict[str, str]
    ):
        payload = {
            "name": "UNEB O-Level Custom",
            "scheme_type": "uneb_o_level",
            "level_category": "o_level",
            "rules": GradingScheme.default_uneb_o_level_rules(),
            "is_default": True,
            "is_active": True,
        }
        create_res = await client.post("/api/v1/grading-schemes", json=payload, headers=teacher_auth_headers)
        assert create_res.status_code == 201
        created = create_res.json()
        scheme_id = created["id"]
        assert created["is_default"] is True

        # Get default for level
        def_res = await client.get(
            "/api/v1/grading-schemes/default?level_category=o_level",
            headers=teacher_auth_headers,
        )
        assert def_res.status_code == 200
        assert def_res.json()["id"] == scheme_id

        # List with filters
        list_res = await client.get(
            "/api/v1/grading-schemes?scheme_type=uneb_o_level&level_category=o_level&is_active=true",
            headers=teacher_auth_headers,
        )
        assert list_res.status_code == 200
        assert list_res.json()["total"] == 1

        # Update
        patch_res = await client.patch(
            f"/api/v1/grading-schemes/{scheme_id}",
            json={"name": "UNEB O-Level Revised", "is_active": False},
            headers=teacher_auth_headers,
        )
        assert patch_res.status_code == 200
        assert patch_res.json()["name"] == "UNEB O-Level Revised"
        assert patch_res.json()["is_active"] is False

        # Delete
        del_res = await client.delete(f"/api/v1/grading-schemes/{scheme_id}", headers=teacher_auth_headers)
        assert del_res.status_code == 204

    @pytest.mark.asyncio
    async def test_create_defaults_and_set_default_switches_previous(
        self, client: AsyncClient, teacher_auth_headers: dict[str, str]
    ):
        defaults_res = await client.post("/api/v1/grading-schemes/defaults", headers=teacher_auth_headers)
        assert defaults_res.status_code == 201
        schemes = defaults_res.json()["grading_schemes"]
        assert len(schemes) == 5

        o_level_default = next(
            s for s in schemes if s["level_category"] == "o_level" and s["is_default"] is True
        )
        custom_o_level = next(
            s for s in schemes if s["scheme_type"] == "custom_percentage" and s["level_category"] == "o_level"
        )

        # Switch default for o_level to custom_percentage
        set_res = await client.post(
            f"/api/v1/grading-schemes/{custom_o_level['id']}/set-default",
            headers=teacher_auth_headers,
        )
        assert set_res.status_code == 200
        assert set_res.json()["is_default"] is True

        old_res = await client.get(
            f"/api/v1/grading-schemes/{o_level_default['id']}",
            headers=teacher_auth_headers,
        )
        assert old_res.status_code == 200
        assert old_res.json()["is_default"] is False

        current_def = await client.get(
            "/api/v1/grading-schemes/default?level_category=o_level",
            headers=teacher_auth_headers,
        )
        assert current_def.status_code == 200
        assert current_def.json()["id"] == custom_o_level["id"]


class TestGradingCalculation:
    @pytest.mark.asyncio
    async def test_calculate_grade_for_all_supported_schemes(self):
        service = GradingSchemeService()

        # UNEB CBC
        cbc = GradingScheme(
            tenant_id=uuid.uuid4(),
            name="CBC",
            scheme_type=GradingSchemeType.UNEB_CBC,
            level_category=LevelCategory.CBC,
            rules=GradingScheme.default_uneb_cbc_rules(),
        )
        grade, points, comp = await service.calculate_grade(cbc, 85)
        assert grade == "1"
        assert points is None
        assert comp == "Exceeds Expectation"

        grade, _, comp = await service.calculate_grade(cbc, 35)
        assert grade == "3"
        assert comp == "Approaching Expectation"

        # UNEB O-Level (including fractional boundary rounding)
        o_level = GradingScheme(
            tenant_id=uuid.uuid4(),
            name="O-Level",
            scheme_type=GradingSchemeType.UNEB_O_LEVEL,
            level_category=LevelCategory.O_LEVEL,
            rules=GradingScheme.default_uneb_o_level_rules(),
        )
        grade, points, comp = await service.calculate_grade(o_level, 79.6)
        assert grade == "D1"
        assert points == 1.0
        assert comp is None

        grade, points, _ = await service.calculate_grade(o_level, 38)
        assert grade == "F9"
        assert points == 9.0

        # UNEB A-Level
        a_level = GradingScheme(
            tenant_id=uuid.uuid4(),
            name="A-Level",
            scheme_type=GradingSchemeType.UNEB_A_LEVEL,
            level_category=LevelCategory.A_LEVEL,
            rules=GradingScheme.default_uneb_a_level_rules(),
        )
        grade, points, _ = await service.calculate_grade(a_level, 72)
        assert grade == "B"
        assert points == 5.0

        # Custom percentage
        custom = GradingScheme(
            tenant_id=uuid.uuid4(),
            name="Custom",
            scheme_type=GradingSchemeType.CUSTOM_PERCENTAGE,
            level_category=LevelCategory.O_LEVEL,
            rules=GradingScheme.default_custom_percentage_rules(),
        )
        grade, points, _ = await service.calculate_grade(custom, 92)
        assert grade == "A+"
        assert points == 4.0


class TestGradingSchemeTenantIsolation:
    @pytest.mark.asyncio
    async def test_grading_schemes_scoped_to_tenant(self, client: AsyncClient, db_session: AsyncSession):
        _, _, headers_a = await _seed_teacher(db_session, "a")
        _, _, headers_b = await _seed_teacher(db_session, "b")
        await db_session.commit()

        create_res = await client.post(
            "/api/v1/grading-schemes",
            json={
                "name": "School A Scheme",
                "scheme_type": "uneb_o_level",
                "level_category": "o_level",
                "rules": GradingScheme.default_uneb_o_level_rules(),
            },
            headers=headers_a,
        )
        assert create_res.status_code == 201
        scheme_id = create_res.json()["id"]

        list_b = await client.get("/api/v1/grading-schemes", headers=headers_b)
        assert list_b.status_code == 200
        assert list_b.json()["total"] == 0

        get_b = await client.get(f"/api/v1/grading-schemes/{scheme_id}", headers=headers_b)
        assert get_b.status_code == 404
