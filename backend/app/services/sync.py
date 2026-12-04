import json
import logging
from typing import Optional
from uuid import UUID
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import select, func, and_, or_, desc
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.sync import SyncMutation, Attendance
from app.models.mark import Mark
from app.models.student import Student
from app.models.class_ import Class
from app.models.user import User
from app.schemas.sync import (
    SyncMutationCreate,
    SyncMutationResponse,
    SyncPushRequest,
    SyncPushResponse,
    SyncPullRequest,
    SyncPullResponse,
    AttendanceCreate,
    AttendanceUpdate,
    AttendanceResponse,
)
from app.services.base import TenantScopedService
from app.services.audit import log_audit
from app.services.mark import MarkService

logger = logging.getLogger(__name__)


def _coerce_uuid(value) -> UUID:
    return value if isinstance(value, UUID) else UUID(str(value))


def _coerce_datetime(value) -> datetime:
    if isinstance(value, datetime):
        return value
    return datetime.fromisoformat(str(value).replace("Z", "+00:00"))


class SyncService(TenantScopedService[SyncMutation]):
    def __init__(self):
        super().__init__(SyncMutation)
        self.mark_service = MarkService()

    async def push_mutations(
        self,
        db: AsyncSession,
        tenant_id: UUID,
        user_id: UUID,
        request: SyncPushRequest,
        ip_address: Optional[str] = None,
    ) -> SyncPushResponse:
        """
        Process a batch of client mutations for offline sync.
        Each mutation is processed idempotently by client_mutation_id.
        """
        results = []
        processed = 0
        failed = 0

        for mutation_data in request.mutations:
            try:
                result = await self._process_mutation(
                    db, tenant_id, user_id, mutation_data, ip_address
                )
                results.append(result)
                if result.processed:
                    processed += 1
                else:
                    failed += 1
            except Exception as e:
                logger.exception("Error processing mutation %s", mutation_data.client_mutation_id)
                failed += 1
                # If a record already exists for this client_mutation_id (e.g. a
                # previous attempt in this batch), return it instead of inserting
                # a duplicate that would violate the unique constraint.
                try:
                    existing = (
                        await db.execute(
                            select(SyncMutation).where(
                                SyncMutation.tenant_id == tenant_id,
                                SyncMutation.client_mutation_id == mutation_data.client_mutation_id,
                            )
                        )
                    ).scalar_one_or_none()
                except Exception:
                    existing = None
                if existing is not None:
                    results.append(SyncMutationResponse.model_validate(existing))
                    continue
                # Create a failed mutation record
                sync_mutation = SyncMutation(
                    tenant_id=tenant_id,
                    user_id=user_id,
                    client_mutation_id=mutation_data.client_mutation_id,
                    entity_type=mutation_data.entity_type,
                    entity_id=mutation_data.entity_id,
                    operation=mutation_data.operation,
                    payload=json.dumps(mutation_data.payload),
                    client_timestamp=mutation_data.client_timestamp,
                    processed=False,
                    error_message=str(e),
                )
                db.add(sync_mutation)
                await db.flush()
                await db.refresh(sync_mutation)
                results.append(SyncMutationResponse.model_validate(sync_mutation))

        await db.commit()
        return SyncPushResponse(processed=processed, failed=failed, results=results)

    async def _process_mutation(
        self,
        db: AsyncSession,
        tenant_id: UUID,
        user_id: UUID,
        mutation_data: SyncMutationCreate,
        ip_address: Optional[str] = None,
    ) -> SyncMutationResponse:
        """Process a single mutation based on entity type and operation."""
        # Check if already processed (idempotency by client_mutation_id)
        stmt = select(SyncMutation).where(
            SyncMutation.tenant_id == tenant_id,
            SyncMutation.client_mutation_id == mutation_data.client_mutation_id,
        )
        result = await db.execute(stmt)
        existing = result.scalar_one_or_none()

        if existing:
            # Already processed, return existing result
            return SyncMutationResponse.model_validate(existing)

        if mutation_data.entity_type == "mark":
            return await self._process_mark_mutation(
                db, tenant_id, user_id, mutation_data, ip_address
            )
        elif mutation_data.entity_type == "attendance":
            return await self._process_attendance_mutation(
                db, tenant_id, user_id, mutation_data, ip_address
            )
        else:
            raise ValueError(f"Unknown entity type: {mutation_data.entity_type}")

    async def _process_mark_mutation(
        self,
        db: AsyncSession,
        tenant_id: UUID,
        user_id: UUID,
        mutation_data: SyncMutationCreate,
        ip_address: Optional[str] = None,
    ) -> SyncMutationResponse:
        """Process a mark mutation (create/update/delete)."""
        from app.schemas.mark import MarkEntryRequest

        payload = mutation_data.payload
        client_mutation_id = mutation_data.client_mutation_id
        client_timestamp = mutation_data.client_timestamp

        # Create sync mutation record
        sync_mutation = SyncMutation(
            tenant_id=tenant_id,
            user_id=user_id,
            client_mutation_id=client_mutation_id,
            entity_type="mark",
            entity_id=mutation_data.entity_id,
            operation=mutation_data.operation,
            payload=json.dumps(payload),
            client_timestamp=client_timestamp,
            processed=False,
        )
        db.add(sync_mutation)
        await db.flush()

        try:
            async with db.begin_nested():
                if mutation_data.operation == "delete":
                    # Soft delete not implemented for marks - log and mark as failed
                    sync_mutation.processed = False
                    sync_mutation.error_message = "Delete operation not supported for marks"
                else:
                    # Convert payload to MarkEntryRequest
                    mark_data = MarkEntryRequest(
                        student_id=_coerce_uuid(payload["student_id"]),
                        assessment_id=_coerce_uuid(payload["assessment_id"]) if payload.get("assessment_id") else None,
                        marks_obtained=Decimal(str(payload["marks_obtained"])) if payload.get("marks_obtained") is not None else None,
                        grade=payload.get("grade"),
                        grade_points=Decimal(str(payload["grade_points"])) if payload.get("grade_points") is not None else None,
                        competency_level=payload.get("competency_level"),
                        teacher_comment=payload.get("teacher_comment"),
                        client_mutation_id=client_mutation_id,
                        client_timestamp=client_timestamp,
                    )

                    mark = await self.mark_service.create_or_update_mark(
                        db, tenant_id, mark_data, actor_id=user_id, ip_address=ip_address
                    )

                    sync_mutation.entity_id = mark.id
                    sync_mutation.result_entity_id = mark.id
                    sync_mutation.processed = True

                await db.flush()
            await db.refresh(sync_mutation)
            return SyncMutationResponse.model_validate(sync_mutation)

        except Exception as e:
            sync_mutation.processed = False
            sync_mutation.error_message = str(e)
            sync_mutation.result_entity_id = None
            await db.flush()
            await db.refresh(sync_mutation)
            return SyncMutationResponse.model_validate(sync_mutation)

    async def _process_attendance_mutation(
        self,
        db: AsyncSession,
        tenant_id: UUID,
        user_id: UUID,
        mutation_data: SyncMutationCreate,
        ip_address: Optional[str] = None,
    ) -> SyncMutationResponse:
        """Process an attendance mutation (create/update/delete)."""
        payload = mutation_data.payload
        client_mutation_id = mutation_data.client_mutation_id
        client_timestamp = mutation_data.client_timestamp

        # Create sync mutation record
        sync_mutation = SyncMutation(
            tenant_id=tenant_id,
            user_id=user_id,
            client_mutation_id=client_mutation_id,
            entity_type="attendance",
            entity_id=mutation_data.entity_id,
            operation=mutation_data.operation,
            payload=json.dumps(payload),
            client_timestamp=client_timestamp,
            processed=False,
        )
        db.add(sync_mutation)
        await db.flush()

        try:
            async with db.begin_nested():
                if mutation_data.operation == "create":
                    attendance = await self._create_attendance(
                        db, tenant_id, user_id, payload, client_mutation_id, client_timestamp, ip_address
                    )
                    sync_mutation.entity_id = attendance.id
                    sync_mutation.result_entity_id = attendance.id
                    sync_mutation.processed = True

                elif mutation_data.operation == "update":
                    attendance = await self._update_attendance(
                        db, tenant_id, _coerce_uuid(mutation_data.entity_id) if mutation_data.entity_id else None, payload, ip_address
                    )
                    sync_mutation.entity_id = attendance.id
                    sync_mutation.result_entity_id = attendance.id
                    sync_mutation.processed = True

                elif mutation_data.operation == "delete":
                    success = await self._delete_attendance(db, tenant_id, _coerce_uuid(mutation_data.entity_id) if mutation_data.entity_id else None, ip_address)
                    if success:
                        sync_mutation.processed = True
                    else:
                        sync_mutation.processed = False
                        sync_mutation.error_message = "Attendance record not found"

                else:
                    sync_mutation.processed = False
                    sync_mutation.error_message = f"Unknown operation: {mutation_data.operation}"

                await db.flush()
            await db.refresh(sync_mutation)
            return SyncMutationResponse.model_validate(sync_mutation)

        except Exception as e:
            sync_mutation.processed = False
            sync_mutation.error_message = str(e)
            sync_mutation.result_entity_id = None
            await db.flush()
            await db.refresh(sync_mutation)
            return SyncMutationResponse.model_validate(sync_mutation)

    async def _create_attendance(
        self,
        db: AsyncSession,
        tenant_id: UUID,
        user_id: UUID,
        payload: dict,
        client_mutation_id: Optional[UUID],
        client_timestamp: Optional[datetime],
        ip_address: Optional[str] = None,
    ) -> Attendance:
        """Create an attendance record (idempotent by client_mutation_id)."""
        student_id = _coerce_uuid(payload["student_id"])
        class_id = _coerce_uuid(payload["class_id"])
        att_date = _coerce_datetime(payload["date"])

        # Check for existing by client_mutation_id
        if client_mutation_id:
            stmt = select(Attendance).where(
                Attendance.tenant_id == tenant_id,
                Attendance.client_mutation_id == client_mutation_id,
            )
            result = await db.execute(stmt)
            existing = result.scalar_one_or_none()
            if existing:
                return existing

        # Check for existing by student+date (unique constraint)
        stmt = select(Attendance).where(
            Attendance.tenant_id == tenant_id,
            Attendance.student_id == student_id,
            Attendance.date == att_date,
        )
        result = await db.execute(stmt)
        existing = result.scalar_one_or_none()

        if existing:
            # Update existing
            old_value = {"status": existing.status, "notes": existing.notes}
            existing.status = payload["status"]
            existing.notes = payload.get("notes")
            existing.recorded_by_id = user_id
            existing.client_mutation_id = client_mutation_id
            existing.client_timestamp = client_timestamp
            await db.flush()

            await log_audit(
                db=db,
                tenant_id=tenant_id,
                actor_id=user_id,
                action="update",
                resource_type="attendance",
                resource_id=existing.id,
                old_value=old_value,
                new_value={"status": existing.status, "notes": existing.notes},
                ip_address=ip_address,
            )
            return existing

        # Create new
        attendance = Attendance(
            tenant_id=tenant_id,
            student_id=student_id,
            class_id=class_id,
            date=att_date,
            status=payload["status"],
            notes=payload.get("notes"),
            recorded_by_id=user_id,
            client_mutation_id=client_mutation_id,
            client_timestamp=client_timestamp,
        )
        db.add(attendance)
        await db.flush()

        await log_audit(
            db=db,
            tenant_id=tenant_id,
            actor_id=user_id,
            action="create",
            resource_type="attendance",
            resource_id=attendance.id,
            new_value={
                "student_id": str(attendance.student_id),
                "class_id": str(attendance.class_id),
                "date": attendance.date.isoformat(),
                "status": attendance.status,
                "notes": attendance.notes,
            },
            ip_address=ip_address,
        )
        return attendance

    async def _update_attendance(
        self,
        db: AsyncSession,
        tenant_id: UUID,
        attendance_id: UUID,
        payload: dict,
        ip_address: Optional[str] = None,
    ) -> Attendance:
        """Update an attendance record."""
        stmt = select(Attendance).where(
            Attendance.tenant_id == tenant_id,
            Attendance.id == attendance_id,
        )
        result = await db.execute(stmt)
        attendance = result.scalar_one_or_none()

        if not attendance:
            raise ValueError("Attendance record not found")

        old_value = {"status": attendance.status, "notes": attendance.notes}

        if "status" in payload:
            attendance.status = payload["status"]
        if "notes" in payload:
            attendance.notes = payload["notes"]

        await db.flush()

        await log_audit(
            db=db,
            tenant_id=tenant_id,
            actor_id=attendance.recorded_by_id,
            action="update",
            resource_type="attendance",
            resource_id=attendance.id,
            old_value=old_value,
            new_value={"status": attendance.status, "notes": attendance.notes},
            ip_address=ip_address,
        )
        return attendance

    async def _delete_attendance(
        self,
        db: AsyncSession,
        tenant_id: UUID,
        attendance_id: UUID,
        ip_address: Optional[str] = None,
    ) -> bool:
        """Delete an attendance record."""
        stmt = select(Attendance).where(
            Attendance.tenant_id == tenant_id,
            Attendance.id == attendance_id,
        )
        result = await db.execute(stmt)
        attendance = result.scalar_one_or_none()

        if not attendance:
            return False

        old_value = {
            "student_id": str(attendance.student_id),
            "class_id": str(attendance.class_id),
            "date": attendance.date.isoformat(),
            "status": attendance.status,
            "notes": attendance.notes,
        }

        await db.delete(attendance)
        await db.flush()

        await log_audit(
            db=db,
            tenant_id=tenant_id,
            actor_id=attendance.recorded_by_id,
            action="delete",
            resource_type="attendance",
            resource_id=attendance_id,
            old_value=old_value,
            ip_address=ip_address,
        )
        return True

    async def pull_mutations(
        self,
        db: AsyncSession,
        tenant_id: UUID,
        request: SyncPullRequest,
    ) -> SyncPullResponse:
        """
        Pull mutations for sync (server-side changes since last sync).
        Returns mutations that other users made that this client needs to know about.
        """
        stmt = select(SyncMutation).where(
            SyncMutation.tenant_id == tenant_id,
            SyncMutation.processed == True,
        )

        if request.since:
            stmt = stmt.where(SyncMutation.server_timestamp > request.since)

        if request.entity_types:
            stmt = stmt.where(SyncMutation.entity_type.in_(request.entity_types))

        stmt = stmt.order_by(SyncMutation.server_timestamp.asc()).limit(request.limit + 1)
        result = await db.execute(stmt)
        mutations = result.scalars().all()

        has_more = len(mutations) > request.limit
        if has_more:
            mutations = mutations[:request.limit]

        latest_timestamp = None
        if mutations:
            latest_timestamp = max(m.server_timestamp for m in mutations)

        return SyncPullResponse(
            mutations=[SyncMutationResponse.model_validate(m) for m in mutations],
            has_more=has_more,
            latest_timestamp=latest_timestamp,
        )

    async def get_attendance(
        self,
        db: AsyncSession,
        tenant_id: UUID,
        attendance_id: UUID,
    ) -> Optional[Attendance]:
        stmt = select(Attendance).where(
            Attendance.tenant_id == tenant_id,
            Attendance.id == attendance_id,
        )
        result = await db.execute(stmt)
        return result.scalar_one_or_none()

    async def list_attendance(
        self,
        db: AsyncSession,
        tenant_id: UUID,
        *,
        skip: int = 0,
        limit: int = 100,
        student_id: Optional[UUID] = None,
        class_id: Optional[UUID] = None,
        date_from: Optional[datetime] = None,
        date_to: Optional[datetime] = None,
        status: Optional[str] = None,
    ) -> tuple[list[Attendance], int]:
        stmt = select(Attendance).where(Attendance.tenant_id == tenant_id)

        if student_id:
            stmt = stmt.where(Attendance.student_id == student_id)
        if class_id:
            stmt = stmt.where(Attendance.class_id == class_id)
        if date_from:
            stmt = stmt.where(Attendance.date >= date_from)
        if date_to:
            stmt = stmt.where(Attendance.date <= date_to)
        if status:
            stmt = stmt.where(Attendance.status == status)

        count_stmt = select(func.count()).select_from(stmt.subquery())
        total = (await db.execute(count_stmt)).scalar_one()

        stmt = stmt.order_by(desc(Attendance.date)).offset(skip).limit(limit)
        result = await db.execute(stmt)
        records = result.scalars().all()

        return list(records), total

    async def create_attendance_record(
        self,
        db: AsyncSession,
        tenant_id: UUID,
        user_id: UUID,
        data: AttendanceCreate,
        ip_address: Optional[str] = None,
    ) -> Attendance:
        """Create attendance record via API."""
        return await self._create_attendance(
            db, tenant_id, user_id, data.model_dump(exclude_unset=True),
            data.client_mutation_id, data.client_timestamp, ip_address
        )

    async def update_attendance_record(
        self,
        db: AsyncSession,
        tenant_id: UUID,
        attendance_id: UUID,
        data: AttendanceUpdate,
        actor_id: UUID,
        ip_address: Optional[str] = None,
    ) -> Optional[Attendance]:
        """Update attendance record via API."""
        return await self._update_attendance(
            db, tenant_id, attendance_id, data.model_dump(exclude_unset=True), ip_address
        )

    async def delete_attendance_record(
        self,
        db: AsyncSession,
        tenant_id: UUID,
        attendance_id: UUID,
        actor_id: UUID,
        ip_address: Optional[str] = None,
    ) -> bool:
        """Delete attendance record via API."""
        return await self._delete_attendance(db, tenant_id, attendance_id, ip_address)