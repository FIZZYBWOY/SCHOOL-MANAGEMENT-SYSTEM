from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.rbac import require_headteacher_or_above, require_teacher_or_above
from app.core.security import get_current_tenant
from app.models.guardian import Guardian
from app.models.student_guardian import StudentGuardian
from app.schemas.guardian import (
    GuardianCreate,
    GuardianResponse,
    GuardianUpdate,
    StudentGuardianLink,
    StudentGuardianResponse,
)
from app.services.guardian import GuardianService

router = APIRouter(prefix="/guardians", tags=["guardians"])

guardian_service = GuardianService()


@router.post("", response_model=GuardianResponse, status_code=status.HTTP_201_CREATED)
async def create_guardian(
    request: Request,
    guardian_data: GuardianCreate,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[UUID, Depends(require_headteacher_or_above)],
    tenant: Annotated[UUID, Depends(get_current_tenant)],
) -> GuardianResponse:
    """Create a new guardian."""
    # Check for duplicate phone number
    existing = await guardian_service.get_by_phone(db, tenant.id, guardian_data.phone_number)
    if existing:
        raise HTTPException(status_code=400, detail="Phone number already exists in this tenant")

    guardian = await guardian_service.create(
        db=db,
        tenant_id=tenant.id,
        actor_id=current_user.id,
        data=guardian_data.model_dump(),
        ip_address=request.client.host if request.client else None,
    )
    return GuardianResponse.model_validate(guardian)


@router.get("", response_model=list[GuardianResponse])
async def list_guardians(
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[UUID, Depends(require_teacher_or_above)],
    tenant: Annotated[UUID, Depends(get_current_tenant)],
    search: str | None = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
) -> list[GuardianResponse]:
    """List guardians for the current tenant."""
    from sqlalchemy import select
    query = select(Guardian).where(Guardian.tenant_id == tenant.id)
    if search:
        query = query.where(
            (Guardian.full_name.ilike(f"%{search}%")) |
            (Guardian.phone_number.ilike(f"%{search}%")) |
            (Guardian.email.ilike(f"%{search}%"))
        )
    query = query.offset(skip).limit(limit).order_by(Guardian.full_name)
    result = await db.execute(query)
    guardians = result.scalars().all()
    return [GuardianResponse.model_validate(g) for g in guardians]


@router.get("/{guardian_id}", response_model=GuardianResponse)
async def get_guardian(
    guardian_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[UUID, Depends(require_teacher_or_above)],
    tenant: Annotated[UUID, Depends(get_current_tenant)],
) -> GuardianResponse:
    """Get a guardian by ID."""
    guardian = await guardian_service.get_by_id(db, tenant.id, guardian_id)
    if not guardian:
        raise HTTPException(status_code=404, detail="Guardian not found")
    return GuardianResponse.model_validate(guardian)


@router.get("/{guardian_id}/students", response_model=list[StudentGuardianResponse])
async def get_guardian_students(
    guardian_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[UUID, Depends(require_teacher_or_above)],
    tenant: Annotated[UUID, Depends(get_current_tenant)],
) -> list[StudentGuardianResponse]:
    """Get students linked to a guardian."""
    from app.models.student import Student
    from app.schemas.guardian import StudentGuardianResponse

    # Verify guardian exists
    guardian = await guardian_service.get_by_id(db, tenant.id, guardian_id)
    if not guardian:
        raise HTTPException(status_code=404, detail="Guardian not found")

    # Get linked students
    result = await db.execute(
        select(StudentGuardian, Student)
        .join(Student, StudentGuardian.student_id == Student.id)
        .where(
            StudentGuardian.tenant_id == tenant.id,
            StudentGuardian.guardian_id == guardian_id,
        )
    )
    rows = result.all()
    return [
        StudentGuardianResponse(
            id=str(sg.id),
            tenant_id=str(sg.tenant_id),
            student_id=str(sg.student_id),
            guardian_id=str(sg.guardian_id),
            is_primary_contact=sg.is_primary_contact,
            created_at=sg.created_at.isoformat(),
            guardian=None,
        )
        for sg, student in rows
    ]


@router.get("/student/{student_id}", response_model=list[StudentGuardianResponse])
async def get_student_guardians(
    student_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[UUID, Depends(require_teacher_or_above)],
    tenant: Annotated[UUID, Depends(get_current_tenant)],
) -> list[StudentGuardianResponse]:
    """Get guardians linked to a student."""
    from app.models.student import Student

    student = (
        await db.execute(
            select(Student).where(
                Student.id == student_id,
                Student.tenant_id == tenant.id,
            )
        )
    ).scalar_one_or_none()
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")

    result = await db.execute(
        select(StudentGuardian, Guardian)
        .join(Guardian, StudentGuardian.guardian_id == Guardian.id)
        .where(
            StudentGuardian.tenant_id == tenant.id,
            StudentGuardian.student_id == student_id,
        )
    )
    return [
        StudentGuardianResponse(
            id=str(sg.id),
            tenant_id=str(sg.tenant_id),
            student_id=str(sg.student_id),
            guardian_id=str(sg.guardian_id),
            is_primary_contact=sg.is_primary_contact,
            created_at=sg.created_at.isoformat(),
            guardian=GuardianResponse.model_validate(guardian),
        )
        for sg, guardian in result.all()
    ]


@router.patch("/{guardian_id}", response_model=GuardianResponse)
async def update_guardian(
    request: Request,
    guardian_id: UUID,
    guardian_data: GuardianUpdate,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[UUID, Depends(require_headteacher_or_above)],
    tenant: Annotated[UUID, Depends(get_current_tenant)],
) -> GuardianResponse:
    """Update a guardian."""
    update_data = guardian_data.model_dump(exclude_unset=True)

    # Check for duplicate phone number if being updated
    if "phone_number" in update_data:
        existing = await guardian_service.get_by_phone(db, tenant.id, update_data["phone_number"])
        if existing and existing.id != guardian_id:
            raise HTTPException(status_code=400, detail="Phone number already exists in this tenant")

    guardian = await guardian_service.update(
        db=db,
        tenant_id=tenant.id,
        actor_id=current_user.id,
        id=guardian_id,
        data=update_data,
        ip_address=request.client.host if request.client else None,
    )
    if not guardian:
        raise HTTPException(status_code=404, detail="Guardian not found")
    return GuardianResponse.model_validate(guardian)


@router.delete("/{guardian_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_guardian(
    request: Request,
    guardian_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[UUID, Depends(require_headteacher_or_above)],
    tenant: Annotated[UUID, Depends(get_current_tenant)],
) -> None:
    """Delete a guardian."""
    deleted = await guardian_service.delete(
        db=db,
        tenant_id=tenant.id,
        actor_id=current_user.id,
        id=guardian_id,
        ip_address=request.client.host if request.client else None,
    )
    if not deleted:
        raise HTTPException(status_code=404, detail="Guardian not found")


@router.post("/link", response_model=StudentGuardianResponse, status_code=status.HTTP_201_CREATED)
async def link_student_guardian(
    request: Request,
    link_data: StudentGuardianLink,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[UUID, Depends(require_headteacher_or_above)],
    tenant: Annotated[UUID, Depends(get_current_tenant)],
) -> StudentGuardianResponse:
    """Link a student to a guardian."""
    link = await guardian_service.link_student(
        db=db,
        tenant_id=tenant.id,
        actor_id=current_user.id,
        student_id=link_data.student_id,
        guardian_id=link_data.guardian_id,
        is_primary_contact=link_data.is_primary_contact,
        ip_address=request.client.host if request.client else None,
    )
    if not link:
        raise HTTPException(status_code=404, detail="Student or guardian not found in this tenant")

    # Fetch guardian for response
    guardian = await guardian_service.get_by_id(db, tenant.id, link_data.guardian_id)
    return StudentGuardianResponse(
        id=str(link.id),
        tenant_id=str(link.tenant_id),
        student_id=str(link.student_id),
        guardian_id=str(link.guardian_id),
        is_primary_contact=link.is_primary_contact,
        created_at=link.created_at.isoformat(),
        guardian=GuardianResponse.model_validate(guardian) if guardian else None,
    )


@router.delete("/link/{student_id}/{guardian_id}", status_code=status.HTTP_204_NO_CONTENT)
async def unlink_student_guardian(
    request: Request,
    student_id: UUID,
    guardian_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[UUID, Depends(require_headteacher_or_above)],
    tenant: Annotated[UUID, Depends(get_current_tenant)],
) -> None:
    """Unlink a student from a guardian."""
    unlinked = await guardian_service.unlink_student(
        db=db,
        tenant_id=tenant.id,
        actor_id=current_user.id,
        student_id=student_id,
        guardian_id=guardian_id,
        ip_address=request.client.host if request.client else None,
    )
    if not unlinked:
        raise HTTPException(status_code=404, detail="Link not found")