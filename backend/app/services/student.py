import csv
import io
from datetime import date
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.class_ import Class
from app.models.student import BoardingStatus, Gender, Student, StudentStatus
from app.services.base import TenantScopedService
from app.services.audit import log_audit
from app.schemas.csv_import import CSVImportResult, CSVImportRowError


class StudentService(TenantScopedService[Student]):
    def __init__(self):
        super().__init__(Student)

    def _serialize_for_audit(self, data: dict[str, Any]) -> dict[str, Any]:
        """Convert data to JSON-serializable format for audit logs."""
        from datetime import date
        from uuid import UUID
        result = {}
        for key, value in data.items():
            if isinstance(value, date):
                result[key] = value.isoformat()
            elif isinstance(value, UUID):
                result[key] = str(value)
            elif hasattr(value, 'value'):  # Enum
                result[key] = value.value
            else:
                result[key] = value
        return result

    async def create(
        self,
        db: AsyncSession,
        tenant_id: UUID,
        actor_id: UUID | None,
        data: dict[str, Any],
        ip_address: str | None = None,
        resource_type: str | None = None,
    ) -> Student:
        """Create a student with proper audit logging."""
        resource_type = resource_type or self.model.__tablename__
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

    async def get_by_admission_number(
        self,
        db: AsyncSession,
        tenant_id: UUID,
        admission_number: str,
    ) -> Student | None:
        """Get student by admission number within tenant."""
        result = await db.execute(
            select(Student).where(
                Student.tenant_id == tenant_id,
                Student.admission_number == admission_number,
            )
        )
        return result.scalar_one_or_none()

    async def import_csv(
        self,
        db: AsyncSession,
        tenant_id: UUID,
        actor_id: UUID | None,
        csv_content: str,
        ip_address: str | None = None,
    ) -> CSVImportResult:
        """Import students from CSV content."""
        reader = csv.DictReader(io.StringIO(csv_content))
        # Convert to list so we can iterate multiple times (for duplicate checking)
        rows = list(reader)
        required_fields = {
            "admission_number", "first_name", "last_name",
            "gender", "date_of_birth", "boarding_status"
        }

        created_students = []
        errors = []
        skipped_duplicates = 0
        successful = 0
        total_rows = 0

        for row_num, row in enumerate(rows, start=2):  # Start at 2 (1 for header)
            total_rows += 1
            row_errors = []

            # Check required fields
            for field in required_fields:
                if not row.get(field, "").strip():
                    row_errors.append(CSVImportRowError(
                        row_number=row_num,
                        field=field,
                        message=f"Missing required field: {field}",
                        value=row.get(field, ""),
                    ))

            # Validate gender
            gender_str = row.get("gender", "").strip().lower()
            if gender_str and gender_str not in [g.value for g in Gender]:
                row_errors.append(CSVImportRowError(
                    row_number=row_num,
                    field="gender",
                    message=f"Invalid gender. Must be one of: {', '.join([g.value for g in Gender])}",
                    value=gender_str,
                ))

            # Validate boarding status
            boarding_str = row.get("boarding_status", "").strip().lower()
            if boarding_str and boarding_str not in [b.value for b in BoardingStatus]:
                row_errors.append(CSVImportRowError(
                    row_number=row_num,
                    field="boarding_status",
                    message=f"Invalid boarding status. Must be one of: {', '.join([b.value for b in BoardingStatus])}",
                    value=boarding_str,
                ))

            # Validate date_of_birth
            dob = None
            dob_str = row.get("date_of_birth", "").strip()
            if dob_str:
                try:
                    dob = date.fromisoformat(dob_str)
                except ValueError:
                    row_errors.append(CSVImportRowError(
                        row_number=row_num,
                        field="date_of_birth",
                        message="Invalid date format. Use YYYY-MM-DD",
                        value=dob_str,
                    ))

            # Validate class_id if provided
            class_id = None
            class_id_str = row.get("class_id", "").strip()
            if class_id_str:
                try:
                    class_id = UUID(class_id_str)
                    # Verify class exists and belongs to tenant
                    result = await db.execute(
                        select(Class).where(
                            Class.id == class_id,
                            Class.tenant_id == tenant_id,
                        )
                    )
                    if not result.scalar_one_or_none():
                        row_errors.append(CSVImportRowError(
                            row_number=row_num,
                            field="class_id",
                            message="Class not found in this tenant",
                            value=class_id_str,
                        ))
                except ValueError:
                    row_errors.append(CSVImportRowError(
                        row_number=row_num,
                        field="class_id",
                        message="Invalid UUID format",
                        value=class_id_str,
                    ))

            # Check for duplicate admission number in CSV
            admission_number = row.get("admission_number", "").strip()
            if admission_number:
                # Check database
                existing = await self.get_by_admission_number(db, tenant_id, admission_number)
                if existing:
                    row_errors.append(CSVImportRowError(
                        row_number=row_num,
                        field="admission_number",
                        message="Admission number already exists in this tenant",
                        value=admission_number,
                    ))

            # Check for duplicate in CSV itself (rows before current)
            if any(
                r.get("admission_number", "").strip() == admission_number
                for r in rows[:row_num - 2]  # rows before current (0-indexed, row_num starts at 2)
            ):
                row_errors.append(CSVImportRowError(
                    row_number=row_num,
                    field="admission_number",
                    message="Duplicate admission number in CSV",
                    value=admission_number,
                ))

            # If we have errors, record them and continue
            if row_errors:
                errors.extend(row_errors)
                continue

            # Create student
            db_data = {
                "admission_number": admission_number,
                "first_name": row.get("first_name", "").strip(),
                "last_name": row.get("last_name", "").strip(),
                "other_names": row.get("other_names", "").strip() or None,
                "gender": Gender(gender_str),
                "date_of_birth": dob,
                "boarding_status": BoardingStatus(boarding_str),
                "class_id": class_id,
                "status": StudentStatus.ACTIVE,
            }

            student = await self.create(
                db=db,
                tenant_id=tenant_id,
                actor_id=actor_id,
                data=db_data,
                ip_address=ip_address,
            )
            created_students.append(student.id)
            successful += 1

        failed = len([e for e in errors if e.field != "admission_number" or "already exists" not in e.message])
        # Count duplicates separately
        duplicate_errors = [e for e in errors if e.field == "admission_number" and ("already exists" in e.message or "Duplicate" in e.message)]
        skipped_duplicates = len(duplicate_errors)

        return CSVImportResult(
            total_rows=total_rows,
            successful=successful,
            failed=failed,
            skipped_duplicates=skipped_duplicates,
            errors=errors,
            created_students=created_students,
        )