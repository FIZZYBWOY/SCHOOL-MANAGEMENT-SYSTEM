import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token, hash_password
from app.models.audit_log import AuditLog
from app.models.role import Role
from app.models.tenant import Tenant
from app.models.user import User


async def _seed_user(db: AsyncSession, role_name: str, slug_suffix: str):
    role_res = await db.execute(select(Role).where(Role.name == role_name))
    role = role_res.scalar_one_or_none()
    if role is None:
        role = Role(name=role_name, description=role_name)
        db.add(role)
        await db.flush()

    tenant = Tenant(
        name=f"School {slug_suffix}",
        slug=f"subj-{slug_suffix}-{uuid.uuid4().hex[:6]}",
        is_active=True,
    )
    db.add(tenant)
    await db.flush()

    user = User(
        tenant_id=tenant.id,
        role_id=role.id,
        email=f"{role_name}.{slug_suffix}.{uuid.uuid4().hex[:6]}@school.ug",
        password_hash=hash_password("StrongPass123!"),
        full_name=f"User {slug_suffix}",
        is_active=True,
    )
    db.add(user)
    await db.flush()

    token = create_access_token(
        subject=str(user.id),
        tenant_id=str(tenant.id),
        role=role.name,
    )
    return tenant, user, {"Authorization": f"Bearer {token}"}


class TestSubjectCRUD:
    @pytest.mark.asyncio
    async def test_create_list_get_update_delete_subject(
        self, client: AsyncClient, teacher_auth_headers: dict[str, str], db_session: AsyncSession
    ):
        payload = {
            "name": "Mathematics",
            "code": "MAT",
            "level_category": "o_level",
            "is_core": True,
        }
        create_res = await client.post("/api/v1/subjects", json=payload, headers=teacher_auth_headers)
        assert create_res.status_code == 201
        created = create_res.json()
        assert created["name"] == "Mathematics"
        assert created["code"] == "MAT"
        assert created["level_category"] == "o_level"
        assert created["is_core"] is True
        subject_id = created["id"]

        # List with filters
        list_res = await client.get(
            "/api/v1/subjects?level_category=o_level&is_core=true&search=Math",
            headers=teacher_auth_headers,
        )
        assert list_res.status_code == 200
        assert list_res.json()["total"] == 1
        assert list_res.json()["subjects"][0]["id"] == subject_id

        # Get by ID
        get_res = await client.get(f"/api/v1/subjects/{subject_id}", headers=teacher_auth_headers)
        assert get_res.status_code == 200
        assert get_res.json()["code"] == "MAT"

        # Update
        patch_res = await client.patch(
            f"/api/v1/subjects/{subject_id}",
            json={"name": "Pure Mathematics", "is_core": False},
            headers=teacher_auth_headers,
        )
        assert patch_res.status_code == 200
        assert patch_res.json()["name"] == "Pure Mathematics"
        assert patch_res.json()["is_core"] is False

        # Delete
        del_res = await client.delete(f"/api/v1/subjects/{subject_id}", headers=teacher_auth_headers)
        assert del_res.status_code == 204

        missing_res = await client.get(f"/api/v1/subjects/{subject_id}", headers=teacher_auth_headers)
        assert missing_res.status_code == 404

        # Audit logs created for create/update/delete
        logs = (await db_session.execute(select(AuditLog).where(AuditLog.resource_type == "subjects"))).scalars().all()
        assert {log.action for log in logs} >= {"create", "update", "delete"}

    @pytest.mark.asyncio
    async def test_duplicate_code_same_level_rejected_different_level_allowed(
        self, client: AsyncClient, teacher_auth_headers: dict[str, str]
    ):
        base = {"name": "Mathematics", "code": "MAT", "level_category": "o_level", "is_core": True}
        res1 = await client.post("/api/v1/subjects", json=base, headers=teacher_auth_headers)
        assert res1.status_code == 201

        dup = await client.post("/api/v1/subjects", json=base, headers=teacher_auth_headers)
        assert dup.status_code == 409

        other_level = {"name": "Mathematics", "code": "MAT", "level_category": "a_level", "is_core": False}
        res2 = await client.post("/api/v1/subjects", json=other_level, headers=teacher_auth_headers)
        assert res2.status_code == 201

    @pytest.mark.asyncio
    async def test_create_default_subjects_idempotent(
        self, client: AsyncClient, teacher_auth_headers: dict[str, str]
    ):
        res1 = await client.post("/api/v1/subjects/defaults", headers=teacher_auth_headers)
        assert res1.status_code == 201
        first_total = res1.json()["total"]
        assert first_total > 10

        # Calling again should not duplicate subjects
        res2 = await client.post("/api/v1/subjects/defaults", headers=teacher_auth_headers)
        assert res2.status_code == 201
        assert res2.json()["total"] == 0

        list_res = await client.get("/api/v1/subjects?limit=100", headers=teacher_auth_headers)
        assert list_res.json()["total"] == first_total


class TestSubjectIsolationAndRBAC:
    @pytest.mark.asyncio
    async def test_subjects_tenant_isolated(self, client: AsyncClient, db_session: AsyncSession):
        _, _, headers_a = await _seed_user(db_session, "teacher", "a")
        _, _, headers_b = await _seed_user(db_session, "teacher", "b")
        await db_session.commit()

        create_res = await client.post(
            "/api/v1/subjects",
            json={"name": "Biology", "code": "BIO", "level_category": "o_level", "is_core": True},
            headers=headers_a,
        )
        assert create_res.status_code == 201
        subj_id = create_res.json()["id"]

        list_b = await client.get("/api/v1/subjects", headers=headers_b)
        assert list_b.status_code == 200
        assert list_b.json()["total"] == 0

        get_b = await client.get(f"/api/v1/subjects/{subj_id}", headers=headers_b)
        assert get_b.status_code == 404

    @pytest.mark.asyncio
    async def test_parent_cannot_access_subject_management(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        _, _, parent_headers = await _seed_user(db_session, "parent", "rbac")
        await db_session.commit()

        res = await client.post(
            "/api/v1/subjects",
            json={"name": "Physics", "code": "PHY", "level_category": "o_level", "is_core": True},
            headers=parent_headers,
        )
        assert res.status_code == 403
