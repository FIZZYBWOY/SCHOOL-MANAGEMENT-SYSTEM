from collections.abc import Callable
from functools import wraps
from typing import Annotated

from fastapi import Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import get_current_user, get_current_tenant
from app.models.user import User
from app.models.tenant import Tenant


# Role hierarchy (higher number = more permissions)
ROLE_HIERARCHY = {
    "super_admin": 7,
    "director": 6,
    "headteacher": 5,
    "bursar": 4,
    "teacher": 3,
    "parent": 2,
    "student": 1,
}


class RoleChecker:
    """Dependency that checks if the current user has one of the required roles."""

    def __init__(self, allowed_roles: list[str]):
        self.allowed_roles = allowed_roles

    def __call__(
        self,
        current_user: Annotated[User, Depends(get_current_user)],
    ) -> User:
        user_role_level = ROLE_HIERARCHY.get(current_user.role.name, 0)
        required_level = min(ROLE_HIERARCHY.get(role, 0) for role in self.allowed_roles)

        if user_role_level < required_level:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Insufficient permissions. Required one of: {', '.join(self.allowed_roles)}",
            )

        return current_user


def require_roles(*roles: str) -> Callable:
    """
    Dependency factory that creates a role checker for the given roles.
    Usage: @router.get("/path", dependencies=[Depends(require_roles("director", "headteacher"))])
    """
    return RoleChecker(list(roles))


# Convenience dependencies for common role combinations
require_super_admin = require_roles("super_admin")
require_director_or_above = require_roles("super_admin", "director")
require_headteacher_or_above = require_roles("super_admin", "director", "headteacher")
require_bursar_or_above = require_roles("super_admin", "director", "headteacher", "bursar")
require_teacher_or_above = require_roles(
    "super_admin", "director", "headteacher", "bursar", "teacher"
)
require_parent_or_above = require_roles(
    "super_admin", "director", "headteacher", "bursar", "teacher", "parent"
)
require_any_authenticated = require_roles(
    "super_admin", "director", "headteacher", "bursar", "teacher", "parent", "student"
)


class TenantScopedQuery:
    """
    Helper class to ensure all database queries are scoped to the current tenant.
    Usage:
        async def get_students(db: AsyncSession, tenant: Tenant):
            query = TenantScopedQuery(Student, tenant).query(db)
    """

    def __init__(self, model, tenant: Tenant):
        self.model = model
        self.tenant = tenant

    def query(self, db: AsyncSession):
        from sqlalchemy import select
        return select(self.model).where(self.model.tenant_id == self.tenant.id)

    def filter(self, db: AsyncSession, *conditions):
        from sqlalchemy import select
        return select(self.model).where(
            self.model.tenant_id == self.tenant.id, *conditions
        )