import uuid
from datetime import date, timedelta
from decimal import Decimal
import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.academic_year import AcademicYear
from app.models.audit_log import AuditLog
from app.models.class_ import Class
from app.models.guardian import Guardian
from app.models.ledger_entry import LedgerEntry
from app.models.notification import (
    NotificationChannel,
    NotificationEventType,
    NotificationLog,
    NotificationProvider,
    NotificationStatus,
    NotificationTemplate,
)
from app.models.report_card import ReportCard
from app.models.role import Role
from app.models.student import Student
from app.models.student_guardian import StudentGuardian
from app.models.tenant import Tenant
from app.models.term import Term
from app.models.user import User
from app.core.security import create_access_token, hash_password


# ------------------------------------------------------------------
# Helpers
# ------------------------------------------------------------------

async def _seed_tenant_bursar(db: AsyncSession, slug_suffix: str):
    role_res = await db.execute(select(Role).where(Role.name == "bursar"))
    bursar_role = role_res.scalar_one_or_none()
    if bursar_role is None:
        bursar_role = Role(name="bursar", description="School bursar")
        db.add(bursar_role)
        await db.flush()

    tenant = Tenant(
        name=f"School {slug_suffix}",
        slug=f"school-{slug_suffix}-{uuid.uuid4().hex[:6]}",
        is_active=True,
    )
    db.add(tenant)
    await db.flush()

    user = User(
        tenant_id=tenant.id,
        role_id=bursar_role.id,
        email=f"bursar.{slug_suffix}.{uuid.uuid4().hex[:6]}@school.ug",
        password_hash=hash_password("StrongPass123!"),
        full_name=f"Bursar {slug_suffix}",
        is_active=True,
    )
    db.add(user)
    await db.flush()

    token = create_access_token(
        subject=str(user.id),
        tenant_id=str(tenant.id),
        role=bursar_role.name,
    )
    headers = {"Authorization": f"Bearer {token}"}
    return tenant, user, headers


async def _seed_tenant_headteacher(db: AsyncSession, slug_suffix: str):
    role_res = await db.execute(select(Role).where(Role.name == "headteacher"))
    ht_role = role_res.scalar_one_or_none()
    if ht_role is None:
        ht_role = Role(name="headteacher", description="Headteacher")
        db.add(ht_role)
        await db.flush()

    tenant = Tenant(
        name=f"School {slug_suffix}",
        slug=f"school-{slug_suffix}-{uuid.uuid4().hex[:6]}",
        is_active=True,
    )
    db.add(tenant)
    await db.flush()

    user = User(
        tenant_id=tenant.id,
        role_id=ht_role.id,
        email=f"headteacher.{slug_suffix}.{uuid.uuid4().hex[:6]}@school.ug",
        password_hash=hash_password("StrongPass123!"),
        full_name=f"Headteacher {slug_suffix}",
        is_active=True,
    )
    db.add(user)
    await db.flush()

    token = create_access_token(
        subject=str(user.id),
        tenant_id=str(tenant.id),
        role=ht_role.name,
    )
    headers = {"Authorization": f"Bearer {token}"}
    return tenant, user, headers


async def _seed_tenant_teacher(db: AsyncSession, slug_suffix: str):
    role_res = await db.execute(select(Role).where(Role.name == "teacher"))
    teacher_role = role_res.scalar_one_or_none()
    if teacher_role is None:
        teacher_role = Role(name="teacher", description="Teacher")
        db.add(teacher_role)
        await db.flush()

    tenant = Tenant(
        name=f"School {slug_suffix}",
        slug=f"school-{slug_suffix}-{uuid.uuid4().hex[:6]}",
        is_active=True,
    )
    db.add(tenant)
    await db.flush()

    user = User(
        tenant_id=tenant.id,
        role_id=teacher_role.id,
        email=f"teacher.{slug_suffix}.{uuid.uuid4().hex[:6]}@school.ug",
        password_hash=hash_password("StrongPass123!"),
        full_name=f"Teacher {slug_suffix}",
        is_active=True,
    )
    db.add(user)
    await db.flush()

    token = create_access_token(
        subject=str(user.id),
        tenant_id=str(tenant.id),
        role=teacher_role.name,
    )
    headers = {"Authorization": f"Bearer {token}"}
    return tenant, user, headers


async def _seed_academic_structure(db: AsyncSession, tenant_id):
    year = AcademicYear(
        tenant_id=tenant_id,
        name="2026",
        start_date=date(2026, 2, 1),
        end_date=date(2026, 12, 10),
        is_current=True,
    )
    db.add(year)
    await db.flush()

    term = Term(
        tenant_id=tenant_id,
        academic_year_id=year.id,
        name="Term 1",
        start_date=date(2026, 2, 1),
        end_date=date(2026, 5, 15),
        is_current=True,
    )
    db.add(term)
    await db.flush()

    cls = Class(
        tenant_id=tenant_id,
        name="Senior 1",
        level_category="O_LEVEL",
        stream="East",
    )
    db.add(cls)
    await db.flush()

    student = Student(
        tenant_id=tenant_id,
        admission_number="ADM-1001",
        first_name="Grace",
        last_name="Nakato",
        gender="female",
        date_of_birth=date(2011, 3, 12),
        boarding_status="day",
        status="active",
        class_id=cls.id,
    )
    db.add(student)
    await db.flush()

    guardian = Guardian(
        tenant_id=tenant_id,
        full_name="John Nakato",
        phone_number="+256700123456",
        email="john.nakato@example.com",
        relationship_type="father",
    )
    db.add(guardian)
    await db.flush()

    link = StudentGuardian(
        tenant_id=tenant_id,
        student_id=student.id,
        guardian_id=guardian.id,
        is_primary_contact=True,
    )
    db.add(link)
    await db.flush()

    return year, term, cls, student, guardian


# ------------------------------------------------------------------
# Test Classes
# ------------------------------------------------------------------

class TestNotificationTemplateCRUD:
    """Test notification template CRUD operations and RBAC."""

    async def test_create_template_bursar_success(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        tenant, _, headers = await _seed_tenant_bursar(db_session, "tmpl-create")
        await db_session.commit()

        payload = {
            "event_type": "payment_received",
            "channel": "sms",
            "body_template": "Custom: {guardian_name} received {amount} for {student_name}",
            "is_active": True,
        }
        res = await client.post("/api/v1/notifications/templates", json=payload, headers=headers)
        assert res.status_code == 201
        data = res.json()
        assert data["event_type"] == "payment_received"
        assert data["body_template"] == payload["body_template"]
        assert data["tenant_id"] == str(tenant.id)

    async def test_create_template_teacher_forbidden(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        _, _, headers = await _seed_tenant_teacher(db_session, "tmpl-forbid")
        await db_session.commit()

        payload = {
            "event_type": "fee_reminder",
            "channel": "sms",
            "body_template": "Should fail",
            "is_active": True,
        }
        res = await client.post("/api/v1/notifications/templates", json=payload, headers=headers)
        assert res.status_code == 403

    async def test_list_templates_any_authenticated(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        # Create both users in the same tenant
        role_res = await db_session.execute(select(Role).where(Role.name == "bursar"))
        bursar_role = role_res.scalar_one_or_none()
        if bursar_role is None:
            bursar_role = Role(name="bursar", description="School bursar")
            db_session.add(bursar_role)
            await db_session.flush()

        role_res = await db_session.execute(select(Role).where(Role.name == "teacher"))
        teacher_role = role_res.scalar_one_or_none()
        if teacher_role is None:
            teacher_role = Role(name="teacher", description="Teacher")
            db_session.add(teacher_role)
            await db_session.flush()

        tenant = Tenant(
            name="Template List School",
            slug=f"tmpl-list-{uuid.uuid4().hex[:6]}",
            is_active=True,
        )
        db_session.add(tenant)
        await db_session.flush()

        bursar = User(
            tenant_id=tenant.id,
            role_id=bursar_role.id,
            email=f"bursar.{uuid.uuid4().hex[:6]}@school.ug",
            password_hash=hash_password("StrongPass123!"),
            full_name="Bursar List",
            is_active=True,
        )
        db_session.add(bursar)
        await db_session.flush()

        teacher = User(
            tenant_id=tenant.id,
            role_id=teacher_role.id,
            email=f"teacher.{uuid.uuid4().hex[:6]}@school.ug",
            password_hash=hash_password("StrongPass123!"),
            full_name="Teacher List",
            is_active=True,
        )
        db_session.add(teacher)
        await db_session.flush()
        await db_session.commit()

        token_bursar = create_access_token(subject=str(bursar.id), tenant_id=str(tenant.id), role=bursar_role.name)
        token_teacher = create_access_token(subject=str(teacher.id), tenant_id=str(tenant.id), role=teacher_role.name)
        headers_bursar = {"Authorization": f"Bearer {token_bursar}"}
        headers_teacher = {"Authorization": f"Bearer {token_teacher}"}

        # Create a template as bursar
        payload = {
            "event_type": "report_card_published",
            "channel": "sms",
            "body_template": "Report card ready",
            "is_active": True,
        }
        create_res = await client.post("/api/v1/notifications/templates", json=payload, headers=headers_bursar)
        assert create_res.status_code == 201

        # List as teacher (read access)
        list_res = await client.get("/api/v1/notifications/templates", headers=headers_teacher)
        assert list_res.status_code == 200
        data = list_res.json()
        assert data["total"] == 1

    async def test_update_template_bursar_success(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        tenant, _, headers = await _seed_tenant_bursar(db_session, "tmpl-update")
        await db_session.commit()

        create_res = await client.post(
            "/api/v1/notifications/templates",
            json={
                "event_type": "payment_received",
                "channel": "sms",
                "body_template": "Original template",
                "is_active": True,
            },
            headers=headers,
        )
        assert create_res.status_code == 201
        tmpl_id = create_res.json()["id"]

        update_res = await client.patch(
            f"/api/v1/notifications/templates/{tmpl_id}",
            json={"body_template": "Updated template", "is_active": False},
            headers=headers,
        )
        assert update_res.status_code == 200
        assert update_res.json()["body_template"] == "Updated template"
        assert update_res.json()["is_active"] is False

    async def test_delete_template_bursar_success(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        tenant, _, headers = await _seed_tenant_bursar(db_session, "tmpl-delete")
        await db_session.commit()

        create_res = await client.post(
            "/api/v1/notifications/templates",
            json={
                "event_type": "fee_reminder",
                "channel": "sms",
                "body_template": "To be deleted",
                "is_active": True,
            },
            headers=headers,
        )
        assert create_res.status_code == 201
        tmpl_id = create_res.json()["id"]

        del_res = await client.delete(f"/api/v1/notifications/templates/{tmpl_id}", headers=headers)
        assert del_res.status_code == 204

        # Verify gone
        get_res = await client.get(f"/api/v1/notifications/templates/{tmpl_id}", headers=headers)
        assert get_res.status_code == 404

    async def test_create_default_templates(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        tenant, _, headers = await _seed_tenant_bursar(db_session, "tmpl-defaults")
        await db_session.commit()

        res = await client.post("/api/v1/notifications/templates/defaults", headers=headers)
        assert res.status_code == 201
        data = res.json()
        assert len(data) == 3  # One for each event type

        # Verify all three event types present
        event_types = {t["event_type"] for t in data}
        assert event_types == {
            "payment_received",
            "fee_reminder",
            "report_card_published",
        }

        # Idempotent: running again should not create duplicates
        res2 = await client.post("/api/v1/notifications/templates/defaults", headers=headers)
        assert res2.status_code == 201
        assert len(res2.json()) == 0


class TestNotificationTenantIsolation:
    """Test tenant isolation for notifications."""

    async def test_templates_scoped_to_tenant(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        tenant_a, _, headers_a = await _seed_tenant_bursar(db_session, "iso-a")
        tenant_b, _, headers_b = await _seed_tenant_bursar(db_session, "iso-b")
        await db_session.commit()

        payload = {
            "event_type": "payment_received",
            "channel": "sms",
            "body_template": "Tenant A template",
            "is_active": True,
        }
        create_a = await client.post("/api/v1/notifications/templates", json=payload, headers=headers_a)
        assert create_a.status_code == 201
        tmpl_id = create_a.json()["id"]

        # Tenant B should not see Tenant A's template
        list_b = await client.get("/api/v1/notifications/templates", headers=headers_b)
        assert list_b.status_code == 200
        assert all(t["id"] != tmpl_id for t in list_b.json()["templates"])

        # Direct fetch by ID should fail
        get_b = await client.get(f"/api/v1/notifications/templates/{tmpl_id}", headers=headers_b)
        assert get_b.status_code in (403, 404)

    async def test_logs_scoped_to_tenant(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        tenant_a, _, headers_a = await _seed_tenant_bursar(db_session, "log-iso-a")
        tenant_b, _, headers_b = await _seed_tenant_bursar(db_session, "log-iso-b")
        await _seed_academic_structure(db_session, tenant_a.id)
        await _seed_academic_structure(db_session, tenant_b.id)
        await db_session.commit()

        # Create a notification log in tenant A via send endpoint
        send_res = await client.post(
            "/api/v1/notifications/send",
            json={
                "student_id": str((await db_session.execute(
                    select(Student).where(Student.tenant_id == tenant_a.id)
                )).scalars().first().id),
                "event_type": "fee_reminder",
                "channel": "sms",
                "context": {"guardian_name": "Test", "student_name": "Test", "admission_number": "ADM-1001", "balance": "100000"},
                "idempotency_key": "test-iso-1",
            },
            headers=headers_a,
        )
        assert send_res.status_code == 201
        log_id = send_res.json()["id"]

        # Tenant B should not see Tenant A's log
        logs_b = await client.get("/api/v1/notifications/logs", headers=headers_b)
        assert logs_b.status_code == 200
        assert all(l["id"] != log_id for l in logs_b.json()["logs"])


class TestNotificationIdempotency:
    """Test idempotent notification dispatch."""

    async def test_send_notification_idempotent(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        tenant, _, headers = await _seed_tenant_bursar(db_session, "idem")
        year, term, cls, student, guardian = await _seed_academic_structure(db_session, tenant.id)
        await db_session.commit()

        idempotency_key = f"idempotent-test-{uuid.uuid4().hex[:8]}"
        payload = {
            "student_id": str(student.id),
            "event_type": "fee_reminder",
            "channel": "sms",
            "context": {
                "guardian_name": guardian.full_name,
                "student_name": f"{student.first_name} {student.last_name}",
                "admission_number": student.admission_number,
                "balance": "50000.00",
            },
            "idempotency_key": idempotency_key,
        }

        # First send
        res1 = await client.post("/api/v1/notifications/send", json=payload, headers=headers)
        assert res1.status_code == 201
        log1 = res1.json()
        assert log1["status"] == "sent"

        # Duplicate send with same idempotency_key should return existing log
        res2 = await client.post("/api/v1/notifications/send", json=payload, headers=headers)
        assert res2.status_code == 201
        log2 = res2.json()

        assert log1["id"] == log2["id"]
        assert log1["idempotency_key"] == log2["idempotency_key"]

        # Verify only one log in DB
        logs_res = await db_session.execute(
            select(NotificationLog).where(
                NotificationLog.tenant_id == tenant.id,
                NotificationLog.idempotency_key == idempotency_key,
            )
        )
        logs = logs_res.scalars().all()
        assert len(logs) == 1


class TestNotificationAutoTriggers:
    """Test automatic notification triggers on payment and report card publish."""

    async def test_payment_webhook_triggers_notification(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        tenant, _, headers = await _seed_tenant_bursar(db_session, "auto-pay")
        year, term, cls, student, guardian = await _seed_academic_structure(db_session, tenant.id)
        await db_session.commit()

        # Create fee structure and invoice
        from app.models.fee_structure import FeeStructure
        from app.models.invoice import Invoice
        from app.models.ledger_entry import LedgerEntry

        fee_struct = FeeStructure(
            tenant_id=tenant.id,
            academic_year_id=year.id,
            name="Term 1 Fees",
            boarding_status="day",
            amount=Decimal("300000.00"),
            is_active=True,
        )
        db_session.add(fee_struct)
        await db_session.flush()

        invoice = Invoice(
            tenant_id=tenant.id,
            student_id=student.id,
            fee_structure_id=fee_struct.id,
            invoice_number="INV-001",
            total_amount=Decimal("300000.00"),
            due_date=date.today() + timedelta(days=30),
        )
        db_session.add(invoice)
        await db_session.flush()

        # Create initial ledger debit (invoice)
        from app.models.ledger_entry import LedgerEntrySource

        ledger_debit = LedgerEntry(
            tenant_id=tenant.id,
            student_id=student.id,
            entry_type="debit",
            amount=Decimal("300000.00"),
            source=LedgerEntrySource.INVOICE,
            description="Term 1 Invoice",
            reference_id=f"invoice:{invoice.id}",
        )
        db_session.add(ledger_debit)
        await db_session.commit()

        # Send payment webhook
        webhook_payload = {
            "tenant_id": str(tenant.id),
            "provider": "mtn_momo",
            "external_tx_id": f"TX-{uuid.uuid4().hex[:10]}",
            "student_admission_number": student.admission_number,
            "amount": "150000.00",
            "payload": {"status": "SUCCESS", "currency": "UGX"},
        }

        hook_res = await client.post("/api/v1/payments/webhook", json=webhook_payload)
        assert hook_res.status_code in (200, 201)

        # Check notification log was created
        logs_res = await db_session.execute(
            select(NotificationLog).where(
                NotificationLog.tenant_id == tenant.id,
                NotificationLog.event_type == NotificationEventType.PAYMENT_RECEIVED,
            )
        )
        logs = logs_res.scalars().all()
        assert len(logs) == 1
        assert logs[0].status == NotificationStatus.SENT
        assert logs[0].student_id == student.id
        assert logs[0].guardian_id == guardian.id

    async def test_report_card_publish_triggers_notification(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        tenant, _, headers = await _seed_tenant_bursar(db_session, "auto-rc")
        year, term, cls, student, guardian = await _seed_academic_structure(db_session, tenant.id)
        await db_session.commit()

        # Create a published report card
        report_card = ReportCard(
            tenant_id=tenant.id,
            student_id=student.id,
            academic_year_id=year.id,
            term_id=term.id,
            mean_grade="B",
            mean_points=Decimal("4.0"),
            class_rank=5,
            status="published",
            verification_token="test-verify-token-123",
        )
        db_session.add(report_card)
        await db_session.commit()

        # Call the internal notification service method (simulating report card publish)
        from app.services.notification import NotificationService, MockSMSProvider
        service = NotificationService(sms_provider=MockSMSProvider())

        log = await service.notify_report_card_published(
            db=db_session,
            tenant_id=tenant.id,
            report_card_id=report_card.id,
        )
        await db_session.commit()

        assert log is not None
        assert log.event_type == NotificationEventType.REPORT_CARD_PUBLISHED
        assert log.student_id == student.id
        assert log.guardian_id == guardian.id
        assert log.status == NotificationStatus.SENT
        # Check that the verification URL is in the message
        assert "/api/v1/report-cards/verify/" in log.message_body


class TestBulkFeeReminders:
    """Test bulk fee reminder dispatch."""

    async def test_bulk_fee_reminders_sends_for_positive_balance(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        tenant, _, headers = await _seed_tenant_bursar(db_session, "bulk-rem")
        year, term, cls, student, guardian = await _seed_academic_structure(db_session, tenant.id)
        await db_session.commit()

        # Create fee structure, invoice, and ledger debit to create positive balance
        from app.models.fee_structure import FeeStructure
        from app.models.invoice import Invoice
        from app.models.ledger_entry import LedgerEntry, LedgerEntrySource

        fee_struct = FeeStructure(
            tenant_id=tenant.id,
            academic_year_id=year.id,
            name="Term 1 Fees",
            boarding_status="day",
            amount=Decimal("400000.00"),
            is_active=True,
        )
        db_session.add(fee_struct)
        await db_session.flush()

        invoice = Invoice(
            tenant_id=tenant.id,
            student_id=student.id,
            fee_structure_id=fee_struct.id,
            invoice_number="INV-002",
            total_amount=Decimal("400000.00"),
            due_date=date.today() + timedelta(days=30),
        )
        db_session.add(invoice)
        await db_session.flush()

        ledger_debit = LedgerEntry(
            tenant_id=tenant.id,
            student_id=student.id,
            entry_type="debit",
            amount=Decimal("400000.00"),
            source=LedgerEntrySource.INVOICE,
            description="Term 1 Invoice",
            reference_id=f"invoice:{invoice.id}",
        )
        db_session.add(ledger_debit)
        await db_session.commit()

        # Send bulk fee reminders
        res = await client.post(
            "/api/v1/notifications/fee-reminders",
            json={
                "student_ids": [str(student.id)],
                "channel": "sms",
                "idempotency_prefix": "bulk-test",
            },
            headers=headers,
        )
        assert res.status_code == 201
        data = res.json()
        assert len(data) == 1
        assert data[0]["event_type"] == "fee_reminder"
        assert data[0]["status"] == "sent"
        assert data[0]["student_id"] == str(student.id)

    async def test_bulk_fee_reminders_skips_zero_balance(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        tenant, _, headers = await _seed_tenant_bursar(db_session, "bulk-zero")
        year, term, cls, student, guardian = await _seed_academic_structure(db_session, tenant.id)
        await db_session.commit()

        # Student has no invoices/ledger entries -> balance = 0
        res = await client.post(
            "/api/v1/notifications/fee-reminders",
            json={
                "student_ids": [str(student.id)],
                "channel": "sms",
                "idempotency_prefix": "bulk-zero",
            },
            headers=headers,
        )
        assert res.status_code == 201
        data = res.json()
        assert len(data) == 0  # Skipped because balance <= 0

    async def test_bulk_fee_reminders_idempotent(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        tenant, _, headers = await _seed_tenant_bursar(db_session, "bulk-idem")
        year, term, cls, student, guardian = await _seed_academic_structure(db_session, tenant.id)
        await db_session.commit()

        from app.models.fee_structure import FeeStructure
        from app.models.invoice import Invoice
        from app.models.ledger_entry import LedgerEntry, LedgerEntrySource

        fee_struct = FeeStructure(
            tenant_id=tenant.id,
            academic_year_id=year.id,
            name="Term 1 Fees",
            boarding_status="day",
            amount=Decimal("200000.00"),
            is_active=True,
        )
        db_session.add(fee_struct)
        await db_session.flush()

        invoice = Invoice(
            tenant_id=tenant.id,
            student_id=student.id,
            fee_structure_id=fee_struct.id,
            invoice_number="INV-003",
            total_amount=Decimal("200000.00"),
            due_date=date.today() + timedelta(days=30),
        )
        db_session.add(invoice)
        await db_session.flush()

        ledger_debit = LedgerEntry(
            tenant_id=tenant.id,
            student_id=student.id,
            entry_type="debit",
            amount=Decimal("200000.00"),
            source=LedgerEntrySource.INVOICE,
            description="Term 1 Invoice",
            reference_id=f"invoice:{invoice.id}",
        )
        db_session.add(ledger_debit)
        await db_session.commit()

        # First batch
        res1 = await client.post(
            "/api/v1/notifications/fee-reminders",
            json={
                "student_ids": [str(student.id)],
                "channel": "sms",
                "idempotency_prefix": "idem-batch",
            },
            headers=headers,
        )
        assert res1.status_code == 201
        assert len(res1.json()) == 1

        # Second batch with same prefix -> should be idempotent (returns existing logs)
        res2 = await client.post(
            "/api/v1/notifications/fee-reminders",
            json={
                "student_ids": [str(student.id)],
                "channel": "sms",
                "idempotency_prefix": "idem-batch",
            },
            headers=headers,
        )
        assert res2.status_code == 201
        # Returns existing logs (not new ones)
        assert len(res2.json()) == 1
        assert res1.json()[0]["id"] == res2.json()[0]["id"]


class TestNotificationAuditLogs:
    """Test audit logs are recorded for notification operations."""

    async def test_audit_log_on_template_create(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        tenant, _, headers = await _seed_tenant_bursar(db_session, "audit-tmpl")
        await db_session.commit()

        res = await client.post(
            "/api/v1/notifications/templates",
            json={
                "event_type": "payment_received",
                "channel": "sms",
                "body_template": "Audit test template",
                "is_active": True,
            },
            headers=headers,
        )
        assert res.status_code == 201

        logs_res = await db_session.execute(
            select(AuditLog).where(
                AuditLog.tenant_id == tenant.id,
                AuditLog.resource_type == "notification_templates",
                AuditLog.action == "create",
            )
        )
        logs = logs_res.scalars().all()
        assert len(logs) >= 1

    async def test_audit_log_on_notification_dispatch(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        tenant, _, headers = await _seed_tenant_bursar(db_session, "audit-dispatch")
        year, term, cls, student, guardian = await _seed_academic_structure(db_session, tenant.id)
        await db_session.commit()

        res = await client.post(
            "/api/v1/notifications/send",
            json={
                "student_id": str(student.id),
                "event_type": "fee_reminder",
                "channel": "sms",
                "context": {
                    "guardian_name": guardian.full_name,
                    "student_name": f"{student.first_name} {student.last_name}",
                    "admission_number": student.admission_number,
                    "balance": "10000.00",
                },
                "idempotency_key": "audit-dispatch-1",
            },
            headers=headers,
        )
        assert res.status_code == 201

        logs_res = await db_session.execute(
            select(AuditLog).where(
                AuditLog.tenant_id == tenant.id,
                AuditLog.resource_type == "notification_logs",
                AuditLog.action.in_(["dispatch", "dispatch_failed"]),
            )
        )
        logs = logs_res.scalars().all()
        assert len(logs) >= 1
        # Verify audit log contains relevant fields
        log = logs[0]
        assert log.new_value is not None
        assert "idempotency_key" in log.new_value
        assert log.new_value["idempotency_key"] == "audit-dispatch-1"


class TestNotificationLogsListing:
    """Test notification log listing and filtering."""

    async def test_list_logs_with_filters(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        tenant, _, headers = await _seed_tenant_bursar(db_session, "logs-filter")
        year, term, cls, student, guardian = await _seed_academic_structure(db_session, tenant.id)
        await db_session.commit()

        # Create multiple logs
        for i, event_type in enumerate([
            NotificationEventType.FEE_REMINDER,
            NotificationEventType.PAYMENT_RECEIVED,
            NotificationEventType.REPORT_CARD_PUBLISHED,
        ]):
            await client.post(
                "/api/v1/notifications/send",
                json={
                    "student_id": str(student.id),
                    "event_type": event_type.value,
                    "channel": "sms",
                    "context": {"guardian_name": "Test", "student_name": "Test", "admission_number": "ADM", "balance": "1000"},
                    "idempotency_key": f"filter-test-{i}",
                },
                headers=headers,
            )

        # Filter by event_type
        res = await client.get(
            "/api/v1/notifications/logs",
            params={"event_type": "fee_reminder"},
            headers=headers,
        )
        assert res.status_code == 200
        data = res.json()
        assert data["total"] == 1
        assert data["logs"][0]["event_type"] == "fee_reminder"

        # Filter by status
        res = await client.get(
            "/api/v1/notifications/logs",
            params={"status": "sent"},
            headers=headers,
        )
        assert res.status_code == 200
        data = res.json()
        assert data["total"] == 3
        assert all(l["status"] == "sent" for l in data["logs"])

        # Filter by student_id
        res = await client.get(
            "/api/v1/notifications/logs",
            params={"student_id": str(student.id)},
            headers=headers,
        )
        assert res.status_code == 200
        data = res.json()
        assert data["total"] == 3
        assert all(l["student_id"] == str(student.id) for l in data["logs"])

        # Pagination
        res = await client.get(
            "/api/v1/notifications/logs",
            params={"skip": 1, "limit": 1},
            headers=headers,
        )
        assert res.status_code == 200
        data = res.json()
        assert len(data["logs"]) == 1
        assert data["total"] == 3


class TestNotificationInAppChannel:
    """Test in-app notification channel (no SMS provider needed)."""

    async def test_send_in_app_notification(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        tenant, _, headers = await _seed_tenant_bursar(db_session, "inapp")
        year, term, cls, student, guardian = await _seed_academic_structure(db_session, tenant.id)
        await db_session.commit()

        res = await client.post(
            "/api/v1/notifications/send",
            json={
                "student_id": str(student.id),
                "event_type": "fee_reminder",
                "channel": "in_app",
                "message_body": "In-app test message",
                "idempotency_key": "inapp-test-1",
            },
            headers=headers,
        )
        assert res.status_code == 201
        data = res.json()
        assert data["channel"] == "in_app"
        assert data["status"] == "sent"  # In-app is instant
        assert data["message_body"] == "In-app test message"
