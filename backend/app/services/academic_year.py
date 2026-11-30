from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.academic_year import AcademicYear
from app.services.base import TenantScopedService


class AcademicYearService(TenantScopedService[AcademicYear]):
    def __init__(self):
        super().__init__(AcademicYear)

    async def set_current(
        self,
        db: AsyncSession,
        tenant_id: UUID,
        actor_id: UUID | None,
        academic_year_id: UUID,
        ip_address: str | None = None,
    ) -> AcademicYear | None:
        """Set an academic year as current (unset others)."""
        # First, unset all current years for this tenant
        result = await db.execute(
            select(AcademicYear).where(
                AcademicYear.tenant_id == tenant_id,
                AcademicYear.is_current == True,
            )
        )
        current_years = result.scalars().all()
        for year in current_years:
            year.is_current = False

        # Set the new current year
        new_current = await self.get_by_id(db, tenant_id, academic_year_id)
        if not new_current:
            return None

        old_value = {"is_current": False}
        new_current.is_current = True

        await db.flush()

        await self._log_update(
            db, tenant_id, actor_id, new_current,
            old_value, {"is_current": True}, ip_address
        )
        return new_current

    async def _log_update(
        self,
        db: AsyncSession,
        tenant_id: UUID,
        actor_id: UUID | None,
        obj: AcademicYear,
        old_value: dict[str, Any],
        new_value: dict[str, Any],
        ip_address: str | None,
    ) -> None:
        from app.services.audit import log_audit
        await log_audit(
            db=db,
            tenant_id=tenant_id,
            actor_id=actor_id,
            action="update",
            resource_type="academic_years",
            resource_id=obj.id,
            old_value=old_value,
            new_value=new_value,
            ip_address=ip_address,
        )