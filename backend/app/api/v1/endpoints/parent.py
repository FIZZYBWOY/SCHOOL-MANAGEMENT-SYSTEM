"""Parent portal endpoints — read-only, guardian-ownership-scoped.

A parent user is linked to a Guardian row via ``guardians.user_id``. Every
endpoint below resolves that guardian and only ever returns data for
students explicitly linked through ``student_guardians`` within the caller's
tenant. The helpers here are also imported by invoice/ledger/notification
endpoints to enforce the same ownership rules on generic read routes.
"""

from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.database import get_db
from app.core.rbac import require_roles
from app.core.security import get_current_tenant
from app.models.guardian import Guardian
from app.models.report_card import ReportCard, ReportCardStatus
from app.models.student import Student
from app.models.student_guardian import StudentGuardian
from app.models.sync import Attendance as AttendanceRecord
from app.models.tenant import Tenant
from app.models.user import User
from app.schemas.invoice import InvoiceWithBalance
from app.schemas.ledger_entry import StudentBalanceResponse
from app.schemas.report_card import ReportCardListResponse, ReportCardResponse
from app.schemas.sync import AttendanceResponse
from app.services.invoice import InvoiceService
from app.services.ledger import LedgerService
from app.services.report_card import ReportCardService

router = APIRouter(prefix="/parents", tags=["parents"])

require_parent = require_roles("parent")

invoice_service = InvoiceService()
ledger_service = LedgerService()
report_card_service = ReportCardService()


# ----------------------------------------------------------------------
# Ownership helpers (shared with other endpoint modules)
# ----------------------------------------------------------------------

async def get_parent_guardian(
    db: AsyncSession, tenant_id: UUID, user_id: UUID
) -> Optional[Guardian]:
    """Return the Guardian row linked to this user account, if any."""
    stmt = select(Guardian).where(
        Guardian.tenant_id == tenant_id,
        Guardian.user_id == user_id,
    )
    return (await db.execute(stmt)).scalar_one_or_none()


async def parent_linked_student_ids(
    db: AsyncSession, tenant_id: UUID, user_id: UUID
) -> set[UUID]:
    """IDs of students linked to the guardian account owned by ``user_id``."""
    stmt = (
        select(StudentGuardian.student_id)
        .join(Guardian, StudentGuardian.guardian_id == Guardian.id)
        .where(
            StudentGuardian.tenant_id == tenant_id,
            Guardian.tenant_id == tenant_id,
            Guardian.user_id == user_id,
        )
    )
    result = await db.execute(stmt)
    return {row[0] for row in result.all()}


async def ensure_parent_student_access(
    db: AsyncSession,
    tenant: Tenant,
    user: User,
    student_id: UUID,
) -> None:
    """Raise 403 unless ``student_id`` is linked to the parent's guardian."""
    linked = await parent_linked_student_ids(db, tenant.id, user.id)
    if student_id not in linked:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not linked to this student.",
        )


async def require_linked_student(
    db: AsyncSession,
    tenant: Tenant,
    user: User,
    student_id: UUID,
) -> Student:
    """Return the Student after verifying guardian ownership."""
    await ensure_parent_student_access(db, tenant, user, student_id)
    stmt = select(Student).where(
        Student.id == student_id,
        Student.tenant_id == tenant.id,
    )
    student = (await db.execute(stmt)).scalar_one_or_none()
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")
    return student


# ----------------------------------------------------------------------
# Response schemas
# ----------------------------------------------------------------------

class ParentChildResponse(BaseModel):
    id: UUID
    first_name: str
    last_name: str
    other_names: Optional[str] = None
    admission_number: str
    class_name: Optional[str] = None
    status: str


class ParentMeResponse(BaseModel):
    guardian_id: UUID
    full_name: str
    relationship_type: str
    phone_number: str
    children: list[ParentChildResponse]


class ParentAttendanceSummary(BaseModel):
    student_id: UUID
    total: int
    counts: dict[str, int]
    records: list[AttendanceResponse]


# ----------------------------------------------------------------------
# Endpoints
# ----------------------------------------------------------------------

@router.get("/me", response_model=ParentMeResponse)
async def get_parent_profile(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_parent),
    tenant: Tenant = Depends(get_current_tenant),
):
    """Return the parent's guardian profile and linked children."""
    guardian = await get_parent_guardian(db, tenant.id, current_user.id)
    if not guardian:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No guardian profile is linked to this account.",
        )

    stmt = (
        select(Student, StudentGuardian)
        .join(StudentGuardian, StudentGuardian.student_id == Student.id)
        .where(
            StudentGuardian.tenant_id == tenant.id,
            StudentGuardian.guardian_id == guardian.id,
            Student.tenant_id == tenant.id,
        )
        .options(selectinload(Student.class_))
    )
    rows = (await db.execute(stmt)).all()

    children = [
        ParentChildResponse(
            id=student.id,
            first_name=student.first_name,
            last_name=student.last_name,
            other_names=student.other_names,
            admission_number=student.admission_number,
            class_name=student.class_.name if student.class_ else None,
            status=student.status.value if hasattr(student.status, "value") else str(student.status),
        )
        for student, _link in rows
    ]

    return ParentMeResponse(
        guardian_id=guardian.id,
        full_name=guardian.full_name,
        relationship_type=guardian.relationship_type,
        phone_number=guardian.phone_number,
        children=children,
    )


@router.get(
    "/me/students/{student_id}/invoices",
    response_model=list[InvoiceWithBalance],
)
async def get_child_invoices(
    student_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_parent),
    tenant: Tenant = Depends(get_current_tenant),
):
    """All invoices with paid/balance for a linked child."""
    await require_linked_student(db, tenant, current_user, student_id)

    invoices = await invoice_service.get_student_invoices(db, tenant.id, student_id)
    result = []
    for invoice in invoices:
        data = await invoice_service.get_invoice_with_balance(db, tenant.id, invoice.id)
        if not data:
            continue
        inv = data["invoice"]
        result.append(
            InvoiceWithBalance(
                id=inv.id,
                tenant_id=inv.tenant_id,
                student_id=inv.student_id,
                fee_structure_id=inv.fee_structure_id,
                invoice_number=inv.invoice_number,
                total_amount=inv.total_amount,
                status=data["status"],
                due_date=inv.due_date,
                created_at=inv.created_at,
                paid_amount=data["paid_amount"],
                balance=data["balance"],
            )
        )
    return result


@router.get(
    "/me/students/{student_id}/balance",
    response_model=StudentBalanceResponse,
)
async def get_child_balance(
    student_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_parent),
    tenant: Tenant = Depends(get_current_tenant),
):
    """Ledger-derived fee balance for a linked child."""
    await require_linked_student(db, tenant, current_user, student_id)
    try:
        return await ledger_service.get_student_balance(db, tenant.id, student_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get(
    "/me/students/{student_id}/attendance",
    response_model=ParentAttendanceSummary,
)
async def get_child_attendance(
    student_id: UUID,
    limit: int = Query(60, ge=1, le=500),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_parent),
    tenant: Tenant = Depends(get_current_tenant),
):
    """Recent attendance records + status counts for a linked child."""
    await require_linked_student(db, tenant, current_user, student_id)

    stmt = (
        select(AttendanceRecord)
        .where(
            AttendanceRecord.tenant_id == tenant.id,
            AttendanceRecord.student_id == student_id,
        )
        .order_by(AttendanceRecord.date.desc())
        .limit(limit)
    )
    records = list((await db.execute(stmt)).scalars().all())

    counts_stmt = (
        select(AttendanceRecord.status, func.count())
        .where(
            AttendanceRecord.tenant_id == tenant.id,
            AttendanceRecord.student_id == student_id,
        )
        .group_by(AttendanceRecord.status)
    )
    counts = {status_value: count for status_value, count in (await db.execute(counts_stmt)).all()}

    return ParentAttendanceSummary(
        student_id=student_id,
        total=len(records),
        counts=counts,
        records=[AttendanceResponse.model_validate(r) for r in records],
    )


@router.get(
    "/me/students/{student_id}/report-cards",
    response_model=ReportCardListResponse,
)
async def get_child_report_cards(
    student_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_parent),
    tenant: Tenant = Depends(get_current_tenant),
):
    """Published report cards only, for a linked child."""
    await require_linked_student(db, tenant, current_user, student_id)

    stmt = (
        select(ReportCard)
        .where(
            ReportCard.tenant_id == tenant.id,
            ReportCard.student_id == student_id,
            ReportCard.status == ReportCardStatus.PUBLISHED,
        )
        .order_by(ReportCard.created_at.desc())
    )
    cards = list((await db.execute(stmt)).scalars().all())

    # Reuse the service's detail loader so nested names/subjects are filled.
    detailed = []
    for card in cards:
        full = await report_card_service.get_with_details(db, tenant.id, card.id)
        detailed.append(full or card)

    return ReportCardListResponse(
        report_cards=[ReportCardResponse.model_validate(c) for c in detailed],
        total=len(detailed),
    )


@router.get(
    "/me/report-cards/{report_card_id}/pdf",
    response_class=StreamingResponse,
)
async def download_child_report_card_pdf(
    report_card_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_parent),
    tenant: Tenant = Depends(get_current_tenant),
):
    """PDF for a published report card belonging to a linked child."""
    from app.api.v1.endpoints.report_card import build_report_card_pdf_response

    report_card = await report_card_service.get_with_details(db, tenant.id, report_card_id)
    if not report_card:
        raise HTTPException(status_code=404, detail="Report card not found")
    if report_card.status != ReportCardStatus.PUBLISHED:
        raise HTTPException(status_code=403, detail="Report card is not published")
    await ensure_parent_student_access(db, tenant, current_user, report_card.student_id)

    return await build_report_card_pdf_response(db, tenant, report_card, report_card_id)
