from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File, Form
from sqlalchemy.ext.asyncio import AsyncSession
from typing import Optional, List
from datetime import datetime
import json
from app.database import get_db
from app.crud import crud
from app import schemas
from app.services.storage import storage_service
from app.services.inference_queue import inference_queue
from app.models import InferenceStatus

router = APIRouter(prefix="/api/batches", tags=["batches"])


@router.get("", response_model=dict)
async def list_batches(
    turbine_id: Optional[int] = None,
    skip: int = 0,
    limit: int = 100,
    db: AsyncSession = Depends(get_db)
):
    items, total = await crud.list_batches(db, turbine_id=turbine_id, skip=skip, limit=limit)
    return {
        "total": total,
        "page": skip // limit + 1,
        "page_size": limit,
        "items": [schemas.InspectionBatchDetail.model_validate(item) for item in items]
    }


@router.get("/{batch_id}", response_model=schemas.InspectionBatchDetail)
async def get_batch(batch_id: int, db: AsyncSession = Depends(get_db)):
    batch = await crud.get_batch(db, batch_id)
    if not batch:
        raise HTTPException(status_code=404, detail="Batch not found")
    return batch


@router.post("", response_model=schemas.InspectionBatch, status_code=status.HTTP_201_CREATED)
async def create_batch(obj_in: schemas.InspectionBatchCreate, db: AsyncSession = Depends(get_db)):
    existing = await crud.get_batch_by_code(db, obj_in.batch_code)
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Batch with this code already exists"
        )
    batch = await crud.create_batch(db, obj_in)
    await db.commit()
    return batch


@router.patch("/{batch_id}", response_model=schemas.InspectionBatchDetail)
async def update_batch(
    batch_id: int,
    obj_in: schemas.InspectionBatchUpdate,
    db: AsyncSession = Depends(get_db)
):
    batch = await crud.get_batch(db, batch_id)
    if not batch:
        raise HTTPException(status_code=404, detail="Batch not found")
    updated = await crud.update_batch(db, batch_id, obj_in)
    await db.commit()
    return updated


@router.post("/{batch_id}/upload", response_model=schemas.BatchUploadResponse)
async def upload_batch_images(
    batch_id: int,
    files: List[UploadFile] = File(...),
    blade_number: str = Form(...),
    surface_type: Optional[str] = Form(None),
    auto_inference: bool = Form(True),
    db: AsyncSession = Depends(get_db)
):
    batch = await crud.get_batch(db, batch_id)
    if not batch:
        raise HTTPException(status_code=404, detail="Batch not found")
    
    blade = await crud.get_or_create_blade(db, schemas.BladeCreate(
        turbine_id=batch.turbine_id,
        blade_number=blade_number
    ))
    
    uploaded_count = 0
    duplicate_count = 0
    inference_tasks = []
    seq_start = 0
    
    images_result = await crud.list_images(db, batch_id=batch_id)
    if images_result and len(images_result) > 0:
        seq_start = len(images_result)
    
    for idx, file in enumerate(files):
        content = await file.read()
        if not content:
            continue
        
        storage_path, thumbnail_path, width, height, file_size, file_hash = await storage_service.save_image(
            batch_code=batch.batch_code,
            filename=file.filename or f"image_{idx}.jpg",
            file_content=content
        )
        
        existing = await crud.get_image_by_hash(db, batch_id, file_hash)
        if existing:
            duplicate_count += 1
            continue
        
        image_create = schemas.ImageAssetCreate(
            batch_id=batch_id,
            blade_id=blade.id,
            original_filename=file.filename or f"image_{idx}.jpg",
            storage_path=storage_path,
            thumbnail_path=thumbnail_path,
            file_hash=file_hash,
            image_width=width,
            image_height=height,
            file_size=file_size,
            surface_type=surface_type,
            seq_number=seq_start + uploaded_count
        )
        
        image = await crud.create_image(db, image_create)
        await crud.increment_batch_total_images(db, batch_id)
        uploaded_count += 1
        
        if auto_inference:
            inference_tasks.append({
                "image_id": image.id,
                "image_path": storage_path,
                "image_width": width,
                "image_height": height,
            })
    
    if auto_inference and inference_tasks:
        task_ids = await inference_queue.submit_batch(inference_tasks)
    
    await db.commit()
    
    batch = await crud.get_batch(db, batch_id)
    return schemas.BatchUploadResponse(
        batch=schemas.InspectionBatch.model_validate(batch),
        uploaded_images=uploaded_count,
        duplicate_images=duplicate_count,
        queued_for_inference=len(inference_tasks)
    )


@router.post("/{batch_id}/trigger-inference", response_model=dict)
async def trigger_batch_inference(
    batch_id: int,
    db: AsyncSession = Depends(get_db)
):
    batch = await crud.get_batch(db, batch_id)
    if not batch:
        raise HTTPException(status_code=404, detail="Batch not found")
    
    pending_images = await crud.get_pending_inference_images(db, batch_id=batch_id)
    task_count = 0
    
    for img in pending_images:
        task_id = await inference_queue.submit(
            image_id=img.id,
            image_path=img.storage_path,
            image_width=img.image_width,
            image_height=img.image_height,
        )
        task_count += 1
    
    await db.commit()
    
    return {
        "batch_id": batch_id,
        "queued_tasks": task_count,
        "queue_size": inference_queue.get_queue_size()
    }


@router.get("/{batch_id}/images", response_model=dict)
async def list_batch_images(
    batch_id: int,
    blade_id: Optional[int] = None,
    inference_status: Optional[InferenceStatus] = None,
    skip: int = 0,
    limit: int = 200,
    db: AsyncSession = Depends(get_db)
):
    batch = await crud.get_batch(db, batch_id)
    if not batch:
        raise HTTPException(status_code=404, detail="Batch not found")
    
    items, total = await crud.list_images(
        db,
        batch_id=batch_id,
        blade_id=blade_id,
        inference_status=inference_status,
        skip=skip,
        limit=limit
    )
    return {
        "total": total,
        "page": skip // limit + 1,
        "page_size": limit,
        "items": [schemas.ImageAsset.model_validate(item) for item in items]
    }
