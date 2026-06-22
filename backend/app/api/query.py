from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from typing import Optional
from app.database import get_db
from app.crud import crud
from app import schemas
from app.models import DefectType, DefectStatus, Turbine, Blade, ImageAsset
from sqlalchemy import select, func, and_
from sqlalchemy.orm import selectinload

router = APIRouter(prefix="/api/query", tags=["query"])


@router.get("/defects", response_model=dict)
async def query_defects(
    turbine_code: Optional[str] = None,
    blade_number: Optional[str] = None,
    defect_type: Optional[DefectType] = None,
    defect_status: Optional[DefectStatus] = None,
    confidence_min: Optional[float] = None,
    confidence_max: Optional[float] = None,
    batch_id: Optional[int] = None,
    page: int = 1,
    page_size: int = 50,
    db: AsyncSession = Depends(get_db)
):
    params = schemas.DefectQueryParams(
        turbine_code=turbine_code,
        blade_number=blade_number,
        defect_type=defect_type,
        defect_status=defect_status,
        confidence_min=confidence_min,
        confidence_max=confidence_max,
        batch_id=batch_id,
        page=page,
        page_size=page_size
    )
    
    items, total = await crud.query_defects(db, params)
    
    result_items = []
    for review in items:
        item = schemas.ReviewLabel.model_validate(review).model_dump()
        if review.image:
            item["image"] = {
                "id": review.image.id,
                "original_filename": review.image.original_filename,
                "thumbnail_path": review.image.thumbnail_path,
                "storage_path": review.image.storage_path,
                "inference_status": review.image.inference_status.value if review.image.inference_status else None,
            }
            if review.image.blade:
                item["blade"] = schemas.Blade.model_validate(review.image.blade).model_dump()
                blade = review.image.blade
                stmt = select(Turbine).where(Turbine.id == blade.turbine_id)
                res = await db.execute(stmt)
                turbine = res.scalar_one_or_none()
                if turbine:
                    item["turbine"] = schemas.Turbine.model_validate(turbine).model_dump()
        if review.detection:
            det = review.detection
            item["detection"] = {
                "id": det.id,
                "image_id": det.image_id,
                "defect_type": det.defect_type.value if det.defect_type else None,
                "confidence": det.confidence,
                "bbox_x": det.bbox_x,
                "bbox_y": det.bbox_y,
                "bbox_width": det.bbox_width,
                "bbox_height": det.bbox_height,
                "thermal_anomaly_score": det.thermal_anomaly_score,
                "max_temperature": det.max_temperature,
                "min_temperature": det.min_temperature,
                "avg_temperature": det.avg_temperature,
                "model_version": det.model_version,
                "inference_time_ms": det.inference_time_ms,
                "created_at": det.created_at,
            }
        result_items.append(item)
    
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": (total + page_size - 1) // page_size if page_size > 0 else 0,
        "items": result_items
    }


@router.get("/stats/overview", response_model=dict)
async def get_overview_stats(db: AsyncSession = Depends(get_db)):
    from app.models import ReviewLabel, InspectionBatch, ImageAsset, InferenceStatus, ModelDetection
    
    total_turbines = (await db.execute(select(func.count(Turbine.id)))).scalar()
    total_batches = (await db.execute(select(func.count(InspectionBatch.id)))).scalar()
    total_images = (await db.execute(select(func.count(ImageAsset.id)))).scalar()
    
    completed_images = (await db.execute(
        select(func.count(ImageAsset.id)).where(ImageAsset.inference_status == InferenceStatus.COMPLETED)
    )).scalar()
    
    failed_images = (await db.execute(
        select(func.count(ImageAsset.id)).where(ImageAsset.inference_status == InferenceStatus.FAILED)
    )).scalar()
    
    total_detections = (await db.execute(select(func.count(ModelDetection.id)))).scalar()
    total_reviews = (await db.execute(select(func.count(ReviewLabel.id)))).scalar()
    
    status_counts = {}
    for s in DefectStatus:
        c = (await db.execute(
            select(func.count(ReviewLabel.id)).where(ReviewLabel.defect_status == s)
        )).scalar()
        status_counts[s.value] = c or 0
    
    type_counts = {}
    for t in DefectType:
        c = (await db.execute(
            select(func.count(ModelDetection.id)).where(ModelDetection.defect_type == t)
        )).scalar()
        type_counts[t.value] = c or 0
    
    avg_confidence = (await db.execute(
        select(func.avg(ModelDetection.confidence))
    )).scalar() or 0
    
    return {
        "turbines": total_turbines or 0,
        "batches": total_batches or 0,
        "images": {
            "total": total_images or 0,
            "completed": completed_images or 0,
            "failed": failed_images or 0,
            "pending": (total_images or 0) - (completed_images or 0) - (failed_images or 0)
        },
        "detections": {
            "total": total_detections or 0,
            "by_type": type_counts,
            "avg_confidence": round(float(avg_confidence), 4)
        },
        "reviews": {
            "total": total_reviews or 0,
            "by_status": status_counts
        }
    }


@router.get("/stats/by-turbine", response_model=dict)
async def get_stats_by_turbine(
    limit: int = 20,
    db: AsyncSession = Depends(get_db)
):
    from app.models import ReviewLabel, ModelDetection
    
    stmt = (
        select(
            Turbine.turbine_code,
            Turbine.farm_name,
            func.count(ReviewLabel.id).label("defect_count"),
            func.count(ModelDetection.id).label("detection_count")
        )
        .outerjoin(Blade, Blade.turbine_id == Turbine.id)
        .outerjoin(ImageAsset, ImageAsset.blade_id == Blade.id)
        .outerjoin(ReviewLabel, ReviewLabel.image_id == ImageAsset.id)
        .outerjoin(ModelDetection, ModelDetection.image_id == ImageAsset.id)
        .group_by(Turbine.id)
        .order_by(func.count(ReviewLabel.id).desc())
        .limit(limit)
    )
    
    result = await db.execute(stmt)
    rows = result.fetchall()
    
    items = []
    for row in rows:
        items.append({
            "turbine_code": row[0],
            "farm_name": row[1],
            "defect_count": row[2] or 0,
            "detection_count": row[3] or 0
        })
    
    return {"items": items, "total": len(items)}
