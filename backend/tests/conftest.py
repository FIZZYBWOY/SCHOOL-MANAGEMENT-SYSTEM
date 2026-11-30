import asyncio
import uuid
from collections.abc import AsyncGenerator
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
import pytest_asyncio
from fastapi import FastAPI
from fastapi.testclient import TestClient
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.core.database import Base, get_db
from app.core.security import hash_password
from app.main import app
from app.models.role import Role
from app.models.tenant import Tenant
from app.models.user import User


# Test database URL (uses in-memory SQLite for speed)
TEST_DATABASE_URL = "sqlite+aiosqlite:///:memory:"


@pytest.fixture(scope="session")
def event_loop():
    """Create an event loop for the test session."""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()


@pytest.fixture(scope="function")
async def test_engine():
    """Create a test database engine for each test."""
    engine = create_async_engine(
        TEST_DATABASE_URL,
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        echo=False,
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    await engine.dispose()


@pytest.fixture(scope="function")
async def db_session(test_engine) -> AsyncGenerator[AsyncSession, None]:
    """Create a new database session for each test."""
    async_session = sessionmaker(
        test_engine, class_=AsyncSession, expire_on_commit=False
    )
    async with async_session() as session:
        yield session
        await session.rollback()


@pytest.fixture(scope="function")
async def client(db_session: AsyncSession) -> AsyncGenerator[AsyncClient, None]:
    """Create a test client with overridden database dependency."""
    async def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac

    app.dependency_overrides.clear()


@pytest.fixture
async def test_tenant(db_session: AsyncSession) -> Tenant:
    """Create a test tenant."""
    tenant = Tenant(
        name="Test School",
        slug="test-school",
        is_active=True,
    )
    db_session.add(tenant)
    await db_session.commit()
    await db_session.refresh(tenant)
    return tenant


@pytest.fixture
async def test_roles(db_session: AsyncSession) -> dict[str, Role]:
    """Create test roles."""
    roles = {}
    for name, description in [
        ("super_admin", "System administrator"),
        ("director", "School director"),
        ("headteacher", "Headteacher"),
        ("bursar", "Bursar"),
        ("teacher", "Teacher"),
        ("parent", "Parent"),
        ("student", "Student"),
    ]:
        role = Role(name=name, description=description)
        db_session.add(role)
        roles[name] = role
    await db_session.commit()
    for role in roles.values():
        await db_session.refresh(role)
    return roles


@pytest.fixture
async def test_user(
    db_session: AsyncSession,
    test_tenant: Tenant,
    test_roles: dict[str, Role],
) -> User:
    """Create a test user with director role."""
    user = User(
        tenant_id=test_tenant.id,
        role_id=test_roles["director"].id,
        email="director@test.com",
        password_hash=hash_password("password123"),
        full_name="Test Director",
        is_active=True,
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    return user


@pytest.fixture
async def test_teacher(
    db_session: AsyncSession,
    test_tenant: Tenant,
    test_roles: dict[str, Role],
) -> User:
    """Create a test teacher user."""
    user = User(
        tenant_id=test_tenant.id,
        role_id=test_roles["teacher"].id,
        email="teacher@test.com",
        password_hash=hash_password("password123"),
        full_name="Test Teacher",
        is_active=True,
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    return user


@pytest.fixture
async def auth_headers(client: AsyncClient, test_user: User) -> dict[str, str]:
    """Get authentication headers for test user."""
    response = await client.post(
        "/api/v1/auth/login",
        json={"email": test_user.email, "password": "password123"},
    )
    assert response.status_code == 200
    data = response.json()
    return {"Authorization": f"Bearer {data['access_token']}"}


@pytest.fixture
async def teacher_auth_headers(client: AsyncClient, test_teacher: User) -> dict[str, str]:
    """Get authentication headers for test teacher."""
    response = await client.post(
        "/api/v1/auth/login",
        json={"email": test_teacher.email, "password": "password123"},
    )
    assert response.status_code == 200
    data = response.json()
    return {"Authorization": f"Bearer {data['access_token']}"}