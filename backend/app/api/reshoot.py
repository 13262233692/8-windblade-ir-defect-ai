from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from typing import Optional
from datetime import datetime
from app.database import get_db
from app.crud import crud
from app import schemas
from app.models import ReshootTaskStatus, DefectStatus

router = APIRouter(prefix="/api/reshoot", tags=["reshoot"])


@router.get("/tasks", response_model=dict)
async def list_reshoot_tasks(
    turbine_id: Optional[int] = None,
    blade_id: Optional[int] = None,
    task_status: Optional[str] = None,
    severity: Optional[str] = None,
    defect_type: Optional[str] = None,
    assigned_to: Optional[str] = None,
    only_overdue: bool = False,
    page: int = 1,
    page_size: int = 50,
    db: AsyncSession = Depends(get_db),
):
    items, total = await crud.list_reshoot_tasks(
        db,
        turbine_id=turbine_id,
        blade_id=blade_id,
        task_status=task_status,
        severity=severity,
        defect_type=defect_type,
        assigned_to=assigned_to,
        only_overdue=only_overdue,
        page=page,
        page_size=page_size,
    )

    result_items = []
    for task in items:
        item = schemas.ReshootTask.model_validate(task).model_dump()
        if task.turbine:
            item["turbine"] = schemas.Turbine.model_validate(task.turbine).model_dump()
        if task.blade:
            item["blade"] = schemas.Blade.model_validate(task.blade).model_dump()
        if task.image_asset:
            item["image_asset"] = {
                "id": task.image_asset.id,
                "original_filename": task.image_asset.original_filename,
                "thumbnail_path": task.image_asset.thumbnail_path,
                "storage_path": task.image_asset.storage_path,
                "surface_type": task.image_asset.surface_type,
            }
        result_items.append(item)

    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": (total + page_size - 1) // page_size if page_size > 0 else 0,
        "items": result_items,
    }


@router.get("/tasks/{task_id}", response_model=schemas.ReshootTask)
async def get_reshoot_task(task_id: int, db: AsyncSession = Depends(get_db)):
    task = await crud.get_reshoot_task(db, task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Reshoot task not found")
    return task


@router.post("/dispatch", response_model=schemas.ReshootTaskDispatchResult, status_code=201)
async def dispatch_reshoot_tasks(
    request: schemas.ReshootTaskDispatchRequest,
    db: AsyncSession = Depends(get_db),
):
    result = await crud.dispatch_reshoot_tasks(db, request)
    await db.commit()
    return result


@router.post("/tasks/from-review", response_model=schemas.ReshootTask, status_code=201)
async def create_task_from_review(
    obj_in: schemas.ReshootTaskCreateFromReview,
    db: AsyncSession = Depends(get_db),
):
    review = await crud.get_review_label(db, obj_in.review_label_id)
    if not review:
        raise HTTPException(status_code=404, detail="Review label not found")

    try:
        task = await crud.create_reshoot_task(db, review, obj_in)
        await db.commit()
        await db.refresh(task)
        return task
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.patch("/tasks/{task_id}", response_model=schemas.ReshootTask)
async def update_reshoot_task(
    task_id: int,
    obj_in: schemas.ReshootTaskUpdate,
    db: AsyncSession = Depends(get_db),
):
    task = await crud.update_reshoot_task(db, task_id, obj_in)
    if not task:
        raise HTTPException(status_code=404, detail="Reshoot task not found")
    await db.commit()
    await db.refresh(task)
    return task


@router.post("/tasks/{task_id}/complete", response_model=schemas.ReshootTask)
async def complete_reshoot_task(
    task_id: int,
    obj_in: schemas.ReshootTaskClose,
    db: AsyncSession = Depends(get_db),
):
    task = await crud.close_reshoot_task(db, task_id, obj_in, completed=True)
    if not task:
        raise HTTPException(status_code=404, detail="Reshoot task not found")
    await db.commit()
    await db.refresh(task)
    return task


@router.post("/tasks/{task_id}/cancel", response_model=schemas.ReshootTask)
async def cancel_reshoot_task(
    task_id: int,
    obj_in: schemas.ReshootTaskClose,
    db: AsyncSession = Depends(get_db),
):
    task = await crud.close_reshoot_task(db, task_id, obj_in, completed=False)
    if not task:
        raise HTTPException(status_code=404, detail="Reshoot task not found")
    await db.commit()
    await db.refresh(task)
    return task


@router.get("/stats/summary", response_model=dict)
async def get_reshoot_stats(
    turbine_id: Optional[int] = None,
    blade_id: Optional[int] = None,
    db: AsyncSession = Depends(get_db),
):
    from app.models import ReshootTask, ReshootSeverity
    from sqlalchemy import func, and_, select

    filters = []
    if turbine_id:
        filters.append(ReshootTask.turbine_id == turbine_id)
    if blade_id:
        filters.append(ReshootTask.blade_id == blade_id)

    total = (
        await db.execute(
            select(func.count(ReshootTask.id)).where(and_(*filters)) if filters
            else select(func.count(ReshootTask.id))
        )
    ).scalar() or 0

    def _count_with(*extra_filters):
        q = select(func.count(ReshootTask.id))
        if filters:
            q = q.where(and_(*filters, *extra_filters))
        elif extra_filters:
            q = q.where(and_(*extra_filters))
        return q

    open_count = (await db.execute(_count_with(
        ReshootTask.task_status == ReshootTaskStatus.OPEN,
    ))).scalar() or 0

    in_progress = (await db.execute(_count_with(
        ReshootTask.task_status == ReshootTaskStatus.IN_PROGRESS,
    ))).scalar() or 0

    completed = (await db.execute(_count_with(
        ReshootTask.task_status == ReshootTaskStatus.COMPLETED,
    ))).scalar() or 0

    cancelled = (await db.execute(_count_with(
        ReshootTask.task_status == ReshootTaskStatus.CANCELLED,
    ))).scalar() or 0

    from datetime import datetime as dt

    overdue = (await db.execute(_count_with(
        ReshootTask.deadline < dt.utcnow(),
        ReshootTask.task_status.in_(
            [ReshootTaskStatus.OPEN, ReshootTaskStatus.IN_PROGRESS]
        ),
    ))).scalar() or 0

    by_severity = {}
    for sev in ("low", "medium", "high", "critical"):
        cnt = (
            await db.execute(_count_with(
                ReshootTask.severity == ReshootSeverity(sev),
                ReshootTask.task_status.in_(
                    [ReshootTaskStatus.OPEN, ReshootTaskStatus.IN_PROGRESS]
                ),
            ))
        ).scalar() or 0
        by_severity[sev] = cnt

    return {
        "total": total,
        "open": open_count,
        "in_progress": in_progress,
        "completed": completed,
        "cancelled": cancelled,
        "overdue": overdue,
        "by_severity": by_severity,
    }
