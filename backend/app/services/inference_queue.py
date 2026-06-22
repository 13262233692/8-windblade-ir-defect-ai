import asyncio
import logging
from typing import Optional, Callable, List, Dict, Any
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from app.database import AsyncSessionLocal
from app.models import ImageAsset, ModelDetection, InferenceStatus, InspectionBatch
from app.services.inference_model import model_simulator, result_parser
from app.services.storage import storage_service
from app.config import get_settings

settings = get_settings()
logger = logging.getLogger(__name__)


class TaskStatus(str, Enum):
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


@dataclass
class InferenceTask:
    task_id: str
    image_id: int
    image_path: str
    image_width: Optional[int] = None
    image_height: Optional[int] = None
    status: TaskStatus = TaskStatus.QUEUED
    result: Optional[Dict[str, Any]] = None
    error: Optional[str] = None
    created_at: datetime = field(default_factory=datetime.utcnow)
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    retries: int = 0
    max_retries: int = 2
    force_failure: bool = False
    seed: Optional[int] = None


class AsyncInferenceQueue:
    def __init__(self):
        self._queue: asyncio.Queue = asyncio.Queue(maxsize=settings.INFERENCE_QUEUE_MAX_SIZE)
        self._workers: List[asyncio.Task] = []
        self._tasks: Dict[str, InferenceTask] = {}
        self._running = False
        self._task_counter = 0
        self._on_complete_callbacks: List[Callable] = []
        self._on_failure_callbacks: List[Callable] = []
    
    def register_on_complete(self, callback: Callable):
        self._on_complete_callbacks.append(callback)
    
    def register_on_failure(self, callback: Callable):
        self._on_failure_callbacks.append(callback)
    
    async def start(self, worker_count: Optional[int] = None):
        if self._running:
            return
        self._running = True
        n = worker_count or settings.INFERENCE_WORKER_COUNT
        for i in range(n):
            worker = asyncio.create_task(self._worker_loop(i + 1))
            self._workers.append(worker)
        logger.info(f"Started {n} inference worker(s)")
    
    async def stop(self):
        self._running = False
        for worker in self._workers:
            worker.cancel()
        await asyncio.gather(*self._workers, return_exceptions=True)
        self._workers.clear()
        logger.info("Stopped all inference workers")
    
    async def submit(
        self,
        image_id: int,
        image_path: str,
        image_width: Optional[int] = None,
        image_height: Optional[int] = None,
        force_failure: bool = False,
        seed: Optional[int] = None,
    ) -> str:
        self._task_counter += 1
        task_id = f"task_{self._task_counter}_{image_id}"
        task = InferenceTask(
            task_id=task_id,
            image_id=image_id,
            image_path=image_path,
            image_width=image_width,
            image_height=image_height,
            force_failure=force_failure,
            seed=seed,
        )
        self._tasks[task_id] = task
        await self._queue.put(task_id)
        logger.info(f"Submitted inference task {task_id} for image {image_id}")
        
        async with AsyncSessionLocal() as session:
            await session.execute(
                update(ImageAsset)
                .where(ImageAsset.id == image_id)
                .values(inference_status=InferenceStatus.PENDING)
            )
            await session.commit()
        
        return task_id
    
    async def submit_batch(self, image_tasks: List[Dict[str, Any]]) -> List[str]:
        task_ids = []
        for t in image_tasks:
            task_id = await self.submit(
                image_id=t["image_id"],
                image_path=t["image_path"],
                image_width=t.get("image_width"),
                image_height=t.get("image_height"),
                force_failure=t.get("force_failure", False),
                seed=t.get("seed"),
            )
            task_ids.append(task_id)
        return task_ids
    
    def get_task(self, task_id: str) -> Optional[InferenceTask]:
        return self._tasks.get(task_id)
    
    def get_queue_size(self) -> int:
        return self._queue.qsize()
    
    async def _worker_loop(self, worker_id: int):
        logger.info(f"Inference worker {worker_id} started")
        while self._running:
            try:
                task_id = await asyncio.wait_for(self._queue.get(), timeout=1.0)
                task = self._tasks.get(task_id)
                if not task:
                    continue
                await self._process_task(task, worker_id)
            except asyncio.TimeoutError:
                continue
            except Exception as e:
                logger.error(f"Worker {worker_id} error: {e}")
        logger.info(f"Inference worker {worker_id} stopped")
    
    async def _process_task(self, task: InferenceTask, worker_id: int):
        task.status = TaskStatus.RUNNING
        task.started_at = datetime.utcnow()
        
        async with AsyncSessionLocal() as session:
            await session.execute(
                update(ImageAsset)
                .where(ImageAsset.id == task.image_id)
                .values(inference_status=InferenceStatus.PROCESSING)
            )
            await session.commit()
        
        try:
            logger.info(f"Worker {worker_id} processing task {task.task_id}")
            
            result = await model_simulator.detect(
                image_path=task.image_path,
                image_width=task.image_width,
                image_height=task.image_height,
                force_failure=task.force_failure,
                seed=task.seed,
            )
            
            task.result = result
            task.status = TaskStatus.COMPLETED
            task.completed_at = datetime.utcnow()
            
            await self._save_inference_result(task)
            
            for cb in self._on_complete_callbacks:
                try:
                    await cb(task)
                except Exception as e:
                    logger.error(f"Complete callback error: {e}")
            
            logger.info(f"Task {task.task_id} completed successfully")
        
        except Exception as e:
            task.retries += 1
            error_msg = str(e)
            
            if task.retries <= task.max_retries:
                logger.warning(
                    f"Task {task.task_id} failed (retry {task.retries}/{task.max_retries}): {error_msg}"
                )
                task.status = TaskStatus.QUEUED
                task.started_at = None
                await asyncio.sleep(1.0)
                await self._queue.put(task.task_id)
                return
            
            task.status = TaskStatus.FAILED
            task.error = error_msg
            task.completed_at = datetime.utcnow()
            
            await self._save_inference_error(task)
            
            for cb in self._on_failure_callbacks:
                try:
                    await cb(task)
                except Exception as cb_e:
                    logger.error(f"Failure callback error: {cb_e}")
            
            logger.error(f"Task {task.task_id} failed permanently: {error_msg}")
        
        finally:
            self._queue.task_done()
    
    async def _save_inference_result(self, task: InferenceTask):
        async with AsyncSessionLocal() as session:
            parsed_detections = result_parser.parse_detections(task.image_id, task.result)
            
            for det_data in parsed_detections:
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
                
                detection = ModelDetection(**det_data)
                session.add(detection)
            
            await session.execute(
                update(ImageAsset)
                .where(ImageAsset.id == task.image_id)
                .values(
                    inference_status=InferenceStatus.COMPLETED,
                    inference_error=None
                )
            )
            
            stmt = select(ImageAsset.batch_id).where(ImageAsset.id == task.image_id)
            result = await session.execute(stmt)
            batch_id = result.scalar()
            if batch_id:
                await session.execute(
                    update(InspectionBatch)
                    .where(InspectionBatch.id == batch_id)
                    .values(processed_images=InspectionBatch.processed_images + 1)
                )
            
            await session.commit()
    
    async def _save_inference_error(self, task: InferenceTask):
        async with AsyncSessionLocal() as session:
            await session.execute(
                update(ImageAsset)
                .where(ImageAsset.id == task.image_id)
                .values(
                    inference_status=InferenceStatus.FAILED,
                    inference_error=task.error
                )
            )
            await session.commit()


inference_queue = AsyncInferenceQueue()


async def get_inference_queue() -> AsyncInferenceQueue:
    return inference_queue
