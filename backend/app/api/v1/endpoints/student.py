from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.database import get_db
from app.core.rbac import require_headteacher_or_above, require_teacher_or_above
from app.core.security import get_current_tenant
from app.models.student import Student
from app.schemas.student import (
    StudentCreate,
    StudentListResponse,
    StudentResponse,
    StudentUpdate,
)
from app.schemas.csv_import import CSVImportResult
from app.services.student import StudentService

router = APIRouter(prefix="/students", tags=["students"])

student_service = StudentService()


def _with_class_name(student: Student) -> Student:
    """Populate the transient class_name attribute for StudentResponse."""
    cls = student.class_
    if cls is not None:
        student.class_name = f"{cls.name} {cls.stream}".strip() if cls.stream else cls.name
    else:
        student.class_name = None
    return student


@router.post("", response_model=StudentResponse, status_code=status.HTTP_201_CREATED)
async def create_student(
    request: Request,
    student_data: StudentCreate,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[UUID, Depends(require_headteacher_or_above)],
    tenant: Annotated[UUID, Depends(get_current_tenant)],
) -> StudentResponse:
    """Create a new student."""
    # Check for duplicate admission number
    existing = await student_service.get_by_admission_number(db, tenant.id, student_data.admission_number)
    if existing:
        raise HTTPException(status_code=400, detail="Admission number already exists in this tenant")

    student = await student_service.create(
        db=db,
        tenant_id=tenant.id,
        actor_id=current_user.id,
        data=student_data.model_dump(),
        ip_address=request.client.host if request.client else None,
    )
    return StudentResponse.model_validate(student)


@router.get("", response_model=StudentListResponse)
async def list_students(
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[UUID, Depends(require_teacher_or_above)],
    tenant: Annotated[UUID, Depends(get_current_tenant)],
    class_id: UUID | None = Query(None),
    status: str | None = Query(None),
    search: str | None = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
) -> StudentListResponse:
    """List students for the current tenant with filters."""
    from sqlalchemy import select
    from app.models.student import StudentStatus

    query = (
        select(Student)
        .where(Student.tenant_id == tenant.id)
        .options(selectinload(Student.class_))
    )
    if class_id:
        query = query.where(Student.class_id == class_id)
    if status:
        query = query.where(Student.status == status)
    if search:
        query = query.where(
            (Student.first_name.ilike(f"%{search}%")) |
            (Student.last_name.ilike(f"%{search}%")) |
            (Student.admission_number.ilike(f"%{search}%"))
        )

    # Get total count
    from sqlalchemy import func
    count_query = select(func.count()).select_from(query.subquery())
    total_result = await db.execute(count_query)
    total = total_result.scalar_one()

    # Get paginated results
    query = query.offset(skip).limit(limit).order_by(Student.last_name, Student.first_name)
    result = await db.execute(query)
    students = result.scalars().all()

    return StudentListResponse(
        students=[
            StudentResponse.model_validate(
                _with_class_name(s)
            )
            for s in students
        ],
        total=total,
        page=(skip // limit) + 1,
        page_size=limit,
    )


@router.get("/{student_id}", response_model=StudentResponse)
async def get_student(
    student_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[UUID, Depends(require_teacher_or_above)],
    tenant: Annotated[UUID, Depends(get_current_tenant)],
) -> StudentResponse:
    """Get a student by ID."""
    student = await student_service.get_by_id(db, tenant.id, student_id)
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")
    return StudentResponse.model_validate(student)


@router.patch("/{student_id}", response_model=StudentResponse)
async def update_student(
    request: Request,
    student_id: UUID,
    student_data: StudentUpdate,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[UUID, Depends(require_headteacher_or_above)],
    tenant: Annotated[UUID, Depends(get_current_tenant)],
) -> StudentResponse:
    """Update a student."""
    update_data = student_data.model_dump(exclude_unset=True)

    # Check for duplicate admission number if being updated
    if "admission_number" in update_data:
        existing = await student_service.get_by_admission_number(db, tenant.id, update_data["admission_number"])
        if existing and existing.id != student_id:
            raise HTTPException(status_code=400, detail="Admission number already exists in this tenant")

    student = await student_service.update(
        db=db,
        tenant_id=tenant.id,
        actor_id=current_user.id,
        id=student_id,
        data=update_data,
        ip_address=request.client.host if request.client else None,
    )
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")
    return StudentResponse.model_validate(student)


@router.delete("/{student_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_student(
    request: Request,
    student_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[UUID, Depends(require_headteacher_or_above)],
    tenant: Annotated[UUID, Depends(get_current_tenant)],
) -> None:
    """Delete a student."""
    deleted = await student_service.delete(
        db=db,
        tenant_id=tenant.id,
        actor_id=current_user.id,
        id=student_id,
        ip_address=request.client.host if request.client else None,
    )
    if not deleted:
        raise HTTPException(status_code=404, detail="Student not found")


@router.post("/import-csv", response_model=CSVImportResult)
async def import_students_csv(
    request: Request,
    file: Annotated[UploadFile, File(description="CSV file with student data")],
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[UUID, Depends(require_headteacher_or_above)],
    tenant: Annotated[UUID, Depends(get_current_tenant)],
) -> CSVImportResult:
    """Import students from CSV file.

    Expected CSV columns:
    - admission_number (required, unique per tenant)
    - first_name (required)
    - last_name (required)
    - other_names (optional)
    - gender (required: male, female, other)
    - date_of_birth (required: YYYY-MM-DD)
    - boarding_status (required: day, boarding)
    - class_id (optional: UUID of existing class in tenant)

    Returns detailed results including row-level errors.
    """
    if not file.filename or not file.filename.endswith(".csv"):
        raise HTTPException(status_code=400, detail="File must be a CSV")

    content = await file.read()
    csv_content = content.decode("utf-8")

    result = await student_service.import_csv(
        db=db,
        tenant_id=tenant.id,
        actor_id=current_user.id,
        csv_content=csv_content,
        ip_address=request.client.host if request.client else None,
    )
    return result