import csv
import io
from datetime import date
import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from uuid import uuid4

from app.core.security import hash_password
from app.models.academic_year import AcademicYear
from app.models.class_ import Class, LevelCategory
from app.models.guardian import Guardian
from app.models.student import Student, Gender, BoardingStatus, StudentStatus
from app.models.student_guardian import StudentGuardian
from app.models.tenant import Tenant
from app.models.term import Term
from app.services.audit import log_audit


class TestTenantIsolationStudents:
    """Tests for tenant isolation on students."""

    @pytest.mark.asyncio
    async def test_students_scoped_to_tenant(
        self,
        db_session: AsyncSession,
        test_tenant: Tenant,
        test_roles: dict,
    ):
        """Students should be scoped to their tenant."""
        # Create another tenant
        other_tenant = Tenant(name="Other School", slug="other-school", is_active=True)
        db_session.add(other_tenant)
        await db_session.commit()
        await db_session.refresh(other_tenant)

        # Create classes in each tenant
        class1 = Class(
            tenant_id=test_tenant.id,
            name="Form 1",
            level_category=LevelCategory.O_LEVEL,
            stream="A",
        )
        class2 = Class(
            tenant_id=other_tenant.id,
            name="Form 1",
            level_category=LevelCategory.O_LEVEL,
            stream="A",
        )
        db_session.add_all([class1, class2])
        await db_session.commit()
        await db_session.refresh(class1)
        await db_session.refresh(class2)

        # Create students in each tenant
        student1 = Student(
            tenant_id=test_tenant.id,
            admission_number="STU001",
            first_name="John",
            last_name="Doe",
            gender=Gender.MALE,
            date_of_birth=date(2010, 1, 1),
            boarding_status=BoardingStatus.DAY,
            class_id=class1.id,
        )
        student2 = Student(
            tenant_id=other_tenant.id,
            admission_number="STU001",  # Same admission number, different tenant
            first_name="Jane",
            last_name="Smith",
            gender=Gender.FEMALE,
            date_of_birth=date(2010, 2, 1),
            boarding_status=BoardingStatus.BOARDING,
            class_id=class2.id,
        )
        db_session.add_all([student1, student2])
        await db_session.commit()

        # Query students for first tenant
        result = await db_session.execute(
            select(Student).where(Student.tenant_id == test_tenant.id)
        )
        students = result.scalars().all()
        assert len(students) == 1
        assert students[0].admission_number == "STU001"
        assert students[0].first_name == "John"

        # Query students for second tenant
        result = await db_session.execute(
            select(Student).where(Student.tenant_id == other_tenant.id)
        )
        students = result.scalars().all()
        assert len(students) == 1
        assert students[0].admission_number == "STU001"
        assert students[0].first_name == "Jane"

    @pytest.mark.asyncio
    async def test_classes_scoped_to_tenant(
        self,
        db_session: AsyncSession,
        test_tenant: Tenant,
    ):
        """Classes should be scoped to their tenant."""
        other_tenant = Tenant(name="Other School", slug="other-school", is_active=True)
        db_session.add(other_tenant)
        await db_session.commit()
        await db_session.refresh(other_tenant)

        class1 = Class(
            tenant_id=test_tenant.id,
            name="Form 1",
            level_category=LevelCategory.O_LEVEL,
            stream="A",
        )
        class2 = Class(
            tenant_id=other_tenant.id,
            name="Form 1",
            level_category=LevelCategory.O_LEVEL,
            stream="A",
        )
        db_session.add_all([class1, class2])
        await db_session.commit()

        result = await db_session.execute(
            select(Class).where(Class.tenant_id == test_tenant.id)
        )
        classes = result.scalars().all()
        assert len(classes) == 1
        assert classes[0].name == "Form 1"

        result = await db_session.execute(
            select(Class).where(Class.tenant_id == other_tenant.id)
        )
        classes = result.scalars().all()
        assert len(classes) == 1
        assert classes[0].name == "Form 1"


class TestUniqueAdmissionNumber:
    """Tests for unique admission number per tenant."""

    @pytest.mark.asyncio
    async def test_unique_admission_number_per_tenant(
        self,
        db_session: AsyncSession,
        test_tenant: Tenant,
        test_roles: dict,
    ):
        """Same admission number can exist in different tenants."""
        other_tenant = Tenant(name="Other School", slug="other-school", is_active=True)
        db_session.add(other_tenant)
        await db_session.commit()
        await db_session.refresh(other_tenant)

        class1 = Class(
            tenant_id=test_tenant.id,
            name="Form 1",
            level_category=LevelCategory.O_LEVEL,
        )
        class2 = Class(
            tenant_id=other_tenant.id,
            name="Form 1",
            level_category=LevelCategory.O_LEVEL,
        )
        db_session.add_all([class1, class2])
        await db_session.commit()
        await db_session.refresh(class1)
        await db_session.refresh(class2)

        # Create student with same admission number in both tenants
        student1 = Student(
            tenant_id=test_tenant.id,
            admission_number="STU001",
            first_name="John",
            last_name="Doe",
            gender=Gender.MALE,
            date_of_birth=date(2010, 1, 1),
            boarding_status=BoardingStatus.DAY,
            class_id=class1.id,
        )
        student2 = Student(
            tenant_id=other_tenant.id,
            admission_number="STU001",
            first_name="Jane",
            last_name="Smith",
            gender=Gender.FEMALE,
            date_of_birth=date(2010, 2, 1),
            boarding_status=BoardingStatus.BOARDING,
            class_id=class2.id,
        )
        db_session.add_all([student1, student2])
        await db_session.commit()  # Should not raise

        # Verify both exist
        result = await db_session.execute(select(Student).where(Student.admission_number == "STU001"))
        students = result.scalars().all()
        assert len(students) == 2

    @pytest.mark.asyncio
    async def test_duplicate_admission_number_same_tenant_fails(
        self,
        db_session: AsyncSession,
        test_tenant: Tenant,
        test_roles: dict,
    ):
        """Duplicate admission number in same tenant should fail."""
        class1 = Class(
            tenant_id=test_tenant.id,
            name="Form 1",
            level_category=LevelCategory.O_LEVEL,
        )
        db_session.add(class1)
        await db_session.commit()
        await db_session.refresh(class1)

        student1 = Student(
            tenant_id=test_tenant.id,
            admission_number="STU001",
            first_name="John",
            last_name="Doe",
            gender=Gender.MALE,
            date_of_birth=date(2010, 1, 1),
            boarding_status=BoardingStatus.DAY,
            class_id=class1.id,
        )
        db_session.add(student1)
        await db_session.commit()

        student2 = Student(
            tenant_id=test_tenant.id,
            admission_number="STU001",  # Duplicate
            first_name="Jane",
            last_name="Smith",
            gender=Gender.FEMALE,
            date_of_birth=date(2010, 2, 1),
            boarding_status=BoardingStatus.BOARDING,
            class_id=class1.id,
        )
        db_session.add(student2)
        with pytest.raises(Exception):  # IntegrityError
            await db_session.commit()


class TestAuditLogs:
    """Tests for audit log creation."""

    @pytest.mark.asyncio
    async def test_audit_log_on_student_create(
        self,
        db_session: AsyncSession,
        test_tenant: Tenant,
        test_roles: dict,
    ):
        """Audit log should be created when student is created."""
        from app.models.audit_log import AuditLog

        class1 = Class(
            tenant_id=test_tenant.id,
            name="Form 1",
            level_category=LevelCategory.O_LEVEL,
        )
        db_session.add(class1)
        await db_session.commit()
        await db_session.refresh(class1)

        actor_id = uuid4()
        student = Student(
            tenant_id=test_tenant.id,
            admission_number="STU001",
            first_name="John",
            last_name="Doe",
            gender=Gender.MALE,
            date_of_birth=date(2010, 1, 1),
            boarding_status=BoardingStatus.DAY,
            class_id=class1.id,
        )
        db_session.add(student)
        await db_session.flush()

        # Create audit log
        await log_audit(
            db=db_session,
            tenant_id=test_tenant.id,
            actor_id=actor_id,
            action="create",
            resource_type="students",
            resource_id=student.id,
            new_value={
                "admission_number": "STU001",
                "first_name": "John",
                "last_name": "Doe",
            },
        )
        await db_session.commit()

        # Verify audit log
        result = await db_session.execute(
            select(AuditLog).where(
                AuditLog.tenant_id == test_tenant.id,
                AuditLog.resource_type == "students",
                AuditLog.action == "create",
            )
        )
        audit_log = result.scalar_one_or_none()
        assert audit_log is not None
        assert audit_log.resource_id == student.id
        assert audit_log.actor_id == actor_id
        assert audit_log.new_value["admission_number"] == "STU001"

    @pytest.mark.asyncio
    async def test_audit_log_on_student_update(
        self,
        db_session: AsyncSession,
        test_tenant: Tenant,
        test_roles: dict,
    ):
        """Audit log should be created when student is updated."""
        from app.models.audit_log import AuditLog

        class1 = Class(
            tenant_id=test_tenant.id,
            name="Form 1",
            level_category=LevelCategory.O_LEVEL,
        )
        db_session.add(class1)
        await db_session.commit()
        await db_session.refresh(class1)

        actor_id = uuid4()
        student = Student(
            tenant_id=test_tenant.id,
            admission_number="STU001",
            first_name="John",
            last_name="Doe",
            gender=Gender.MALE,
            date_of_birth=date(2010, 1, 1),
            boarding_status=BoardingStatus.DAY,
            class_id=class1.id,
        )
        db_session.add(student)
        await db_session.commit()
        await db_session.refresh(student)

        # Update student
        old_first_name = student.first_name
        student.first_name = "Jonathan"
        await db_session.flush()

        await log_audit(
            db=db_session,
            tenant_id=test_tenant.id,
            actor_id=actor_id,
            action="update",
            resource_type="students",
            resource_id=student.id,
            old_value={"first_name": old_first_name},
            new_value={"first_name": "Jonathan"},
        )
        await db_session.commit()

        # Verify audit log
        result = await db_session.execute(
            select(AuditLog).where(
                AuditLog.tenant_id == test_tenant.id,
                AuditLog.resource_type == "students",
                AuditLog.action == "update",
            )
        )
        audit_log = result.scalar_one_or_none()
        assert audit_log is not None
        assert audit_log.old_value["first_name"] == "John"
        assert audit_log.new_value["first_name"] == "Jonathan"

    @pytest.mark.asyncio
    async def test_audit_log_on_student_status_change(
        self,
        db_session: AsyncSession,
        test_tenant: Tenant,
        test_roles: dict,
    ):
        """Audit log should be created when student status changes."""
        from app.models.audit_log import AuditLog

        class1 = Class(
            tenant_id=test_tenant.id,
            name="Form 1",
            level_category=LevelCategory.O_LEVEL,
        )
        db_session.add(class1)
        await db_session.commit()
        await db_session.refresh(class1)

        actor_id = uuid4()
        student = Student(
            tenant_id=test_tenant.id,
            admission_number="STU001",
            first_name="John",
            last_name="Doe",
            gender=Gender.MALE,
            date_of_birth=date(2010, 1, 1),
            boarding_status=BoardingStatus.DAY,
            class_id=class1.id,
            status=StudentStatus.ACTIVE,
        )
        db_session.add(student)
        await db_session.commit()
        await db_session.refresh(student)

        # Change status
        student.status = StudentStatus.SUSPENDED
        await db_session.flush()

        await log_audit(
            db=db_session,
            tenant_id=test_tenant.id,
            actor_id=actor_id,
            action="update",
            resource_type="students",
            resource_id=student.id,
            old_value={"status": "active"},
            new_value={"status": "suspended"},
        )
        await db_session.commit()

        # Verify audit log
        result = await db_session.execute(
            select(AuditLog).where(
                AuditLog.tenant_id == test_tenant.id,
                AuditLog.resource_type == "students",
                AuditLog.action == "update",
            )
        )
        audit_log = result.scalar_one_or_none()
        assert audit_log is not None
        assert audit_log.old_value["status"] == "active"
        assert audit_log.new_value["status"] == "suspended"


class TestCSVImport:
    """Tests for CSV import functionality."""

    @pytest.mark.asyncio
    async def test_csv_import_valid_rows(
        self,
        client: AsyncClient,
        auth_headers: dict[str, str],
        test_tenant: Tenant,
        test_roles: dict,
        db_session: AsyncSession,
    ):
        """Valid CSV rows should be imported successfully."""
        # Create a class first
        class1 = Class(
            tenant_id=test_tenant.id,
            name="Form 1",
            level_category=LevelCategory.O_LEVEL,
            stream="A",
        )
        db_session.add(class1)
        await db_session.commit()
        await db_session.refresh(class1)

        csv_content = f"""admission_number,first_name,last_name,other_names,gender,date_of_birth,boarding_status,class_id
STU001,John,Doe,,male,2010-01-01,day,{class1.id}
STU002,Jane,Smith,Ann,female,2010-02-01,boarding,{class1.id}
STU003,Bob,Wilson,,male,2010-03-01,day,"""

        files = {"file": ("students.csv", csv_content.encode(), "text/csv")}
        response = await client.post(
            "/api/v1/students/import-csv",
            files=files,
            headers=auth_headers,
        )
        assert response.status_code == 200
        data = response.json()
        assert data["total_rows"] == 3
        assert data["successful"] == 3
        assert data["failed"] == 0
        assert data["skipped_duplicates"] == 0
        assert len(data["created_students"]) == 3
        assert len(data["errors"]) == 0

        # Verify students in database
        from app.models.student import Student
        result = await db_session.execute(
            select(Student).where(Student.tenant_id == test_tenant.id)
        )
        students = result.scalars().all()
        assert len(students) == 3

    @pytest.mark.asyncio
    async def test_csv_import_invalid_rows_reported(
        self,
        client: AsyncClient,
        auth_headers: dict[str, str],
        test_tenant: Tenant,
        test_roles: dict,
        db_session: AsyncSession,
    ):
        """Invalid CSV rows should be reported with errors."""
        csv_content = """admission_number,first_name,last_name,gender,date_of_birth,boarding_status
STU001,John,Doe,male,2010-01-01,day
STU002,,Smith,female,2010-02-01,boarding
STU003,Bob,Wilson,invalid_gender,2010-03-01,boarding
STU004,Alice,Johnson,female,invalid-date,day
STU005,Charlie,Brown,male,2010-05-01,invalid_status"""

        files = {"file": ("students.csv", csv_content.encode(), "text/csv")}
        response = await client.post(
            "/api/v1/students/import-csv",
            files=files,
            headers=auth_headers,
        )
        assert response.status_code == 200
        data = response.json()
        assert data["total_rows"] == 5
        assert data["successful"] == 1  # Only first row is valid
        assert data["failed"] == 4
        assert len(data["errors"]) > 0

        # Check specific error types
        error_fields = [e["field"] for e in data["errors"]]
        assert "first_name" in error_fields  # Missing first_name
        assert "gender" in error_fields  # Invalid gender
        assert "date_of_birth" in error_fields  # Invalid date
        assert "boarding_status" in error_fields  # Invalid boarding status

    @pytest.mark.asyncio
    async def test_csv_import_duplicate_admission_number_skipped(
        self,
        client: AsyncClient,
        auth_headers: dict[str, str],
        test_tenant: Tenant,
        test_roles: dict,
        db_session: AsyncSession,
    ):
        """Duplicate admission numbers should be skipped/flagged."""
        # Create existing student
        class1 = Class(
            tenant_id=test_tenant.id,
            name="Form 1",
            level_category=LevelCategory.O_LEVEL,
        )
        db_session.add(class1)
        await db_session.commit()
        await db_session.refresh(class1)

        existing_student = Student(
            tenant_id=test_tenant.id,
            admission_number="STU001",
            first_name="Existing",
            last_name="Student",
            gender=Gender.MALE,
            date_of_birth=date(2010, 1, 1),
            boarding_status=BoardingStatus.DAY,
            class_id=class1.id,
        )
        db_session.add(existing_student)
        await db_session.commit()

        # Try to import duplicate
        csv_content = """admission_number,first_name,last_name,gender,date_of_birth,boarding_status
STU001,John,Doe,male,2010-01-01,day
STU002,Jane,Smith,female,2010-02-01,boarding"""

        files = {"file": ("students.csv", csv_content.encode(), "text/csv")}
        response = await client.post(
            "/api/v1/students/import-csv",
            files=files,
            headers=auth_headers,
        )
        assert response.status_code == 200
        data = response.json()
        assert data["total_rows"] == 2
        assert data["successful"] == 1  # Only STU002
        assert data["skipped_duplicates"] == 1  # STU001 skipped
        assert len(data["errors"]) >= 1

        # Verify error is about duplicate
        duplicate_errors = [e for e in data["errors"] if "already exists" in e["message"]]
        assert len(duplicate_errors) == 1

    @pytest.mark.asyncio
    async def test_csv_import_invalid_class_id(
        self,
        client: AsyncClient,
        auth_headers: dict[str, str],
        test_tenant: Tenant,
        test_roles: dict,
    ):
        """Invalid class_id should be reported."""
        csv_content = """admission_number,first_name,last_name,gender,date_of_birth,boarding_status,class_id
STU001,John,Doe,male,2010-01-01,day,invalid-uuid"""

        files = {"file": ("students.csv", csv_content.encode(), "text/csv")}
        response = await client.post(
            "/api/v1/students/import-csv",
            files=files,
            headers=auth_headers,
        )
        assert response.status_code == 200
        data = response.json()
        assert data["successful"] == 0
        assert data["failed"] == 1
        assert any(e["field"] == "class_id" and "Invalid UUID" in e["message"] for e in data["errors"])

    @pytest.mark.asyncio
    async def test_csv_import_nonexistent_class(
        self,
        client: AsyncClient,
        auth_headers: dict[str, str],
        test_tenant: Tenant,
        test_roles: dict,
    ):
        """Non-existent class_id should be reported."""
        fake_class_id = "00000000-0000-0000-0000-000000000000"
        csv_content = f"""admission_number,first_name,last_name,gender,date_of_birth,boarding_status,class_id
STU001,John,Doe,male,2010-01-01,day,{fake_class_id}"""

        files = {"file": ("students.csv", csv_content.encode(), "text/csv")}
        response = await client.post(
            "/api/v1/students/import-csv",
            files=files,
            headers=auth_headers,
        )
        assert response.status_code == 200
        data = response.json()
        assert data["successful"] == 0
        assert data["failed"] == 1
        assert any(e["field"] == "class_id" and "not found" in e["message"] for e in data["errors"])

    @pytest.mark.asyncio
    async def test_csv_import_missing_file(
        self,
        client: AsyncClient,
        auth_headers: dict[str, str],
    ):
        """Missing file should return 400."""
        response = await client.post(
            "/api/v1/students/import-csv",
            headers=auth_headers,
        )
        assert response.status_code == 422  # FastAPI validation error

    @pytest.mark.asyncio
    async def test_csv_import_non_csv_file(
        self,
        client: AsyncClient,
        auth_headers: dict[str, str],
    ):
        """Non-CSV file should return 400."""
        files = {"file": ("students.txt", b"not a csv", "text/plain")}
        response = await client.post(
            "/api/v1/students/import-csv",
            files=files,
            headers=auth_headers,
        )
        assert response.status_code == 400
        assert "must be a CSV" in response.json()["detail"]