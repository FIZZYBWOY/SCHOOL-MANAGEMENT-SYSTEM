from typing import Optional
from uuid import UUID
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.rbac import require_teacher_or_above, require_parent_or_above
from app.core.security import get_current_tenant, get_current_user
from app.models.tenant import Tenant
from app.models.user import User
from app.schemas.sync import (
    SyncPushRequest,
    SyncPushResponse,
    SyncPullRequest,
    SyncPullResponse,
    AttendanceCreate,
    AttendanceUpdate,
    AttendanceResponse,
    AttendanceListResponse,
    BulkAttendanceCreate,
)
from app.services.sync import SyncService

router = APIRouter(prefix="/sync", tags=["sync"])

sync_service = SyncService()


@router.post(
    "/push",
    response_model=SyncPushResponse,
    status_code=status.HTTP_200_OK,
    summary="Push client mutations for offline sync",
)
async def push_mutations(
    request: SyncPushRequest,
    req: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_teacher_or_above),
    tenant: Tenant = Depends(get_current_tenant),
):
    """
    Push a batch of client mutations for offline-first synchronization.

    Each mutation must have a unique client_mutation_id (UUIDv4) for idempotency.
    The server processes mutations in order and returns results for each.
    Supports "mark" and "attendance" entity types with create/update/delete operations.
    """
    ip_address = req.client.host if req.client else None
    result = await sync_service.push_mutations(
        db, tenant.id, current_user.id, request, ip_address
    )
    return result


@router.post(
    "/pull",
    response_model=SyncPullResponse,
    status_code=status.HTTP_200_OK,
    summary="Pull server mutations for offline sync",
)
async def pull_mutations(
    request: SyncPullRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_teacher_or_above),
    tenant: Tenant = Depends(get_current_tenant),
):
    """
    Pull server-side mutations since last sync for offline synchronization.

    Returns processed mutations that other users have made.
    Client should apply these to local IndexedDB.
    """
    result = await sync_service.pull_mutations(db, tenant.id, request)
    return result


# Attendance endpoints
@router.post(
    "/attendance",
    response_model=AttendanceResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create attendance record",
)
async def create_attendance(
    data: AttendanceCreate,
    req: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_teacher_or_above),
    tenant: Tenant = Depends(get_current_tenant),
):
    """Create a single attendance record."""
    ip_address = req.client.host if req.client else None
    attendance = await sync_service.create_attendance_record(
        db, tenant.id, current_user.id, data, ip_address
    )
    await db.commit()
    await db.refresh(attendance)
    return attendance


@router.post(
    "/attendance/bulk",
    response_model=list[AttendanceResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Create multiple attendance records",
)
async def create_attendance_bulk(
    data: BulkAttendanceCreate,
    req: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_teacher_or_above),
    tenant: Tenant = Depends(get_current_tenant),
):
    """Create multiple attendance records at once."""
    ip_address = req.client.host if req.client else None
    created = []
    for attendance_data in data.attendances:
        attendance = await sync_service.create_attendance_record(
            db, tenant.id, current_user.id, attendance_data, ip_address
        )
        created.append(attendance)
    await db.commit()
    for a in created:
        await db.refresh(a)
    return created


@router.get(
    "/attendance",
    response_model=AttendanceListResponse,
    summary="List attendance records",
)
async def list_attendance(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    student_id: Optional[UUID] = Query(None),
    class_id: Optional[UUID] = Query(None),
    date_from: Optional[datetime] = Query(None),
    date_to: Optional[datetime] = Query(None),
    status: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_teacher_or_above),
    tenant: Tenant = Depends(get_current_tenant),
):
    """List attendance records with filters."""
    records, total = await sync_service.list_attendance(
        db,
        tenant.id,
        skip=skip,
        limit=limit,
        student_id=student_id,
        class_id=class_id,
        date_from=date_from,
        date_to=date_to,
        status=status,
    )
    return AttendanceListResponse(attendance=records, total=total)


@router.get(
    "/attendance/{attendance_id}",
    response_model=AttendanceResponse,
    summary="Get attendance record by ID",
)
async def get_attendance(
    attendance_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_teacher_or_above),
    tenant: Tenant = Depends(get_current_tenant),
):
    """Get a single attendance record by ID."""
    attendance = await sync_service.get_attendance(db, tenant.id, attendance_id)
    if not attendance:
        raise HTTPException(status_code=404, detail="Attendance record not found")
    return attendance


@router.patch(
    "/attendance/{attendance_id}",
    response_model=AttendanceResponse,
    summary="Update attendance record",
)
async def update_attendance(
    attendance_id: UUID,
    data: AttendanceUpdate,
    req: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_teacher_or_above),
    tenant: Tenant = Depends(get_current_tenant),
):
    """Update an attendance record."""
    ip_address = req.client.host if req.client else None
    attendance = await sync_service.update_attendance_record(
        db, tenant.id, attendance_id, data, current_user.id, ip_address
    )
    if not attendance:
        raise HTTPException(status_code=404, detail="Attendance record not found")
    await db.commit()
    await db.refresh(attendance)
    return attendance


@router.delete(
    "/attendance/{attendance_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete attendance record",
)
async def delete_attendance(
    attendance_id: UUID,
    req: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_teacher_or_above),
    tenant: Tenant = Depends(get_current_tenant),
):
    """Delete an attendance record."""
    ip_address = req.client.host if req.client else None
    success = await sync_service.delete_attendance_record(
        db, tenant.id, attendance_id, current_user.id, ip_address
    )
    if not success:
        raise HTTPException(status_code=404, detail="Attendance record not found")
    await db.commit()