import uuid
from datetime import date, timedelta
from decimal import Decimal
import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.academic_year import AcademicYear
from app.models.audit_log import AuditLog
from app.models.fee_structure import FeeStructure
from app.models.invoice import Invoice
from app.models.ledger_entry import LedgerEntry
from app.models.payment_webhook import PaymentWebhook
from app.models.role import Role
from app.models.student import Student
from app.models.tenant import Tenant
from app.models.user import User
from app.core.security import create_access_token, hash_password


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


async def _seed_year_and_student(db: AsyncSession, tenant_id, adm_no: str):
    year = AcademicYear(
        tenant_id=tenant_id,
        name="2026",
        start_date=date(2026, 2, 1),
        end_date=date(2026, 12, 10),
        is_current=True,
    )
    db.add(year)
    await db.flush()

    student = Student(
        tenant_id=tenant_id,
        admission_number=adm_no,
        first_name="Amina",
        last_name="Nakalema",
        gender="female",
        date_of_birth=date(2012, 5, 14),
        boarding_status="day",
        status="active",
    )
    db.add(student)
    await db.flush()
    return year, student


class TestBillingTenantIsolation:
    async def test_fee_structures_and_invoices_scoped_to_tenant(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        tenant_a, _, headers_a = await _seed_tenant_bursar(db_session, "a")
        tenant_b, _, headers_b = await _seed_tenant_bursar(db_session, "b")
        year_a, student_a = await _seed_year_and_student(db_session, tenant_a.id, "ADM-001")
        await db_session.commit()

        fee_payload = {
            "name": "Term 1 Tuition",
            "academic_year_id": str(year_a.id),
            "boarding_status": "day",
            "amount": "500000.00",
            "is_active": True,
        }
        create_fee = await client.post("/api/v1/fee-structures", json=fee_payload, headers=headers_a)
        assert create_fee.status_code in (200, 201)
        fee_id = create_fee.json()["id"]

        list_b = await client.get("/api/v1/fee-structures", headers=headers_b)
        assert list_b.status_code == 200
        assert all(item["id"] != fee_id for item in list_b.json() if isinstance(list_b.json(), list))

        invoice_payload = {
            "student_id": str(student_a.id),
            "fee_structure_id": fee_id,
            "due_date": str(date.today() + timedelta(days=30)),
        }
        create_inv = await client.post("/api/v1/invoices", json=invoice_payload, headers=headers_a)
        assert create_inv.status_code in (200, 201)
        inv_id = create_inv.json()["id"]

        cross_inv = await client.get(f"/api/v1/invoices/{inv_id}", headers=headers_b)
        assert cross_inv.status_code in (403, 404)


class TestLedgerAndWebhookIdempotency:
    async def test_balance_computation_and_duplicate_webhook_ignored(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        tenant, _, headers = await _seed_tenant_bursar(db_session, "ledger")
        year, student = await _seed_year_and_student(db_session, tenant.id, "ADM-101")
        await db_session.commit()

        fee_res = await client.post(
            "/api/v1/fee-structures",
            json={
                "name": "Boarding Fees",
                "academic_year_id": str(year.id),
                "boarding_status": "day",
                "amount": "400000.00",
                "is_active": True,
            },
            headers=headers,
        )
        assert fee_res.status_code in (200, 201)

        inv_res = await client.post(
            "/api/v1/invoices",
            json={
                "student_id": str(student.id),
                "fee_structure_id": fee_res.json()["id"],
                "due_date": str(date.today() + timedelta(days=14)),
            },
            headers=headers,
        )
        assert inv_res.status_code in (200, 201)

        webhook_body = {
            "tenant_id": str(tenant.id),
            "provider": "mtn_momo",
            "external_tx_id": f"TX-{uuid.uuid4().hex[:10]}",
            "student_admission_number": "ADM-101",
            "amount": "150000.00",
            "payload": {"status": "SUCCESS", "currency": "UGX"},
        }

        first_hook = await client.post("/api/v1/payments/webhook", json=webhook_body)
        assert first_hook.status_code in (200, 201)

        duplicate_hook = await client.post("/api/v1/payments/webhook", json=webhook_body)
        assert duplicate_hook.status_code in (200, 201, 409)

        entries_res = await db_session.execute(
            select(LedgerEntry).where(
                LedgerEntry.tenant_id == tenant.id,
                LedgerEntry.student_id == student.id,
            )
        )
        entries = entries_res.scalars().all()
        debits = sum(Decimal(str(e.amount)) for e in entries if e.entry_type == "debit")
        credits = sum(Decimal(str(e.amount)) for e in entries if e.entry_type == "credit")

        assert debits == Decimal("400000.00")
        assert credits == Decimal("150000.00")
        assert debits - credits == Decimal("250000.00")


class TestBillingAuditLogs:
    async def test_audit_log_recorded_on_fee_mutation(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        tenant, _, headers = await _seed_tenant_bursar(db_session, "audit")
        year, _ = await _seed_year_and_student(db_session, tenant.id, "ADM-201")
        await db_session.commit()

        res = await client.post(
            "/api/v1/fee-structures",
            json={
                "name": "Development Levy",
                "academic_year_id": str(year.id),
                "amount": "100000.00",
                "is_active": True,
            },
            headers=headers,
        )
        assert res.status_code in (200, 201)

        logs_res = await db_session.execute(
            select(AuditLog).where(AuditLog.tenant_id == tenant.id)
        )
        logs = logs_res.scalars().all()
        assert len(logs) >= 1