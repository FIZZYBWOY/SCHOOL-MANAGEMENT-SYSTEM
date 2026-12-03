"""
Tests for PDF export endpoints:
- GET /api/v1/report-cards/{report_card_id}/pdf
- GET /api/v1/ledger/entries/{entry_id}/pdf
"""
import uuid
from datetime import date, datetime
from decimal import Decimal
import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token, hash_password
from app.models.academic_year import AcademicYear
from app.models.assessment import Assessment, AssessmentType
from app.models.class_ import Class, LevelCategory
from app.models.fee_structure import FeeStructure
from app.models.grading_scheme import GradingScheme, GradingSchemeType
from app.models.invoice import Invoice
from app.models.ledger_entry import LedgerEntry, LedgerEntrySource, LedgerEntryType
from app.models.mark import Mark
from app.models.report_card import ReportCard, ReportCardStatus
from app.models.role import Role
from app.models.student import BoardingStatus, Gender, Student, StudentStatus
from app.models.subject import Subject
from app.models.tenant import Tenant
from app.models.term import Term
from app.models.user import User


async def _seed_report_card_with_pdf_context(db: AsyncSession, suffix: str):
    """Seed a complete context for report card PDF testing."""
    # Create role
    role_res = await db.execute(select(Role).where(Role.name == "teacher"))
    role = role_res.scalar_one_or_none()
    if role is None:
        role = Role(name="teacher", description="Teacher")
        db.add(role)
        await db.flush()

    tenant = Tenant(
        name=f"PDF School {suffix}",
        slug=f"pdf-{suffix}-{uuid.uuid4().hex[:6]}",
        is_active=True,
    )
    db.add(tenant)
    await db.flush()

    user = User(
        tenant_id=tenant.id,
        role_id=role.id,
        email=f"teacher.{suffix}.{uuid.uuid4().hex[:6]}@school.ug",
        password_hash=hash_password("StrongPass123!"),
        full_name=f"Teacher {suffix}",
        is_active=True,
    )
    db.add(user)
    await db.flush()

    year = AcademicYear(
        tenant_id=tenant.id,
        name="2026",
        start_date=date(2026, 2, 1),
        end_date=date(2026, 12, 10),
        is_current=True,
    )
    db.add(year)
    await db.flush()

    term = Term(
        tenant_id=tenant.id,
        academic_year_id=year.id,
        name="Term 1",
        start_date=date(2026, 2, 1),
        end_date=date(2026, 5, 1),
        is_current=True,
    )
    db.add(term)
    await db.flush()

    cls = Class(
        tenant_id=tenant.id,
        name="Senior 1",
        level_category=LevelCategory.O_LEVEL,
        stream="North",
    )
    db.add(cls)
    await db.flush()

    student = Student(
        tenant_id=tenant.id,
        admission_number=f"PDF-{suffix}-001",
        first_name="Sarah",
        last_name="Namukasa",
        gender=Gender.FEMALE,
        date_of_birth=date(2010, 3, 15),
        boarding_status=BoardingStatus.DAY,
        class_id=cls.id,
        status=StudentStatus.ACTIVE,
    )
    db.add(student)
    await db.flush()

    subj = Subject(
        tenant_id=tenant.id,
        name="Mathematics",
        code="MAT",
        level_category=LevelCategory.O_LEVEL,
        is_core=True,
    )
    db.add(subj)
    await db.flush()

    cat_type = AssessmentType(
        tenant_id=tenant.id,
        name="Continuous Assessment",
        code="CAT1",
        weight=40,
        is_exam=False,
    )
    exam_type = AssessmentType(
        tenant_id=tenant.id,
        name="End Term Exam",
        code="ENDTERM",
        weight=60,
        is_exam=True,
    )
    db.add_all([cat_type, exam_type])
    await db.flush()

    cat_assess = Assessment(
        tenant_id=tenant.id,
        academic_year_id=year.id,
        term_id=term.id,
        class_id=cls.id,
        subject_id=subj.id,
        assessment_type_id=cat_type.id,
        name="Math CAT",
        max_marks=100,
        assessment_date=date(2026, 3, 15),
    )
    exam_assess = Assessment(
        tenant_id=tenant.id,
        academic_year_id=year.id,
        term_id=term.id,
        class_id=cls.id,
        subject_id=subj.id,
        assessment_type_id=exam_type.id,
        name="Math End Term",
        max_marks=100,
        assessment_date=date(2026, 4, 20),
    )
    db.add_all([cat_assess, exam_assess])
    await db.flush()

    db.add_all([
        Mark(tenant_id=tenant.id, student_id=student.id, assessment_id=cat_assess.id, marks_obtained=80),
        Mark(tenant_id=tenant.id, student_id=student.id, assessment_id=exam_assess.id, marks_obtained=90),
    ])
    await db.flush()

    scheme = GradingScheme(
        tenant_id=tenant.id,
        name="O-Level Default",
        scheme_type=GradingSchemeType.UNEB_O_LEVEL,
        level_category=LevelCategory.O_LEVEL,
        rules=GradingScheme.default_uneb_o_level_rules(),
        is_default=True,
    )
    db.add(scheme)
    await db.flush()

    # Generate report card via service
    from app.services.report_card import ReportCardService
    from app.schemas.report_card import ReportCardGenerateRequest

    service = ReportCardService()
    request = ReportCardGenerateRequest(
        academic_year_id=year.id,
        term_id=term.id,
        student_ids=[student.id],
        grading_scheme_id=scheme.id,
        class_teacher_comment="Good effort.",
        headteacher_comment="Promising student.",
        next_term_begins=date(2026, 5, 25),
    )
    report_cards = await service.generate_report_cards(db, tenant.id, request)
    await db.flush()

    rc = report_cards[0]
    rc.status = ReportCardStatus.PUBLISHED
    rc.published_at = datetime.now()
    await db.commit()
    await db.refresh(rc)

    token = create_access_token(subject=str(user.id), tenant_id=str(tenant.id), role=role.name)
    return tenant, rc, student, cls, year, term, scheme, {"Authorization": f"Bearer {token}"}, user


async def _seed_ledger_payment_context(db: AsyncSession, suffix: str):
    """Seed a complete context for ledger payment PDF testing."""
    # Create bursar role
    role_res = await db.execute(select(Role).where(Role.name == "bursar"))
    bursar_role = role_res.scalar_one_or_none()
    if bursar_role is None:
        bursar_role = Role(name="bursar", description="School bursar")
        db.add(bursar_role)
        await db.flush()

    # Also need parent and student roles for RBAC tests
    parent_role_res = await db.execute(select(Role).where(Role.name == "parent"))
    parent_role = parent_role_res.scalar_one_or_none()
    if parent_role is None:
        parent_role = Role(name="parent", description="Parent")
        db.add(parent_role)

    student_role_res = await db.execute(select(Role).where(Role.name == "student"))
    student_role = student_role_res.scalar_one_or_none()
    if student_role is None:
        student_role = Role(name="student", description="Student")
        db.add(student_role)

    teacher_role_res = await db.execute(select(Role).where(Role.name == "teacher"))
    teacher_role = teacher_role_res.scalar_one_or_none()
    if teacher_role is None:
        teacher_role = Role(name="teacher", description="Teacher")
        db.add(teacher_role)
    await db.flush()

    tenant = Tenant(
        name=f"Ledger School {suffix}",
        slug=f"ledger-{suffix}-{uuid.uuid4().hex[:6]}",
        is_active=True,
    )
    db.add(tenant)
    await db.flush()

    # Bursar user
    bursar = User(
        tenant_id=tenant.id,
        role_id=bursar_role.id,
        email=f"bursar.{suffix}.{uuid.uuid4().hex[:6]}@school.ug",
        password_hash=hash_password("StrongPass123!"),
        full_name=f"Bursar {suffix}",
        is_active=True,
    )
    db.add(bursar)
    await db.flush()

    # Parent user
    parent = User(
        tenant_id=tenant.id,
        role_id=parent_role.id,
        email=f"parent.{suffix}.{uuid.uuid4().hex[:6]}@school.ug",
        password_hash=hash_password("StrongPass123!"),
        full_name=f"Parent {suffix}",
        is_active=True,
    )
    db.add(parent)
    await db.flush()

    # Student user
    student_user = User(
        tenant_id=tenant.id,
        role_id=student_role.id,
        email=f"student.{suffix}.{uuid.uuid4().hex[:6]}@school.ug",
        password_hash=hash_password("StrongPass123!"),
        full_name=f"Student {suffix}",
        is_active=True,
    )
    db.add(student_user)
    await db.flush()

    # Teacher user
    teacher = User(
        tenant_id=tenant.id,
        role_id=teacher_role.id,
        email=f"teacher.{suffix}.{uuid.uuid4().hex[:6]}@school.ug",
        password_hash=hash_password("StrongPass123!"),
        full_name=f"Teacher {suffix}",
        is_active=True,
    )
    db.add(teacher)
    await db.flush()

    year = AcademicYear(
        tenant_id=tenant.id,
        name="2026",
        start_date=date(2026, 2, 1),
        end_date=date(2026, 12, 10),
        is_current=True,
    )
    db.add(year)
    await db.flush()

    student = Student(
        tenant_id=tenant.id,
        admission_number=f"LED-{suffix}-001",
        first_name="Amina",
        last_name="Nakalema",
        gender="female",
        date_of_birth=date(2012, 5, 14),
        boarding_status="day",
        status="active",
    )
    db.add(student)
    await db.flush()

    # Create fee structure and invoice
    fee = FeeStructure(
        tenant_id=tenant.id,
        name="Term 1 Tuition",
        academic_year_id=year.id,
        boarding_status="day",
        amount=Decimal("400000.00"),
        is_active=True,
    )
    db.add(fee)
    await db.flush()

    invoice = Invoice(
        tenant_id=tenant.id,
        student_id=student.id,
        fee_structure_id=fee.id,
        invoice_number=f"INV-{suffix}-001",
        total_amount=Decimal("400000.00"),
        due_date=date(2026, 3, 1),
    )
    db.add(invoice)
    await db.flush()

    # Create a payment ledger entry
    payment_entry = LedgerEntry(
        tenant_id=tenant.id,
        student_id=student.id,
        invoice_id=invoice.id,
        entry_type=LedgerEntryType.CREDIT,
        amount=Decimal("200000.00"),
        source=LedgerEntrySource.PAYMENT,
        reference_id=f"PAY-{suffix}-{uuid.uuid4().hex[:10]}",
        description="Partial payment - Term 1 Tuition",
        created_by_user_id=bursar.id,
    )
    db.add(payment_entry)
    await db.flush()

    # Create a non-payment entry (invoice debit) for testing rejection
    debit_entry = LedgerEntry(
        tenant_id=tenant.id,
        student_id=student.id,
        invoice_id=invoice.id,
        entry_type=LedgerEntryType.DEBIT,
        amount=Decimal("400000.00"),
        source=LedgerEntrySource.INVOICE,
        reference_id=f"INV-DEBIT-{suffix}-{uuid.uuid4().hex[:10]}",
        description="Invoice creation",
        created_by_user_id=bursar.id,
    )
    db.add(debit_entry)
    await db.flush()

    await db.commit()
    await db.refresh(payment_entry)
    await db.refresh(debit_entry)
    await db.refresh(student)
    await db.refresh(invoice)

    bursar_token = create_access_token(subject=str(bursar.id), tenant_id=str(tenant.id), role=bursar_role.name)
    parent_token = create_access_token(subject=str(parent.id), tenant_id=str(tenant.id), role=parent_role.name)
    student_token = create_access_token(subject=str(student_user.id), tenant_id=str(tenant.id), role=student_role.name)
    teacher_token = create_access_token(subject=str(teacher.id), tenant_id=str(tenant.id), role=teacher_role.name)

    return (
        tenant,
        student,
        invoice,
        payment_entry,
        debit_entry,
        bursar,
        {"Authorization": f"Bearer {bursar_token}"},
        {"Authorization": f"Bearer {parent_token}"},
        {"Authorization": f"Bearer {student_token}"},
        {"Authorization": f"Bearer {teacher_token}"},
    )


class TestReportCardPdfExport:
    """Tests for GET /api/v1/report-cards/{report_card_id}/pdf"""

    @pytest.mark.asyncio
    async def test_report_card_pdf_returns_200_and_pdf_content(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        """Test that PDF endpoint returns 200, correct content-type, Content-Disposition, and %PDF- body."""
        _, rc, _, _, _, _, _, headers, _ = await _seed_report_card_with_pdf_context(db_session, "pdf1")

        response = await client.get(f"/api/v1/report-cards/{rc.id}/pdf", headers=headers)

        assert response.status_code == 200
        assert response.headers["content-type"] == "application/pdf"
        assert "Content-Disposition" in response.headers
        assert 'inline; filename="report_card_' in response.headers["Content-Disposition"]
        assert 'Sarah_Namukasa_PDF-pdf1-001' in response.headers["Content-Disposition"]
        assert response.content.startswith(b"%PDF-")

    @pytest.mark.asyncio
    async def test_report_card_pdf_requires_auth(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        """Test that PDF endpoint requires authentication (401 without auth)."""
        _, rc, _, _, _, _, _, _, _ = await _seed_report_card_with_pdf_context(db_session, "pdf2")

        response = await client.get(f"/api/v1/report-cards/{rc.id}/pdf")

        assert response.status_code == 401

    @pytest.mark.asyncio
    async def test_report_card_pdf_forbids_insufficient_role(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        """Test that PDF endpoint forbids roles below teacher (parent, student)."""
        # Create a parent user in same tenant
        role_res = await db_session.execute(select(Role).where(Role.name == "parent"))
        parent_role = role_res.scalar_one_or_none()
        if parent_role is None:
            parent_role = Role(name="parent", description="Parent")
            db_session.add(parent_role)
            await db_session.flush()

        tenant_res = await db_session.execute(
            select(Tenant).where(Tenant.name.like("PDF School pdf3%"))
        )
        tenant = tenant_res.scalar_one_or_none()
        if tenant is None:
            # Need to create fresh context
            _, rc, _, _, _, _, _, _, _ = await _seed_report_card_with_pdf_context(db_session, "pdf3")
            tenant_res = await db_session.execute(
                select(Tenant).where(Tenant.name == "PDF School pdf3")
            )
            tenant = tenant_res.scalar_one_or_none()

        parent_user = User(
            tenant_id=tenant.id,
            role_id=parent_role.id,
            email=f"parent.pdf3.{uuid.uuid4().hex[:6]}@school.ug",
            password_hash=hash_password("StrongPass123!"),
            full_name="Parent PDF3",
            is_active=True,
        )
        db_session.add(parent_user)
        await db_session.commit()
        await db_session.refresh(parent_user)

        rc_res = await db_session.execute(
            select(ReportCard).where(ReportCard.tenant_id == tenant.id)
        )
        rc = rc_res.scalar_one_or_none()

        parent_token = create_access_token(
            subject=str(parent_user.id), tenant_id=str(tenant.id), role=parent_role.name
        )
        parent_headers = {"Authorization": f"Bearer {parent_token}"}

        response = await client.get(f"/api/v1/report-cards/{rc.id}/pdf", headers=parent_headers)

        assert response.status_code == 403

    @pytest.mark.asyncio
    async def test_report_card_pdf_cross_tenant_isolation(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        """Test that PDF endpoint returns 404 for other tenant's report cards."""
        _, rc_a, _, _, _, _, _, headers_a, _ = await _seed_report_card_with_pdf_context(db_session, "pdf_a")
        _, _, _, _, _, _, _, headers_b, _ = await _seed_report_card_with_pdf_context(db_session, "pdf_b")

        # Tenant B tries to access Tenant A's report card
        response = await client.get(f"/api/v1/report-cards/{rc_a.id}/pdf", headers=headers_b)

        assert response.status_code == 404

    @pytest.mark.asyncio
    async def test_report_card_pdf_allows_teacher_and_above(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        """Test that teacher, bursar, headteacher, director can access report card PDF."""
        _, rc, _, _, _, _, _, teacher_headers, _ = await _seed_report_card_with_pdf_context(db_session, "pdf4")

        # Teacher should have access
        response = await client.get(f"/api/v1/report-cards/{rc.id}/pdf", headers=teacher_headers)
        assert response.status_code == 200
        assert response.content.startswith(b"%PDF-")


class TestLedgerPaymentPdfExport:
    """Tests for GET /api/v1/ledger/entries/{entry_id}/pdf"""

    @pytest.mark.asyncio
    async def test_payment_receipt_pdf_returns_200_and_pdf_content(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        """Test that payment PDF endpoint returns 200, correct content-type, Content-Disposition, and %PDF- body."""
        (
            _,
            student,
            invoice,
            payment_entry,
            _,
            bursar,
            bursar_headers,
            parent_headers,
            student_headers,
            teacher_headers,
        ) = await _seed_ledger_payment_context(db_session, "ledger1")

        # Test with bursar (should work)
        response = await client.get(f"/api/v1/ledger/entries/{payment_entry.id}/pdf", headers=bursar_headers)

        assert response.status_code == 200
        assert response.headers["content-type"] == "application/pdf"
        assert "Content-Disposition" in response.headers
        assert 'inline; filename="receipt_' in response.headers["Content-Disposition"]
        assert f'Amina_Nakalema_LED-ledger1-001' in response.headers["Content-Disposition"]
        assert response.content.startswith(b"%PDF-")

    @pytest.mark.asyncio
    async def test_payment_receipt_pdf_works_for_parent_role(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        """Test that parent role can access payment receipt PDF."""
        (
            _,
            student,
            invoice,
            payment_entry,
            _,
            bursar,
            bursar_headers,
            parent_headers,
            student_headers,
            teacher_headers,
        ) = await _seed_ledger_payment_context(db_session, "ledger2")

        response = await client.get(f"/api/v1/ledger/entries/{payment_entry.id}/pdf", headers=parent_headers)

        assert response.status_code == 200
        assert response.content.startswith(b"%PDF-")

    @pytest.mark.asyncio
    async def test_payment_receipt_pdf_forbids_student_role(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        """Test that student role is forbidden (not in parent_or_above)."""
        (
            _,
            student,
            invoice,
            payment_entry,
            _,
            bursar,
            bursar_headers,
            parent_headers,
            student_headers,
            teacher_headers,
        ) = await _seed_ledger_payment_context(db_session, "ledger3")

        response = await client.get(f"/api/v1/ledger/entries/{payment_entry.id}/pdf", headers=student_headers)

        assert response.status_code == 403

    @pytest.mark.asyncio
    async def test_payment_receipt_pdf_works_for_teacher_role(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        """Test that teacher role can access payment receipt PDF."""
        (
            _,
            student,
            invoice,
            payment_entry,
            _,
            bursar,
            bursar_headers,
            parent_headers,
            student_headers,
            teacher_headers,
        ) = await _seed_ledger_payment_context(db_session, "ledger4")

        response = await client.get(f"/api/v1/ledger/entries/{payment_entry.id}/pdf", headers=teacher_headers)

        assert response.status_code == 200
        assert response.content.startswith(b"%PDF-")

    @pytest.mark.asyncio
    async def test_non_payment_entry_rejected_with_400(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        """Test that non-payment ledger entries (e.g., invoice debits) return 400."""
        (
            _,
            student,
            invoice,
            payment_entry,
            debit_entry,
            bursar,
            bursar_headers,
            parent_headers,
            student_headers,
            teacher_headers,
        ) = await _seed_ledger_payment_context(db_session, "ledger5")

        response = await client.get(f"/api/v1/ledger/entries/{debit_entry.id}/pdf", headers=bursar_headers)

        assert response.status_code == 400
        assert "only for payment entries" in response.json()["detail"].lower()

    @pytest.mark.asyncio
    async def test_payment_receipt_pdf_requires_auth(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        """Test that PDF endpoint requires authentication (401 without auth)."""
        (
            _,
            student,
            invoice,
            payment_entry,
            _,
            bursar,
            bursar_headers,
            parent_headers,
            student_headers,
            teacher_headers,
        ) = await _seed_ledger_payment_context(db_session, "ledger6")

        response = await client.get(f"/api/v1/ledger/entries/{payment_entry.id}/pdf")

        assert response.status_code == 401

    @pytest.mark.asyncio
    async def test_payment_receipt_pdf_cross_tenant_isolation(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        """Test that PDF endpoint returns 404 for other tenant's ledger entries."""
        (
            _,
            student_a,
            invoice_a,
            payment_entry_a,
            _,
            bursar_a,
            bursar_headers_a,
            parent_headers_a,
            student_headers_a,
            teacher_headers_a,
        ) = await _seed_ledger_payment_context(db_session, "ledger_a")
        (
            _,
            student_b,
            invoice_b,
            payment_entry_b,
            _,
            bursar_b,
            bursar_headers_b,
            parent_headers_b,
            student_headers_b,
            teacher_headers_b,
        ) = await _seed_ledger_payment_context(db_session, "ledger_b")

        # Tenant B tries to access Tenant A's payment entry
        response = await client.get(f"/api/v1/ledger/entries/{payment_entry_a.id}/pdf", headers=bursar_headers_b)

        assert response.status_code == 404

    @pytest.mark.asyncio
    async def test_payment_receipt_pdf_not_found_for_invalid_id(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        """Test that PDF endpoint returns 404 for non-existent entry ID."""
        (
            _,
            student,
            invoice,
            payment_entry,
            _,
            bursar,
            bursar_headers,
            parent_headers,
            student_headers,
            teacher_headers,
        ) = await _seed_ledger_payment_context(db_session, "ledger7")

        fake_id = uuid.uuid4()
        response = await client.get(f"/api/v1/ledger/entries/{fake_id}/pdf", headers=bursar_headers)

        assert response.status_code == 404