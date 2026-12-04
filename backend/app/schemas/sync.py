import json
from datetime import datetime
from typing import Optional, Literal
from uuid import UUID
from pydantic import BaseModel, Field, field_validator
from decimal import Decimal


class SyncMutationBase(BaseModel):
    client_mutation_id: UUID
    entity_type: Literal["mark", "attendance"]
    entity_id: Optional[UUID] = None
    operation: Literal["create", "update", "delete"]
    payload: dict
    client_timestamp: datetime


class SyncMutationCreate(SyncMutationBase):
    pass


class SyncMutationResponse(SyncMutationBase):
    id: UUID
    tenant_id: UUID
    user_id: UUID
    server_timestamp: datetime
    processed: bool
    result_entity_id: Optional[UUID] = None
    error_message: Optional[str] = None

    @field_validator("payload", mode="before")
    @classmethod
    def _parse_payload(cls, v):
        # ORM stores payload as a JSON-encoded Text column; accept both forms.
        if isinstance(v, str):
            try:
                return json.loads(v)
            except (ValueError, TypeError):
                return v
        return v

    class Config:
        from_attributes = True


class SyncPushRequest(BaseModel):
    mutations: list[SyncMutationCreate]


class SyncPushResponse(BaseModel):
    processed: int
    failed: int
    results: list[SyncMutationResponse]


class SyncPullRequest(BaseModel):
    since: Optional[datetime] = None
    entity_types: Optional[list[Literal["mark", "attendance"]]] = None
    limit: int = Field(1000, ge=1, le=5000)


class SyncPullResponse(BaseModel):
    mutations: list[SyncMutationResponse]
    has_more: bool
    latest_timestamp: Optional[datetime] = None


# Attendance schemas
class AttendanceBase(BaseModel):
    student_id: UUID
    class_id: UUID
    date: datetime
    status: Literal["present", "absent", "late", "excused"]
    notes: Optional[str] = None


class AttendanceCreate(AttendanceBase):
    client_mutation_id: Optional[UUID] = None
    client_timestamp: Optional[datetime] = None


class AttendanceUpdate(BaseModel):
    status: Optional[Literal["present", "absent", "late", "excused"]] = None
    notes: Optional[str] = None


class AttendanceResponse(AttendanceBase):
    id: UUID
    tenant_id: UUID
    recorded_by_id: UUID
    client_mutation_id: Optional[UUID] = None
    client_timestamp: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime

    # Nested relationships
    student_admission_number: Optional[str] = None
    student_name: Optional[str] = None
    class_name: Optional[str] = None

    class Config:
        from_attributes = True


class AttendanceListResponse(BaseModel):
    attendance: list[AttendanceResponse]
    total: int


class BulkAttendanceCreate(BaseModel):
    attendances: list[AttendanceCreate]