"""Platform administration endpoints — super_admin only.

These routes intentionally do NOT use ``get_current_tenant``: a super admin
operates across all school tenants. Every route is gated by
``require_super_admin``.
"""

from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.database import get_db
from app.core.rbac import require_super_admin
from app.core.security import hash_password
from app.models.role import Role
from app.models.student import Student
from app.models.tenant import Tenant
from app.models.user import User
from app.schemas.tenant import TenantOnboardRequest, TenantResponse, TenantUpdate
from app.schemas.user import AdminUserCreate, AdminUserUpdate, UserResponse

router = APIRouter(prefix="/admin", tags=["admin"])


# ----------------------------------------------------------------------
# Response helpers
# ----------------------------------------------------------------------

class RoleResponse(BaseModel):
    id: UUID
    name: str
    description: Optional[str] = None


class TenantAdminResponse(TenantResponse):
    user_count: int = 0
    student_count: int = 0


class UserAdminResponse(UserResponse):
    tenant_name: Optional[str] = None
    tenant_slug: Optional[str] = None


def _user_response(user: User, tenant: Optional[Tenant] = None) -> UserAdminResponse:
    return UserAdminResponse(
        id=user.id,
        tenant_id=user.tenant_id,
        role_id=user.role_id,
        role_name=user.role.name if user.role else "",
        is_active=user.is_active,
        created_at=user.created_at,
        email=user.email,
        full_name=user.full_name,
        tenant_name=tenant.name if tenant else None,
        tenant_slug=tenant.slug if tenant else None,
    )


async def _get_role_by_name(db: AsyncSession, name: str) -> Role:
    stmt = select(Role).where(Role.name == name)
    role = (await db.execute(stmt)).scalar_one_or_none()
    if not role:
        raise HTTPException(status_code=400, detail=f"Unknown role: {name}")
    return role


# ----------------------------------------------------------------------
# Roles
# ----------------------------------------------------------------------

@router.get("/roles", response_model=list[RoleResponse])
async def list_roles(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_super_admin),
):
    """List all RBAC roles (for user-creation dropdowns)."""
    stmt = select(Role).order_by(Role.name)
    return list((await db.execute(stmt)).scalars().all())


# ----------------------------------------------------------------------
# Tenants / schools
# ----------------------------------------------------------------------

@router.get("/tenants", response_model=list[TenantAdminResponse])
async def list_tenants(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_super_admin),
):
    """List every onboarded school with user/student counts."""
    tenants = list(
        (await db.execute(select(Tenant).order_by(Tenant.created_at.desc()))).scalars().all()
    )
    if not tenants:
        return []

    tenant_ids = [t.id for t in tenants]
    user_counts = dict(
        (
            await db.execute(
                select(User.tenant_id, func.count())
                .where(User.tenant_id.in_(tenant_ids))
                .group_by(User.tenant_id)
            )
        ).all()
    )
    student_counts = dict(
        (
            await db.execute(
                select(Student.tenant_id, func.count())
                .where(Student.tenant_id.in_(tenant_ids))
                .group_by(Student.tenant_id)
            )
        ).all()
    )

    return [
        TenantAdminResponse(
            id=t.id,
            name=t.name,
            slug=t.slug,
            is_active=t.is_active,
            created_at=t.created_at,
            user_count=user_counts.get(t.id, 0),
            student_count=student_counts.get(t.id, 0),
        )
        for t in tenants
    ]


@router.post(
    "/tenants",
    response_model=TenantAdminResponse,
    status_code=status.HTTP_201_CREATED,
)
async def onboard_tenant(
    data: TenantOnboardRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_super_admin),
):
    """Onboard a new school, optionally creating its initial director user."""
    existing = (
        await db.execute(select(Tenant).where(Tenant.slug == data.slug))
    ).scalar_one_or_none()
    if existing:
        raise HTTPException(status_code=409, detail="A school with this slug already exists")

    tenant = Tenant(name=data.name, slug=data.slug, is_active=True)
    db.add(tenant)
    await db.flush()

    if data.admin_email:
        if not data.admin_password:
            raise HTTPException(
                status_code=422,
                detail="admin_password is required when admin_email is provided",
            )
        email_taken = (
            await db.execute(
                select(User).where(
                    User.tenant_id == tenant.id,
                    User.email == data.admin_email,
                )
            )
        ).scalar_one_or_none()
        if email_taken:
            raise HTTPException(status_code=409, detail="Admin email already in use")
        director_role = await _get_role_by_name(db, "director")
        db.add(
            User(
                tenant_id=tenant.id,
                role_id=director_role.id,
                email=data.admin_email,
                password_hash=hash_password(data.admin_password),
                full_name=data.admin_full_name or data.name,
                is_active=True,
            )
        )

    await db.commit()
    await db.refresh(tenant)
    return TenantAdminResponse(
        id=tenant.id,
        name=tenant.name,
        slug=tenant.slug,
        is_active=tenant.is_active,
        created_at=tenant.created_at,
        user_count=1 if data.admin_email else 0,
        student_count=0,
    )


@router.patch("/tenants/{tenant_id}", response_model=TenantResponse)
async def update_tenant(
    tenant_id: UUID,
    data: TenantUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_super_admin),
):
    """Update a school's name or active status."""
    tenant = (
        await db.execute(select(Tenant).where(Tenant.id == tenant_id))
    ).scalar_one_or_none()
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")

    if data.name is not None:
        tenant.name = data.name
    if data.is_active is not None:
        tenant.is_active = data.is_active

    await db.commit()
    await db.refresh(tenant)
    return tenant


# ----------------------------------------------------------------------
# Users
# ----------------------------------------------------------------------

@router.get("/users", response_model=list[UserAdminResponse])
async def list_users(
    tenant_id: Optional[UUID] = Query(None),
    role: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    is_active: Optional[bool] = Query(None),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_super_admin),
):
    """List users across all tenants with filters."""
    stmt = (
        select(User)
        .options(selectinload(User.role), selectinload(User.tenant))
        .order_by(User.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    if tenant_id:
        stmt = stmt.where(User.tenant_id == tenant_id)
    if role:
        stmt = stmt.join(Role, User.role_id == Role.id).where(Role.name == role)
    if search:
        like = f"%{search}%"
        stmt = stmt.where(
            or_(User.email.ilike(like), User.full_name.ilike(like))
        )
    if is_active is not None:
        stmt = stmt.where(User.is_active == is_active)

    users = list((await db.execute(stmt)).scalars().all())
    return [_user_response(u, u.tenant) for u in users]


@router.post(
    "/users",
    response_model=UserAdminResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_user(
    data: AdminUserCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_super_admin),
):
    """Create a user account in any tenant."""
    tenant = (
        await db.execute(select(Tenant).where(Tenant.id == data.tenant_id))
    ).scalar_one_or_none()
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")

    role = await _get_role_by_name(db, data.role)

    email_taken = (
        await db.execute(
            select(User).where(
                User.tenant_id == data.tenant_id,
                User.email == data.email,
            )
        )
    ).scalar_one_or_none()
    if email_taken:
        raise HTTPException(status_code=409, detail="Email already in use in this school")

    user = User(
        tenant_id=data.tenant_id,
        role_id=role.id,
        email=data.email,
        password_hash=hash_password(data.password),
        full_name=data.full_name,
        is_active=True,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    await db.refresh(user.role)
    return _user_response(user, tenant)


@router.patch("/users/{user_id}", response_model=UserAdminResponse)
async def update_user(
    user_id: UUID,
    data: AdminUserUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_super_admin),
):
    """Activate/deactivate a user or change their role/details."""
    user = (
        await db.execute(
            select(User)
            .options(selectinload(User.role), selectinload(User.tenant))
            .where(User.id == user_id)
        )
    ).scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    if data.email is not None:
        user.email = data.email
    if data.full_name is not None:
        user.full_name = data.full_name
    if data.is_active is not None:
        user.is_active = data.is_active
    if data.role is not None:
        role = await _get_role_by_name(db, data.role)
        user.role_id = role.id
        await db.refresh(user.role)

    await db.commit()
    await db.refresh(user)
    return _user_response(user, user.tenant)
