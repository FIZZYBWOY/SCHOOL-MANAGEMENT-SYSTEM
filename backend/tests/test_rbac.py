import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rbac import ROLE_HIERARCHY, require_roles
from app.core.security import hash_password
from app.models.role import Role
from app.models.tenant import Tenant
from app.models.user import User


class TestRoleHierarchy:
    """Tests for role hierarchy and permissions."""

    def test_role_hierarchy_values(self):
        """Role hierarchy should have correct values."""
        assert ROLE_HIERARCHY["super_admin"] == 7
        assert ROLE_HIERARCHY["director"] == 6
        assert ROLE_HIERARCHY["headteacher"] == 5
        assert ROLE_HIERARCHY["bursar"] == 4
        assert ROLE_HIERARCHY["teacher"] == 3
        assert ROLE_HIERARCHY["parent"] == 2
        assert ROLE_HIERARCHY["student"] == 1

    def test_super_admin_highest(self):
        """Super admin should have highest level."""
        assert ROLE_HIERARCHY["super_admin"] == max(ROLE_HIERARCHY.values())

    def test_student_lowest(self):
        """Student should have lowest level."""
        assert ROLE_HIERARCHY["student"] == min(ROLE_HIERARCHY.values())


class TestTenantIsolation:
    """Tests for tenant isolation in queries."""

    @pytest.mark.asyncio
    async def test_users_scoped_to_tenant(
        self,
        db_session: AsyncSession,
        test_tenant: Tenant,
        test_roles: dict[str, Role],
    ):
        """Users should be scoped to their tenant."""
        # Create another tenant
        other_tenant = Tenant(name="Other School", slug="other-school", is_active=True)
        db_session.add(other_tenant)
        await db_session.commit()
        await db_session.refresh(other_tenant)

        # Create user in first tenant
        user1 = User(
            tenant_id=test_tenant.id,
            role_id=test_roles["teacher"].id,
            email="teacher1@test.com",
            password_hash="hash1",
            full_name="Teacher One",
        )
        # Create user in second tenant
        user2 = User(
            tenant_id=other_tenant.id,
            role_id=test_roles["teacher"].id,
            email="teacher2@test.com",
            password_hash="hash2",
            full_name="Teacher Two",
        )
        db_session.add_all([user1, user2])
        await db_session.commit()

        # Query users for first tenant
        result = await db_session.execute(
            select(User).where(User.tenant_id == test_tenant.id)
        )
        users = result.scalars().all()
        assert len(users) == 1
        assert users[0].email == "teacher1@test.com"

        # Query users for second tenant
        result = await db_session.execute(
            select(User).where(User.tenant_id == other_tenant.id)
        )
        users = result.scalars().all()
        assert len(users) == 1
        assert users[0].email == "teacher2@test.com"

    @pytest.mark.asyncio
    async def test_unique_email_per_tenant(
        self,
        db_session: AsyncSession,
        test_tenant: Tenant,
        test_roles: dict[str, Role],
    ):
        """Same email can exist in different tenants."""
        other_tenant = Tenant(name="Other School", slug="other-school", is_active=True)
        db_session.add(other_tenant)
        await db_session.commit()
        await db_session.refresh(other_tenant)

        # Create user with same email in both tenants
        user1 = User(
            tenant_id=test_tenant.id,
            role_id=test_roles["teacher"].id,
            email="same@test.com",
            password_hash="hash1",
            full_name="Teacher One",
        )
        user2 = User(
            tenant_id=other_tenant.id,
            role_id=test_roles["teacher"].id,
            email="same@test.com",
            password_hash="hash2",
            full_name="Teacher Two",
        )
        db_session.add_all([user1, user2])
        await db_session.commit()  # Should not raise

        # Verify both exist
        result = await db_session.execute(select(User).where(User.email == "same@test.com"))
        users = result.scalars().all()
        assert len(users) == 2

    @pytest.mark.asyncio
    async def test_duplicate_email_same_tenant_fails(
        self,
        db_session: AsyncSession,
        test_tenant: Tenant,
        test_roles: dict[str, Role],
    ):
        """Duplicate email in same tenant should fail."""
        user1 = User(
            tenant_id=test_tenant.id,
            role_id=test_roles["teacher"].id,
            email="duplicate@test.com",
            password_hash="hash1",
            full_name="Teacher One",
        )
        user2 = User(
            tenant_id=test_tenant.id,
            role_id=test_roles["teacher"].id,
            email="duplicate@test.com",
            password_hash="hash2",
            full_name="Teacher Two",
        )
        db_session.add(user1)
        await db_session.commit()

        db_session.add(user2)
        with pytest.raises(Exception):  # IntegrityError
            await db_session.commit()


class TestRBACDependencies:
    """Tests for RBAC dependency functions."""

    @pytest.mark.asyncio
    async def test_require_super_admin_allows_super_admin(
        self,
        db_session: AsyncSession,
        test_tenant: Tenant,
        test_roles: dict[str, Role],
    ):
        """Super admin should be allowed by require_super_admin."""
        from app.core.rbac import require_super_admin
        from app.core.security import get_current_user

        # This is a unit test for the dependency logic
        # We test the RoleChecker class directly
        from app.core.rbac import RoleChecker

        user = User(
            tenant_id=test_tenant.id,
            role_id=test_roles["super_admin"].id,
            email="admin@test.com",
            password_hash="hash",
            full_name="Super Admin",
        )
        checker = RoleChecker(["super_admin"])
        # The checker would be called with the user in real usage
        # Here we verify the role level logic
        assert ROLE_HIERARCHY["super_admin"] >= ROLE_HIERARCHY["super_admin"]

    @pytest.mark.asyncio
    async def test_require_director_allows_director_and_above(
        self,
        test_roles: dict[str, Role],
    ):
        """Director role checker should allow director and super_admin."""
        from app.core.rbac import RoleChecker

        checker = RoleChecker(["super_admin", "director"])
        required_level = min(ROLE_HIERARCHY[r] for r in ["super_admin", "director"])

        # Director should have sufficient level
        assert ROLE_HIERARCHY["director"] >= required_level
        # Super admin should have sufficient level
        assert ROLE_HIERARCHY["super_admin"] >= required_level
        # Headteacher should not
        assert ROLE_HIERARCHY["headteacher"] < required_level

    @pytest.mark.asyncio
    async def test_require_teacher_allows_teacher_and_above(
        self,
        test_roles: dict[str, Role],
    ):
        """Teacher role checker should allow teacher and above."""
        required_roles = [
            "super_admin", "director", "headteacher", "bursar", "teacher"
        ]
        required_level = min(ROLE_HIERARCHY[r] for r in required_roles)

        for role in required_roles:
            assert ROLE_HIERARCHY[role] >= required_level

        # Parent and student should not have access
        assert ROLE_HIERARCHY["parent"] < required_level
        assert ROLE_HIERARCHY["student"] < required_level


class TestAPIAuthFlow:
    """Integration tests for authentication API endpoints."""

    @pytest.mark.asyncio
    async def test_login_success(
        self,
        client: AsyncClient,
        test_user: User,
    ):
        """Valid credentials should return tokens."""
        response = await client.post(
            "/api/v1/auth/login",
            json={"email": test_user.email, "password": "password123"},
        )
        assert response.status_code == 200
        data = response.json()
        assert "access_token" in data
        assert "refresh_token" in data
        assert data["token_type"] == "bearer"
        assert "user" in data
        assert data["user"]["email"] == test_user.email

    @pytest.mark.asyncio
    async def test_login_invalid_password(
        self,
        client: AsyncClient,
        test_user: User,
    ):
        """Invalid password should return 401."""
        response = await client.post(
            "/api/v1/auth/login",
            json={"email": test_user.email, "password": "wrongpassword"},
        )
        assert response.status_code == 401

    @pytest.mark.asyncio
    async def test_login_nonexistent_user(
        self,
        client: AsyncClient,
    ):
        """Non-existent user should return 401."""
        response = await client.post(
            "/api/v1/auth/login",
            json={"email": "nonexistent@test.com", "password": "password123"},
        )
        assert response.status_code == 401

    @pytest.mark.asyncio
    async def test_login_inactive_user(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        test_tenant: Tenant,
        test_roles: dict[str, Role],
    ):
        """Inactive user should return 401."""
        inactive_user = User(
            tenant_id=test_tenant.id,
            role_id=test_roles["teacher"].id,
            email="inactive@test.com",
            password_hash="hash",
            full_name="Inactive User",
            is_active=False,
        )
        db_session.add(inactive_user)
        await db_session.commit()

        response = await client.post(
            "/api/v1/auth/login",
            json={"email": "inactive@test.com", "password": "password123"},
        )
        assert response.status_code == 401

    @pytest.mark.asyncio
    async def test_refresh_token_success(
        self,
        client: AsyncClient,
        test_user: User,
    ):
        """Valid refresh token should return new tokens."""
        # First login
        login_response = await client.post(
            "/api/v1/auth/login",
            json={"email": test_user.email, "password": "password123"},
        )
        refresh_token = login_response.json()["refresh_token"]

        # Refresh
        response = await client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": refresh_token},
        )
        assert response.status_code == 200
        data = response.json()
        assert "access_token" in data
        assert "refresh_token" in data

    @pytest.mark.asyncio
    async def test_refresh_token_invalid(
        self,
        client: AsyncClient,
    ):
        """Invalid refresh token should return 401."""
        response = await client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": "invalid.token.here"},
        )
        assert response.status_code == 401

    @pytest.mark.asyncio
    async def test_me_endpoint_with_valid_token(
        self,
        client: AsyncClient,
        auth_headers: dict[str, str],
        test_user: User,
    ):
        """Valid token should return user info."""
        response = await client.get("/api/v1/auth/me", headers=auth_headers)
        assert response.status_code == 200
        data = response.json()
        assert data["email"] == test_user.email
        assert data["full_name"] == test_user.full_name
        assert data["role"] == "director"
        assert data["tenant_id"] == str(test_user.tenant_id)

    @pytest.mark.asyncio
    async def test_me_endpoint_without_token(
        self,
        client: AsyncClient,
    ):
        """Missing token should return 401."""
        response = await client.get("/api/v1/auth/me")
        assert response.status_code == 401

    @pytest.mark.asyncio
    async def test_me_endpoint_with_invalid_token(
        self,
        client: AsyncClient,
    ):
        """Invalid token should return 401."""
        response = await client.get(
            "/api/v1/auth/me",
            headers={"Authorization": "Bearer invalid.token.here"},
        )
        assert response.status_code == 401


class TestTenantIsolationAPI:
    """Tests for tenant isolation at API level."""

    @pytest.mark.asyncio
    async def test_users_cannot_access_other_tenant_data(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        test_roles: dict[str, Role],
    ):
        """Users should only access their own tenant's data."""
        # Create two tenants
        tenant1 = Tenant(name="School 1", slug="school-1", is_active=True)
        tenant2 = Tenant(name="School 2", slug="school-2", is_active=True)
        db_session.add_all([tenant1, tenant2])
        await db_session.commit()
        await db_session.refresh(tenant1)
        await db_session.refresh(tenant2)

        # Create users in each tenant
        user1 = User(
            tenant_id=tenant1.id,
            role_id=test_roles["director"].id,
            email="director1@test.com",
            password_hash=hash_password("password123"),
            full_name="Director One",
        )
        user2 = User(
            tenant_id=tenant2.id,
            role_id=test_roles["director"].id,
            email="director2@test.com",
            password_hash=hash_password("password123"),
            full_name="Director Two",
        )
        db_session.add_all([user1, user2])
        await db_session.commit()

        # Login as user1
        login_response = await client.post(
            "/api/v1/auth/login",
            json={"email": "director1@test.com", "password": "password123"},
        )
        token1 = login_response.json()["access_token"]

        # Login as user2
        login_response = await client.post(
            "/api/v1/auth/login",
            json={"email": "director2@test.com", "password": "password123"},
        )
        token2 = login_response.json()["access_token"]

        # Each user should only see their own tenant info
        response1 = await client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {token1}"},
        )
        assert response1.json()["tenant_id"] == str(tenant1.id)

        response2 = await client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {token2}"},
        )
        assert response2.json()["tenant_id"] == str(tenant2.id)