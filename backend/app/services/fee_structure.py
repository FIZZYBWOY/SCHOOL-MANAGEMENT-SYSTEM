from datetime import datetime
from typing import Any, List, Optional
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.fee_structure import FeeStructure
from app.models.academic_year import AcademicYear
from app.models.term import Term
from app.models.class_ import Class
from app.services.audit import log_audit
from app.services.base import TenantScopedService


class FeeStructureService(TenantScopedService[FeeStructure]):
    def __init__(self):
        super().__init__(FeeStructure)

    def _serialize_for_audit(self, data: dict[str, Any]) -> dict[str, Any]:
        """Convert data to JSON-serializable format for audit logs."""
        from decimal import Decimal
        from uuid import UUID
        from datetime import date
        result = {}
        for key, value in data.items():
            if isinstance(value, (date, datetime)):
                result[key] = value.isoformat()
            elif isinstance(value, UUID):
                result[key] = str(value)
            elif isinstance(value, Decimal):
                result[key] = str(value)
            elif hasattr(value, 'value'):  # Enum
                result[key] = value.value
            else:
                result[key] = value
        return result

    async def get_by_name_year_term_class(
        self,
        db: AsyncSession,
        tenant_id: UUID,
        name: str,
        academic_year_id: UUID,
        term_id: UUID | None,
        class_id: UUID | None,
        boarding_status: str | None,
    ) -> FeeStructure | None:
        """Get fee structure by composite unique fields."""
        stmt = select(FeeStructure).where(
            FeeStructure.tenant_id == tenant_id,
            FeeStructure.name == name,
            FeeStructure.academic_year_id == academic_year_id,
        )
        if term_id:
            stmt = stmt.where(FeeStructure.term_id == term_id)
        else:
            stmt = stmt.where(FeeStructure.term_id.is_(None))
        if class_id:
            stmt = stmt.where(FeeStructure.class_id == class_id)
        else:
            stmt = stmt.where(FeeStructure.class_id.is_(None))
        if boarding_status:
            stmt = stmt.where(FeeStructure.boarding_status == boarding_status)
        else:
            stmt = stmt.where(FeeStructure.boarding_status.is_(None))

        result = await db.execute(stmt)
        return result.scalar_one_or_none()

    async def create(
        self,
        db: AsyncSession,
        tenant_id: UUID,
        actor_id: UUID | None,
        data: dict[str, Any],
        ip_address: str | None = None,
    ) -> FeeStructure:
        """Create a fee structure with audit logging."""
        resource_type = self.model.__tablename__
        obj = self.model(**data, tenant_id=tenant_id)
        db.add(obj)
        await db.flush()

        audit_data = self._serialize_for_audit(data)
        await log_audit(
            db=db,
            tenant_id=tenant_id,
            actor_id=actor_id,
            action="create",
            resource_type=resource_type,
            resource_id=obj.id,
            new_value=audit_data,
            ip_address=ip_address,
        )
        return obj

    async def update(
        self,
        db: AsyncSession,
        tenant_id: UUID,
        actor_id: UUID | None,
        obj: FeeStructure,
        data: dict[str, Any],
        ip_address: str | None = None,
    ) -> FeeStructure:
        """Update a fee structure with audit logging."""
        resource_type = self.model.__tablename__
        old_data = self._serialize_for_audit({
            "name": obj.name,
            "academic_year_id": obj.academic_year_id,
            "term_id": obj.term_id,
            "class_id": obj.class_id,
            "boarding_status": obj.boarding_status,
            "amount": obj.amount,
            "is_active": obj.is_active,
        })

        for key, value in data.items():
            setattr(obj, key, value)

        await db.flush()

        new_data = self._serialize_for_audit(data)
        await log_audit(
            db=db,
            tenant_id=tenant_id,
            actor_id=actor_id,
            action="update",
            resource_type=resource_type,
            resource_id=obj.id,
            old_value=old_data,
            new_value=new_data,
            ip_address=ip_address,
        )
        return obj

    async def delete(
        self,
        db: AsyncSession,
        tenant_id: UUID,
        actor_id: UUID | None,
        obj: FeeStructure,
        ip_address: str | None = None,
    ) -> None:
        """Delete a fee structure with audit logging."""
        resource_type = self.model.__tablename__
        old_data = self._serialize_for_audit({
            "name": obj.name,
            "academic_year_id": obj.academic_year_id,
            "term_id": obj.term_id,
            "class_id": obj.class_id,
            "boarding_status": obj.boarding_status,
            "amount": obj.amount,
            "is_active": obj.is_active,
        })

        await db.delete(obj)
        await db.flush()

        await log_audit(
            db=db,
            tenant_id=tenant_id,
            actor_id=actor_id,
            action="delete",
            resource_type=resource_type,
            resource_id=obj.id,
            old_value=old_data,
            ip_address=ip_address,
        )

    async def validate_references(
        self,
        db: AsyncSession,
        tenant_id: UUID,
        academic_year_id: UUID,
        term_id: UUID | None,
        class_id: UUID | None,
    ) -> tuple[bool, str | None]:
        """Validate that referenced entities exist and belong to tenant."""
        # Check academic year
        ay_result = await db.execute(
            select(AcademicYear).where(
                AcademicYear.id == academic_year_id,
                AcademicYear.tenant_id == tenant_id,
            )
        )
        if not ay_result.scalar_one_or_none():
            return False, f"Academic year {academic_year_id} not found in this tenant"

        # Check term if provided
        if term_id:
            term_result = await db.execute(
                select(Term).where(
                    Term.id == term_id,
                    Term.tenant_id == tenant_id,
                    Term.academic_year_id == academic_year_id,
                )
            )
            if not term_result.scalar_one_or_none():
                return False, f"Term {term_id} not found in this tenant/academic year"

        # Check class if provided
        if class_id:
            class_result = await db.execute(
                select(Class).where(
                    Class.id == class_id,
                    Class.tenant_id == tenant_id,
                )
            )
            if not class_result.scalar_one_or_none():
                return False, f"Class {class_id} not found in this tenant"

        return True, None