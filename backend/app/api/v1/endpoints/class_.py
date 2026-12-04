from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.rbac import require_headteacher_or_above, require_teacher_or_above
from app.core.security import get_current_tenant
from app.models.class_ import Class
from app.schemas.class_ import ClassCreate, ClassResponse, ClassUpdate
from app.services.class_ import ClassService

router = APIRouter(prefix="/classes", tags=["classes"])

class_service = ClassService()


@router.post("", response_model=ClassResponse, status_code=status.HTTP_201_CREATED)
async def create_class(
    request: Request,
    class_data: ClassCreate,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[UUID, Depends(require_headteacher_or_above)],
    tenant: Annotated[UUID, Depends(get_current_tenant)],
) -> ClassResponse:
    """Create a new class."""
    class_ = await class_service.create(
        db=db,
        tenant_id=tenant.id,
        actor_id=current_user.id,
        data=class_data.model_dump(),
        ip_address=request.client.host if request.client else None,
    )
    return ClassResponse.model_validate(class_)


@router.get("", response_model=list[ClassResponse])
async def list_classes(
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[UUID, Depends(require_teacher_or_above)],
    tenant: Annotated[UUID, Depends(get_current_tenant)],
    level_category: str | None = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
) -> list[ClassResponse]:
    """List classes for the current tenant."""
    query = select(Class).where(Class.tenant_id == tenant.id)
    if level_category:
        query = query.where(Class.level_category == level_category)
    query = query.offset(skip).limit(limit).order_by(Class.name, Class.stream)
    result = await db.execute(query)
    classes = result.scalars().all()
    return [ClassResponse.model_validate(c) for c in classes]


@router.get("/{class_id}", response_model=ClassResponse)
async def get_class(
    class_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[UUID, Depends(require_teacher_or_above)],
    tenant: Annotated[UUID, Depends(get_current_tenant)],
) -> ClassResponse:
    """Get a class by ID."""
    class_ = await class_service.get_by_id(db, tenant.id, class_id)
    if not class_:
        raise HTTPException(status_code=404, detail="Class not found")
    return ClassResponse.model_validate(class_)


@router.get("/{class_id}/students", response_model=list)
async def get_class_students(
    class_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[UUID, Depends(require_teacher_or_above)],
    tenant: Annotated[UUID, Depends(get_current_tenant)],
) -> list:
    """Get students in a class."""
    from app.schemas.student import StudentResponse
    students = await class_service.get_students(db, tenant.id, class_id)
    return [StudentResponse.model_validate(s) for s in students]


@router.patch("/{class_id}", response_model=ClassResponse)
async def update_class(
    request: Request,
    class_id: UUID,
    class_data: ClassUpdate,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[UUID, Depends(require_headteacher_or_above)],
    tenant: Annotated[UUID, Depends(get_current_tenant)],
) -> ClassResponse:
    """Update a class."""
    update_data = class_data.model_dump(exclude_unset=True)
    class_ = await class_service.update(
        db=db,
        tenant_id=tenant.id,
        actor_id=current_user.id,
        id=class_id,
        data=update_data,
        ip_address=request.client.host if request.client else None,
    )
    if not class_:
        raise HTTPException(status_code=404, detail="Class not found")
    return ClassResponse.model_validate(class_)


@router.delete("/{class_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_class(
    request: Request,
    class_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[UUID, Depends(require_headteacher_or_above)],
    tenant: Annotated[UUID, Depends(get_current_tenant)],
) -> None:
    """Delete a class."""
    deleted = await class_service.delete(
        db=db,
        tenant_id=tenant.id,
        actor_id=current_user.id,
        id=class_id,
        ip_address=request.client.host if request.client else None,
    )
    if not deleted:
        raise HTTPException(status_code=404, detail="Class not found")