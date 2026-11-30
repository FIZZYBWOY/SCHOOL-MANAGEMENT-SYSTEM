from typing import Any, Generic, TypeVar
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import Base
from app.services.audit import log_audit

ModelType = TypeVar("ModelType", bound=Base)


class TenantScopedService(Generic[ModelType]):
    """Base service for tenant-scoped CRUD operations with audit logging."""

    def __init__(self, model: type[ModelType]):
        self.model = model

    async def get_by_id(
        self,
        db: AsyncSession,
        tenant_id: UUID,
        id: UUID,
    ) -> ModelType | None:
        """Get a single record by ID scoped to tenant."""
        result = await db.execute(
            select(self.model).where(
                self.model.id == id,
                self.model.tenant_id == tenant_id,
            )
        )
        return result.scalar_one_or_none()

    async def list(
        self,
        db: AsyncSession,
        tenant_id: UUID,
        skip: int = 0,
        limit: int = 20,
    ) -> list[ModelType]:
        """List records scoped to tenant with pagination."""
        result = await db.execute(
            select(self.model)
            .where(self.model.tenant_id == tenant_id)
            .offset(skip)
            .limit(limit)
            .order_by(self.model.created_at.desc())
        )
        return list(result.scalars().all())

    async def count(self, db: AsyncSession, tenant_id: UUID) -> int:
        """Count records scoped to tenant."""
        from sqlalchemy import func
        result = await db.execute(
            select(func.count()).select_from(self.model).where(self.model.tenant_id == tenant_id)
        )
        return result.scalar_one()

    async def create(
        self,
        db: AsyncSession,
        tenant_id: UUID,
        actor_id: UUID | None,
        data: dict[str, Any],
        ip_address: str | None = None,
        resource_type: str | None = None,
    ) -> ModelType:
        """Create a new record with audit logging."""
        resource_type = resource_type or self.model.__tablename__
        obj = self.model(**data, tenant_id=tenant_id)
        db.add(obj)
        await db.flush()

        await log_audit(
            db=db,
            tenant_id=tenant_id,
            actor_id=actor_id,
            action="create",
            resource_type=resource_type,
            resource_id=obj.id,
            new_value=data,
            ip_address=ip_address,
        )
        return obj

    async def update(
        self,
        db: AsyncSession,
        tenant_id: UUID,
        actor_id: UUID | None,
        id: UUID,
        data: dict[str, Any],
        ip_address: str | None = None,
        resource_type: str | None = None,
    ) -> ModelType | None:
        """Update a record with audit logging."""
        resource_type = resource_type or self.model.__tablename__
        obj = await self.get_by_id(db, tenant_id, id)
        if not obj:
            return None

        old_value = {col.name: getattr(obj, col.name) for col in self.model.__table__.columns}

        for key, value in data.items():
            if hasattr(obj, key):
                setattr(obj, key, value)

        await db.flush()

        new_value = {col.name: getattr(obj, col.name) for col in self.model.__table__.columns}

        await log_audit(
            db=db,
            tenant_id=tenant_id,
            actor_id=actor_id,
            action="update",
            resource_type=resource_type,
            resource_id=obj.id,
            old_value=old_value,
            new_value=new_value,
            ip_address=ip_address,
        )
        return obj

    async def delete(
        self,
        db: AsyncSession,
        tenant_id: UUID,
        actor_id: UUID | None,
        id: UUID,
        ip_address: str | None = None,
        resource_type: str | None = None,
    ) -> bool:
        """Delete a record with audit logging."""
        resource_type = resource_type or self.model.__tablename__
        obj = await self.get_by_id(db, tenant_id, id)
        if not obj:
            return False

        old_value = {col.name: getattr(obj, col.name) for col in self.model.__table__.columns}

        await db.delete(obj)
        await db.flush()

        await log_audit(
            db=db,
            tenant_id=tenant_id,
            actor_id=actor_id,
            action="delete",
            resource_type=resource_type,
            resource_id=id,
            old_value=old_value,
            ip_address=ip_address,
        )
        return True