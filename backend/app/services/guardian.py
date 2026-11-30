from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.guardian import Guardian
from app.models.student_guardian import StudentGuardian
from app.services.base import TenantScopedService


class GuardianService(TenantScopedService[Guardian]):
    def __init__(self):
        super().__init__(Guardian)

    async def get_by_phone(
        self,
        db: AsyncSession,
        tenant_id: UUID,
        phone_number: str,
    ) -> Guardian | None:
        """Get guardian by phone number within tenant."""
        result = await db.execute(
            select(Guardian).where(
                Guardian.tenant_id == tenant_id,
                Guardian.phone_number == phone_number,
            )
        )
        return result.scalar_one_or_none()

    async def link_student(
        self,
        db: AsyncSession,
        tenant_id: UUID,
        actor_id: UUID | None,
        student_id: UUID,
        guardian_id: UUID,
        is_primary_contact: bool = False,
        ip_address: str | None = None,
    ) -> StudentGuardian | None:
        """Link a student to a guardian."""
        from app.models.student import Student
        from app.services.audit import log_audit

        # Verify both exist and belong to tenant
        student_result = await db.execute(
            select(Student).where(Student.id == student_id, Student.tenant_id == tenant_id)
        )
        student = student_result.scalar_one_or_none()
        if not student:
            return None

        guardian_result = await db.execute(
            select(Guardian).where(Guardian.id == guardian_id, Guardian.tenant_id == tenant_id)
        )
        guardian = guardian_result.scalar_one_or_none()
        if not guardian:
            return None

        # Check if link already exists
        existing_result = await db.execute(
            select(StudentGuardian).where(
                StudentGuardian.tenant_id == tenant_id,
                StudentGuardian.student_id == student_id,
                StudentGuardian.guardian_id == guardian_id,
            )
        )
        if existing_result.scalar_one_or_none():
            return None  # Already linked

        # If setting as primary, unset other primary contacts for this student
        if is_primary_contact:
            result = await db.execute(
                select(StudentGuardian).where(
                    StudentGuardian.tenant_id == tenant_id,
                    StudentGuardian.student_id == student_id,
                    StudentGuardian.is_primary_contact == True,
                )
            )
            for link in result.scalars().all():
                link.is_primary_contact = False

        link = StudentGuardian(
            tenant_id=tenant_id,
            student_id=student_id,
            guardian_id=guardian_id,
            is_primary_contact=is_primary_contact,
        )
        db.add(link)
        await db.flush()

        await log_audit(
            db=db,
            tenant_id=tenant_id,
            actor_id=actor_id,
            action="create",
            resource_type="student_guardians",
            resource_id=link.id,
            new_value={
                "student_id": str(student_id),
                "guardian_id": str(guardian_id),
                "is_primary_contact": is_primary_contact,
            },
            ip_address=ip_address,
        )
        return link

    async def unlink_student(
        self,
        db: AsyncSession,
        tenant_id: UUID,
        actor_id: UUID | None,
        student_id: UUID,
        guardian_id: UUID,
        ip_address: str | None = None,
    ) -> bool:
        """Unlink a student from a guardian."""
        from app.services.audit import log_audit

        result = await db.execute(
            select(StudentGuardian).where(
                StudentGuardian.tenant_id == tenant_id,
                StudentGuardian.student_id == student_id,
                StudentGuardian.guardian_id == guardian_id,
            )
        )
        link = result.scalar_one_or_none()
        if not link:
            return False

        old_value = {
            "student_id": str(student_id),
            "guardian_id": str(guardian_id),
            "is_primary_contact": link.is_primary_contact,
        }

        await db.delete(link)
        await db.flush()

        await log_audit(
            db=db,
            tenant_id=tenant_id,
            actor_id=actor_id,
            action="delete",
            resource_type="student_guardians",
            resource_id=link.id,
            old_value=old_value,
            ip_address=ip_address,
        )
        return True