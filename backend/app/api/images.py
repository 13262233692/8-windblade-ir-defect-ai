from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse, JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession
from typing import Optional, List
import io
from app.database import get_db
from app.crud import crud
from app import schemas
from app.services.storage import storage_service
from app.models import ModelDetection, ReviewLabel

router = APIRouter(prefix="/api/images", tags=["images"])


@router.get("/{image_id}", response_model=dict)
async def get_image_detail(image_id: int, db: AsyncSession = Depends(get_db)):
    image = await crud.get_image(db, image_id)
    if not image:
        raise HTTPException(status_code=404, detail="Image not found")
    
    detections = []
    for det in image.model_detections:
        det_dict = schemas.ModelDetection.model_validate(det).model_dump()
        detections.append(det_dict)
    
    reviews = [schemas.ReviewLabel.model_validate(r).model_dump() for r in image.review_labels]
    
    blade_dict = schemas.Blade.model_validate(image.blade).model_dump() if image.blade else None
    
    return {
        **schemas.ImageAsset.model_validate(image).model_dump(),
        "blade": blade_dict,
        "detections": detections,
        "reviews": reviews
    }


@router.get("/{image_id}/raw")
async def get_image_raw(image_id: int, db: AsyncSession = Depends(get_db)):
    image = await crud.get_image(db, image_id)
    if not image:
        raise HTTPException(status_code=404, detail="Image not found")
    
    content = await storage_service.get_file_content(image.storage_path)
    if not content:
        raise HTTPException(status_code=404, detail="Image file not found in storage")
    
    return StreamingResponse(io.BytesIO(content), media_type="image/jpeg")


@router.get("/{image_id}/thumbnail")
async def get_image_thumbnail(image_id: int, db: AsyncSession = Depends(get_db)):
    image = await crud.get_image(db, image_id)
    if not image:
        raise HTTPException(status_code=404, detail="Image not found")
    
    if image.thumbnail_path:
        content = await storage_service.get_file_content(image.thumbnail_path)
        if content:
            return StreamingResponse(io.BytesIO(content), media_type="image/jpeg")
    
    content = await storage_service.get_file_content(image.storage_path)
    if not content:
        raise HTTPException(status_code=404, detail="Image file not found in storage")
    
    return StreamingResponse(io.BytesIO(content), media_type="image/jpeg")


@router.get("/{image_id}/detections", response_model=List[schemas.ModelDetection])
async def list_image_detections(image_id: int, db: AsyncSession = Depends(get_db)):
    image = await crud.get_image(db, image_id)
    if not image:
        raise HTTPException(status_code=404, detail="Image not found")
    return image.model_detections


@router.delete("/{image_id}/detections/{detection_id}", response_model=dict)
async def delete_detection(
    image_id: int,
    detection_id: int,
    db: AsyncSession = Depends(get_db)
):
    image = await crud.get_image(db, image_id)
    if not image:
        raise HTTPException(status_code=404, detail="Image not found")
    
    detection = await crud.get_detection(db, detection_id)
    if not detection or detection.image_id != image_id:
        raise HTTPException(status_code=404, detail="Detection not found")
    
    await crud.delete_detection(db, detection_id)
    await db.commit()
    return {"success": True, "deleted_id": detection_id}


@router.get("/{image_id}/reviews", response_model=List[schemas.ReviewLabel])
async def list_image_reviews(image_id: int, db: AsyncSession = Depends(get_db)):
    image = await crud.get_image(db, image_id)
    if not image:
        raise HTTPException(status_code=404, detail="Image not found")
    return image.review_labels
