from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.class_ import Class
from app.services.base import TenantScopedService


class ClassService(TenantScopedService[Class]):
    def __init__(self):
        super().__init__(Class)

    async def get_students(
        self,
        db: AsyncSession,
        tenant_id: UUID,
        class_id: UUID,
    ) -> list[Any]:
        """Get students in a class."""
        from app.models.student import Student
        result = await db.execute(
            select(Student).where(
                Student.tenant_id == tenant_id,
                Student.class_id == class_id,
            )
        )
        return list(result.scalars().all())