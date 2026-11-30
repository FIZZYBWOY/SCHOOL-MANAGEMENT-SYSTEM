from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.term import Term
from app.services.base import TenantScopedService


class TermService(TenantScopedService[Term]):
    def __init__(self):
        super().__init__(Term)

    async def set_current(
        self,
        db: AsyncSession,
        tenant_id: UUID,
        actor_id: UUID | None,
        term_id: UUID,
        ip_address: str | None = None,
    ) -> Term | None:
        """Set a term as current (unset others in same academic year)."""
        term = await self.get_by_id(db, tenant_id, term_id)
        if not term:
            return None

        # Unset current terms in same academic year
        result = await db.execute(
            select(Term).where(
                Term.tenant_id == tenant_id,
                Term.academic_year_id == term.academic_year_id,
                Term.is_current == True,
            )
        )
        current_terms = result.scalars().all()
        for t in current_terms:
            t.is_current = False

        old_value = {"is_current": False}
        term.is_current = True

        await db.flush()

        await self._log_update(
            db, tenant_id, actor_id, term,
            old_value, {"is_current": True}, ip_address
        )
        return term

    async def _log_update(
        self,
        db: AsyncSession,
        tenant_id: UUID,
        actor_id: UUID | None,
        obj: Term,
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
            resource_type="terms",
            resource_id=obj.id,
            old_value=old_value,
            new_value=new_value,
            ip_address=ip_address,
        )