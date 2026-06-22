from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from sqlalchemy.ext.asyncio import AsyncSession
from typing import List, Optional
from app.database import get_db
from app.crud import crud
from app import schemas
from app.services.inference_queue import inference_queue
from app.services.inference_model import model_simulator, result_parser
from app.models import InferenceStatus, ModelDetection

router = APIRouter(prefix="/api/inference", tags=["inference"])


@router.post("/tasks", response_model=dict)
async def submit_inference_tasks(
    request: schemas.InferenceTaskRequest,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db)
):
    if not request.image_ids:
        raise HTTPException(status_code=400, detail="No image IDs provided")
    
    task_ids = []
    skipped = []
    
    for image_id in request.image_ids:
        image = await crud.get_image(db, image_id)
        if not image:
            skipped.append({"image_id": image_id, "reason": "Image not found"})
            continue
        if image.inference_status == InferenceStatus.PROCESSING:
            skipped.append({"image_id": image_id, "reason": "Already processing"})
            continue
        
        task_id = await inference_queue.submit(
            image_id=image_id,
            image_path=image.storage_path,
            image_width=image.image_width,
            image_height=image.image_height,
        )
        task_ids.append(task_id)
    
    await db.commit()
    
    return {
        "submitted_tasks": len(task_ids),
        "task_ids": task_ids,
        "skipped": skipped,
        "current_queue_size": inference_queue.get_queue_size()
    }


@router.get("/tasks/{task_id}", response_model=dict)
async def get_task_status(task_id: str):
    task = inference_queue.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    
    return {
        "task_id": task.task_id,
        "image_id": task.image_id,
        "status": task.status.value,
        "error": task.error,
        "created_at": task.created_at,
        "started_at": task.started_at,
        "completed_at": task.completed_at,
        "retries": task.retries,
        "has_result": task.result is not None,
        "num_detections": len(task.result.get("detections", [])) if task.result else 0
    }


@router.get("/queue/status", response_model=dict)
async def get_queue_status():
    return {
        "queue_size": inference_queue.get_queue_size(),
        "is_running": inference_queue._running,
        "worker_count": len(inference_queue._workers),
        "total_tasks_tracked": len(inference_queue._tasks)
    }


@router.post("/simulate/{image_id}", response_model=dict)
async def run_synchronous_inference(
    image_id: int,
    force_failure: bool = False,
    seed: Optional[int] = None,
    db: AsyncSession = Depends(get_db)
):
    image = await crud.get_image(db, image_id)
    if not image:
        raise HTTPException(status_code=404, detail="Image not found")
    
    try:
        result = await model_simulator.detect(
            image_path=image.storage_path,
            image_width=image.image_width,
            image_height=image.image_height,
            force_failure=force_failure,
            seed=seed,
        )
    except Exception as e:
        return {
            "image_id": image_id,
            "status": "failed",
            "error": str(e),
            "detections": []
        }
    
    parsed = result_parser.parse_detections(image_id, result)
    
    saved_detections = []
    for det_data in parsed:
        bbox_valid, _ = result_parser.validate_bbox(
            det_data["bbox_x"], det_data["bbox_y"],
            det_data["bbox_width"], det_data["bbox_height"]
        )
        if not bbox_valid:
            clamped = result_parser.clamp_bbox(
                det_data["bbox_x"], det_data["bbox_y"],
                det_data["bbox_width"], det_data["bbox_height"]
            )
            det_data["bbox_x"], det_data["bbox_y"], det_data["bbox_width"], det_data["bbox_height"] = clamped
        
        detection_create = schemas.ModelDetectionCreate(**det_data)
        detection = await crud.create_detection(db, detection_create)
        saved_detections.append(schemas.ModelDetection.model_validate(detection))
    
    await db.commit()
    
    return {
        "image_id": image_id,
        "status": "completed",
        "model_version": result.get("model_version"),
        "inference_time_ms": result.get("inference_time_ms"),
        "detections": saved_detections
    }


@router.post("/validate-bbox", response_model=dict)
async def validate_bbox_endpoint(
    bbox_x: float,
    bbox_y: float,
    bbox_width: float,
    bbox_height: float,
    auto_clamp: bool = True
):
    is_valid, error_msg = result_parser.validate_bbox(bbox_x, bbox_y, bbox_width, bbox_height)
    
    response = {
        "valid": is_valid,
        "input": {
            "bbox_x": bbox_x,
            "bbox_y": bbox_y,
            "bbox_width": bbox_width,
            "bbox_height": bbox_height
        }
    }
    
    if not is_valid:
        response["error"] = error_msg
        if auto_clamp:
            clamped = result_parser.clamp_bbox(bbox_x, bbox_y, bbox_width, bbox_height)
            response["clamped"] = {
                "bbox_x": clamped[0],
                "bbox_y": clamped[1],
                "bbox_width": clamped[2],
                "bbox_height": clamped[3]
            }
    
    return response
