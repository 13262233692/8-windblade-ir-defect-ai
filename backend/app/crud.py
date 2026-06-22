from typing import Optional, List, Tuple
from sqlalchemy import select, func, update, and_, or_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from app.models import (
    Turbine, Blade, InspectionBatch, ImageAsset, ModelDetection, ReviewLabel,
    ReshootTask,
    DefectType, DefectStatus, InferenceStatus, ReshootSeverity, ReshootTaskStatus
)
from app import schemas
from app.services.inference_model import result_parser


class CRUDOperations:
    @staticmethod
    async def get_turbine_by_code(db: AsyncSession, code: str) -> Optional[Turbine]:
        result = await db.execute(select(Turbine).where(Turbine.turbine_code == code))
        return result.scalar_one_or_none()
    
    @staticmethod
    async def create_turbine(db: AsyncSession, obj_in: schemas.TurbineCreate) -> Turbine:
        db_obj = Turbine(**obj_in.model_dump())
        db.add(db_obj)
        await db.flush()
        await db.refresh(db_obj)
        return db_obj
    
    @staticmethod
    async def list_turbines(db: AsyncSession, skip: int = 0, limit: int = 100) -> Tuple[List[Turbine], int]:
        total_result = await db.execute(select(func.count(Turbine.id)))
        total = total_result.scalar()
        result = await db.execute(
            select(Turbine).order_by(Turbine.id.desc()).offset(skip).limit(limit)
        )
        return result.scalars().all(), total
    
    @staticmethod
    async def get_blade(db: AsyncSession, turbine_id: int, blade_number: str) -> Optional[Blade]:
        result = await db.execute(
            select(Blade).where(
                Blade.turbine_id == turbine_id,
                Blade.blade_number == blade_number
            )
        )
        return result.scalar_one_or_none()
    
    @staticmethod
    async def get_or_create_blade(db: AsyncSession, obj_in: schemas.BladeCreate) -> Blade:
        existing = await CRUDOperations.get_blade(db, obj_in.turbine_id, obj_in.blade_number)
        if existing:
            return existing
        db_obj = Blade(**obj_in.model_dump())
        db.add(db_obj)
        await db.flush()
        await db.refresh(db_obj)
        return db_obj
    
    @staticmethod
    async def list_blades(db: AsyncSession, turbine_id: Optional[int] = None) -> List[Blade]:
        stmt = select(Blade)
        if turbine_id:
            stmt = stmt.where(Blade.turbine_id == turbine_id)
        result = await db.execute(stmt.order_by(Blade.id))
        return result.scalars().all()
    
    @staticmethod
    async def get_batch_by_code(db: AsyncSession, code: str) -> Optional[InspectionBatch]:
        result = await db.execute(
            select(InspectionBatch).options(selectinload(InspectionBatch.turbine))
            .where(InspectionBatch.batch_code == code)
        )
        return result.scalar_one_or_none()
    
    @staticmethod
    async def get_batch(db: AsyncSession, batch_id: int) -> Optional[InspectionBatch]:
        result = await db.execute(
            select(InspectionBatch).options(selectinload(InspectionBatch.turbine))
            .where(InspectionBatch.id == batch_id)
        )
        return result.scalar_one_or_none()
    
    @staticmethod
    async def create_batch(db: AsyncSession, obj_in: schemas.InspectionBatchCreate) -> InspectionBatch:
        db_obj = InspectionBatch(**obj_in.model_dump())
        db.add(db_obj)
        await db.flush()
        await db.refresh(db_obj)
        return db_obj
    
    @staticmethod
    async def update_batch(
        db: AsyncSession,
        batch_id: int,
        obj_in: schemas.InspectionBatchUpdate
    ) -> Optional[InspectionBatch]:
        update_data = obj_in.model_dump(exclude_unset=True)
        if update_data:
            await db.execute(
                update(InspectionBatch)
                .where(InspectionBatch.id == batch_id)
                .values(**update_data)
            )
        return await CRUDOperations.get_batch(db, batch_id)
    
    @staticmethod
    async def list_batches(
        db: AsyncSession,
        turbine_id: Optional[int] = None,
        skip: int = 0,
        limit: int = 100
    ) -> Tuple[List[InspectionBatch], int]:
        stmt = select(InspectionBatch).options(selectinload(InspectionBatch.turbine))
        count_stmt = select(func.count(InspectionBatch.id))
        if turbine_id:
            stmt = stmt.where(InspectionBatch.turbine_id == turbine_id)
            count_stmt = count_stmt.where(InspectionBatch.turbine_id == turbine_id)
        
        total_result = await db.execute(count_stmt)
        total = total_result.scalar()
        result = await db.execute(
            stmt.order_by(InspectionBatch.created_at.desc()).offset(skip).limit(limit)
        )
        return result.scalars().all(), total
    
    @staticmethod
    async def increment_batch_total_images(db: AsyncSession, batch_id: int, count: int = 1):
        await db.execute(
            update(InspectionBatch)
            .where(InspectionBatch.id == batch_id)
            .values(total_images=InspectionBatch.total_images + count)
        )
    
    @staticmethod
    async def get_image_by_hash(db: AsyncSession, batch_id: int, file_hash: str) -> Optional[ImageAsset]:
        result = await db.execute(
            select(ImageAsset).where(
                ImageAsset.batch_id == batch_id,
                ImageAsset.file_hash == file_hash
            )
        )
        return result.scalar_one_or_none()
    
    @staticmethod
    async def create_image(db: AsyncSession, obj_in: schemas.ImageAssetCreate) -> ImageAsset:
        db_obj = ImageAsset(**obj_in.model_dump())
        db.add(db_obj)
        await db.flush()
        await db.refresh(db_obj)
        return db_obj
    
    @staticmethod
    async def get_image(db: AsyncSession, image_id: int) -> Optional[ImageAsset]:
        result = await db.execute(
            select(ImageAsset)
            .options(
                selectinload(ImageAsset.blade),
                selectinload(ImageAsset.model_detections).selectinload(ModelDetection.review_label),
                selectinload(ImageAsset.review_labels),
            )
            .where(ImageAsset.id == image_id)
        )
        return result.scalar_one_or_none()
    
    @staticmethod
    async def list_images(
        db: AsyncSession,
        batch_id: Optional[int] = None,
        blade_id: Optional[int] = None,
        inference_status: Optional[InferenceStatus] = None,
        skip: int = 0,
        limit: int = 200
    ) -> Tuple[List[ImageAsset], int]:
        stmt = select(ImageAsset).options(selectinload(ImageAsset.blade))
        count_stmt = select(func.count(ImageAsset.id))
        
        conditions = []
        if batch_id:
            conditions.append(ImageAsset.batch_id == batch_id)
        if blade_id:
            conditions.append(ImageAsset.blade_id == blade_id)
        if inference_status:
            conditions.append(ImageAsset.inference_status == inference_status)
        
        if conditions:
            stmt = stmt.where(and_(*conditions))
            count_stmt = count_stmt.where(and_(*conditions))
        
        total_result = await db.execute(count_stmt)
        total = total_result.scalar()
        result = await db.execute(
            stmt.order_by(ImageAsset.seq_number, ImageAsset.id).offset(skip).limit(limit)
        )
        return result.scalars().all(), total
    
    @staticmethod
    async def get_pending_inference_images(
        db: AsyncSession,
        batch_id: Optional[int] = None,
        limit: int = 500
    ) -> List[ImageAsset]:
        stmt = select(ImageAsset).where(
            ImageAsset.inference_status.in_([InferenceStatus.PENDING, InferenceStatus.FAILED])
        )
        if batch_id:
            stmt = stmt.where(ImageAsset.batch_id == batch_id)
        result = await db.execute(stmt.limit(limit))
        return result.scalars().all()
    
    @staticmethod
    async def create_detection(db: AsyncSession, obj_in: schemas.ModelDetectionCreate) -> ModelDetection:
        data = obj_in.model_dump()
        for key in ("bbox_x", "bbox_y", "bbox_width", "bbox_height"):
            if data.get(key) is None:
                data[key] = 0 if "width" not in key and "height" not in key else 0.005
        clamped = result_parser.clamp_bbox(
            data["bbox_x"], data["bbox_y"], data["bbox_width"], data["bbox_height"]
        )
        data["bbox_x"], data["bbox_y"], data["bbox_width"], data["bbox_height"] = clamped
        db_obj = ModelDetection(**data)
        db.add(db_obj)
        await db.flush()
        await db.refresh(db_obj)
        return db_obj
    
    @staticmethod
    async def get_detection(db: AsyncSession, detection_id: int) -> Optional[ModelDetection]:
        result = await db.execute(
            select(ModelDetection).options(selectinload(ModelDetection.review_label))
            .where(ModelDetection.id == detection_id)
        )
        return result.scalar_one_or_none()
    
    @staticmethod
    async def delete_detection(db: AsyncSession, detection_id: int) -> bool:
        obj = await CRUDOperations.get_detection(db, detection_id)
        if obj:
            await db.delete(obj)
            return True
        return False
    
    @staticmethod
    async def create_review_label(db: AsyncSession, obj_in: schemas.ReviewLabelCreate) -> ReviewLabel:
        data = obj_in.model_dump()
        if data.get("bbox_x") is not None and data.get("bbox_y") is not None:
            bw = data.get("bbox_width") or 0.01
            bh = data.get("bbox_height") or 0.01
            clamped = result_parser.clamp_bbox(data["bbox_x"], data["bbox_y"], bw, bh)
            data["bbox_x"], data["bbox_y"], data["bbox_width"], data["bbox_height"] = clamped
        db_obj = ReviewLabel(**data)
        db.add(db_obj)
        await db.flush()
        await db.refresh(db_obj)
        return db_obj
    
    @staticmethod
    async def update_review_label(
        db: AsyncSession,
        review_id: int,
        obj_in: schemas.ReviewLabelUpdate
    ) -> Optional[ReviewLabel]:
        update_data = obj_in.model_dump(exclude_unset=True)
        if any(k in update_data for k in ("bbox_x", "bbox_y", "bbox_width", "bbox_height")):
            existing = await CRUDOperations.get_review_label(db, review_id)
            curr_x = update_data.get("bbox_x", existing.bbox_x if existing else 0)
            curr_y = update_data.get("bbox_y", existing.bbox_y if existing else 0)
            curr_w = update_data.get("bbox_width", existing.bbox_width if existing else 0.01)
            curr_h = update_data.get("bbox_height", existing.bbox_height if existing else 0.01)
            if curr_x is not None and curr_y is not None:
                clamped = result_parser.clamp_bbox(curr_x, curr_y, curr_w or 0.01, curr_h or 0.01)
                update_data["bbox_x"], update_data["bbox_y"], update_data["bbox_width"], update_data["bbox_height"] = clamped
        if update_data:
            await db.execute(
                update(ReviewLabel)
                .where(ReviewLabel.id == review_id)
                .values(**update_data)
            )
        result = await db.execute(
            select(ReviewLabel).where(ReviewLabel.id == review_id)
        )
        return result.scalar_one_or_none()
    
    @staticmethod
    async def get_review_label(db: AsyncSession, review_id: int) -> Optional[ReviewLabel]:
        result = await db.execute(select(ReviewLabel).where(ReviewLabel.id == review_id))
        return result.scalar_one_or_none()

    @staticmethod
    async def get_review_label_with_image(db: AsyncSession, review_id: int) -> Optional[ReviewLabel]:
        result = await db.execute(
            select(ReviewLabel)
            .options(
                selectinload(ReviewLabel.image).selectinload(ImageAsset.blade),
                selectinload(ReviewLabel.detection),
            )
            .where(ReviewLabel.id == review_id)
        )
        return result.scalar_one_or_none()

    @staticmethod
    async def get_review_label_by_detection(
        db: AsyncSession, detection_id: int
    ) -> Optional[ReviewLabel]:
        result = await db.execute(
            select(ReviewLabel).where(ReviewLabel.detection_id == detection_id)
        )
        return result.scalar_one_or_none()
    
    @staticmethod
    async def delete_review_label(db: AsyncSession, review_id: int) -> bool:
        obj = await CRUDOperations.get_review_label(db, review_id)
        if obj:
            await db.delete(obj)
            return True
        return False
    
    @staticmethod
    async def query_defects(
        db: AsyncSession,
        params: schemas.DefectQueryParams
    ) -> Tuple[List[ReviewLabel], int]:
        stmt = (
            select(ReviewLabel)
            .options(
                selectinload(ReviewLabel.image).selectinload(ImageAsset.blade),
                selectinload(ReviewLabel.detection),
            )
            .join(ImageAsset, ReviewLabel.image_id == ImageAsset.id)
            .join(Blade, ImageAsset.blade_id == Blade.id)
            .join(Turbine, Blade.turbine_id == Turbine.id)
        )
        count_stmt = (
            select(func.count(ReviewLabel.id))
            .join(ImageAsset, ReviewLabel.image_id == ImageAsset.id)
            .join(Blade, ImageAsset.blade_id == Blade.id)
            .join(Turbine, Blade.turbine_id == Turbine.id)
        )
        
        conditions = []
        if params.turbine_code:
            conditions.append(Turbine.turbine_code == params.turbine_code)
        if params.blade_number:
            conditions.append(Blade.blade_number == params.blade_number)
        if params.defect_type:
            conditions.append(ReviewLabel.defect_type == params.defect_type)
        if params.defect_status:
            conditions.append(ReviewLabel.defect_status == params.defect_status)
        if params.batch_id:
            conditions.append(ImageAsset.batch_id == params.batch_id)
        if params.confidence_min is not None or params.confidence_max is not None:
            stmt = stmt.outerjoin(ModelDetection, ReviewLabel.detection_id == ModelDetection.id)
            count_stmt = count_stmt.outerjoin(ModelDetection, ReviewLabel.detection_id == ModelDetection.id)
            if params.confidence_min is not None:
                conditions.append(ModelDetection.confidence >= params.confidence_min)
            if params.confidence_max is not None:
                conditions.append(ModelDetection.confidence <= params.confidence_max)
        
        if conditions:
            stmt = stmt.where(and_(*conditions))
            count_stmt = count_stmt.where(and_(*conditions))
        
        total_result = await db.execute(count_stmt)
        total = total_result.scalar()
        
        offset = (params.page - 1) * params.page_size
        result = await db.execute(
            stmt.order_by(ReviewLabel.reviewed_at.desc()).offset(offset).limit(params.page_size)
        )
        return result.scalars().all(), total

    # ================= ReshootTask =================

    @staticmethod
    def _severity_from_thermal_score(score: Optional[float]) -> ReshootSeverity:
        if score is None:
            return ReshootSeverity.MEDIUM
        if score >= 8.0:
            return ReshootSeverity.CRITICAL
        if score >= 6.0:
            return ReshootSeverity.HIGH
        if score >= 3.0:
            return ReshootSeverity.MEDIUM
        return ReshootSeverity.LOW

    @staticmethod
    def _generate_task_code() -> str:
        import uuid
        return f"RSHT-{uuid.uuid4().hex[:8].upper()}"

    @staticmethod
    def _estimate_camera_angle(
        surface_type: Optional[str], bbox_x: float
    ) -> Optional[float]:
        if not surface_type:
            return None
        if surface_type == "leading_edge":
            return 0.0
        if surface_type == "trailing_edge":
            return 180.0
        if surface_type == "tip":
            return -90.0
        if surface_type == "root":
            return 90.0
        if surface_type == "suction":
            return -30.0 if bbox_x < 0.5 else 30.0
        if surface_type == "pressure":
            return 210.0 if bbox_x < 0.5 else 150.0
        return None

    @staticmethod
    def _thermal_position_hint(
        bbox_x: float, bbox_y: float, bbox_w: float, bbox_h: float
    ) -> str:
        cx = bbox_x + bbox_w / 2
        cy = bbox_y + bbox_h / 2
        hint_parts = []
        if cy < 0.33:
            hint_parts.append("叶根区域")
        elif cy > 0.67:
            hint_parts.append("叶尖区域")
        else:
            hint_parts.append("中段")
        if cx < 0.25:
            hint_parts.append("前缘侧")
        elif cx > 0.75:
            hint_parts.append("后缘侧")
        else:
            hint_parts.append("中部")
        return " / ".join(hint_parts)

    @staticmethod
    async def has_open_reshoot_for_review(db: AsyncSession, review_label_id: int) -> bool:
        result = await db.execute(
            select(ReshootTask.id)
            .where(
                ReshootTask.review_label_id == review_label_id,
                ReshootTask.task_status.in_(
                    [ReshootTaskStatus.OPEN, ReshootTaskStatus.IN_PROGRESS]
                ),
            )
        )
        return result.scalar_one_or_none() is not None

    @staticmethod
    async def create_reshoot_task(
        db: AsyncSession,
        review_label: ReviewLabel,
        params: Optional[schemas.ReshootTaskCreateFromReview] = None,
        deadline_days: int = 7,
    ) -> ReshootTask:
        if await CRUDOperations.has_open_reshoot_for_review(db, review_label.id):
            raise ValueError(f"Open reshoot task already exists for review_label_id={review_label.id}")

        image = review_label.image
        if not image:
            raise ValueError("Review label must be associated with an image")

        from datetime import datetime as dt, timedelta

        severity = (
            ReshootSeverity(params.severity)
            if params and params.severity
            else CRUDOperations._severity_from_thermal_score(review_label.thermal_anomaly_score)
        )

        deadline = params.deadline if (params and params.deadline) else (dt.utcnow() + timedelta(days=deadline_days))

        bbox_x = review_label.bbox_x or 0.2
        bbox_y = review_label.bbox_y or 0.2
        bbox_w = review_label.bbox_width or 0.2
        bbox_h = review_label.bbox_height or 0.2

        suggested_camera_angle = (
            params.suggested_camera_angle
            if (params and params.suggested_camera_angle is not None)
            else CRUDOperations._estimate_camera_angle(image.surface_type, bbox_x)
        )

        thermal_position_hint = (
            params.thermal_position_hint
            if (params and params.thermal_position_hint)
            else CRUDOperations._thermal_position_hint(bbox_x, bbox_y, bbox_w, bbox_h)
        )

        task = ReshootTask(
            task_code=CRUDOperations._generate_task_code(),
            review_label_id=review_label.id,
            image_asset_id=image.id,
            blade_id=image.blade_id,
            turbine_id=image.blade.turbine_id if image.blade else image.blade_id,
            defect_type=review_label.defect_type,
            severity=severity,
            task_status=ReshootTaskStatus.OPEN,
            bbox_x=bbox_x,
            bbox_y=bbox_y,
            bbox_width=bbox_w,
            bbox_height=bbox_h,
            thermal_anomaly_score=review_label.thermal_anomaly_score,
            suggested_camera_angle=suggested_camera_angle,
            suggested_focal_length=params.suggested_focal_length if params else "50mm",
            flight_altitude_meters=params.flight_altitude_meters if params else 30.0,
            thermal_position_hint=thermal_position_hint,
            deadline=deadline,
            assigned_to=params.assigned_to if params else None,
            priority=params.priority if params else 5,
            notes=params.notes if params else None,
        )

        db.add(task)
        await db.flush()
        await db.refresh(task)
        return task

    @staticmethod
    async def dispatch_reshoot_tasks(
        db: AsyncSession,
        request: schemas.ReshootTaskDispatchRequest,
    ) -> schemas.ReshootTaskDispatchResult:
        stmt = (
            select(ReviewLabel)
            .options(
                selectinload(ReviewLabel.image).selectinload(ImageAsset.blade),
                selectinload(ReviewLabel.detection),
            )
            .where(ReviewLabel.defect_status == DefectStatus.NEEDS_RESHOOT)
        )

        conditions = []
        if request.min_severity:
            min_sev = ReshootSeverity(request.min_severity)
            severity_score_map = {
                ReshootSeverity.LOW: 0.0,
                ReshootSeverity.MEDIUM: 3.0,
                ReshootSeverity.HIGH: 6.0,
                ReshootSeverity.CRITICAL: 8.0,
            }
            min_score = severity_score_map.get(min_sev, 0.0)
            conditions.append(ReviewLabel.thermal_anomaly_score >= min_score)
        if request.turbine_id:
            conditions.append(ImageAsset.id.in_(
                select(ImageAsset.id).where(ImageAsset.blade_id.in_(
                    select(Blade.id).where(Blade.turbine_id == request.turbine_id)
                ))
            ))
        if request.blade_id:
            conditions.append(ImageAsset.id.in_(
                select(ImageAsset.id).where(ImageAsset.blade_id == request.blade_id)
            ))
        if request.min_thermal_score is not None:
            conditions.append(ReviewLabel.thermal_anomaly_score >= request.min_thermal_score)
        if request.defect_type:
            conditions.append(ReviewLabel.defect_type == DefectType(request.defect_type))

        if conditions:
            stmt = stmt.join(ImageAsset, ReviewLabel.image_id == ImageAsset.id).where(and_(*conditions))

        result = await db.execute(stmt)
        reviews_needing_reshoot = result.scalars().all()

        created_ids: List[int] = []
        skipped_existing = 0
        skipped_invalid = 0

        from datetime import timedelta
        for review in reviews_needing_reshoot:
            try:
                task = await CRUDOperations.create_reshoot_task(
                    db,
                    review,
                    deadline_days=request.deadline_days or 7,
                )
                if request.auto_assign_to:
                    task.assigned_to = request.auto_assign_to
                created_ids.append(task.id)
            except ValueError:
                skipped_existing += 1
            except Exception:
                skipped_invalid += 1

        await db.flush()
        for task_id in created_ids:
            t = await db.get(ReshootTask, task_id)
            if t:
                await db.refresh(t)

        return schemas.ReshootTaskDispatchResult(
            tasks_created=len(created_ids),
            tasks_skipped_existing=skipped_existing,
            tasks_skipped_invalid=skipped_invalid,
            task_ids=created_ids,
        )

    @staticmethod
    async def get_reshoot_task(
        db: AsyncSession, task_id: int, with_relations: bool = True
    ) -> Optional[ReshootTask]:
        stmt = select(ReshootTask).where(ReshootTask.id == task_id)
        if with_relations:
            stmt = stmt.options(
                selectinload(ReshootTask.turbine),
                selectinload(ReshootTask.blade),
                selectinload(ReshootTask.image_asset),
                selectinload(ReshootTask.review_label),
            )
        result = await db.execute(stmt)
        return result.scalar_one_or_none()

    @staticmethod
    async def list_reshoot_tasks(
        db: AsyncSession,
        turbine_id: Optional[int] = None,
        blade_id: Optional[int] = None,
        task_status: Optional[str] = None,
        severity: Optional[str] = None,
        defect_type: Optional[str] = None,
        assigned_to: Optional[str] = None,
        only_overdue: bool = False,
        page: int = 1,
        page_size: int = 50,
    ) -> Tuple[List[ReshootTask], int]:
        stmt = (
            select(ReshootTask)
            .options(
                selectinload(ReshootTask.turbine),
                selectinload(ReshootTask.blade),
                selectinload(ReshootTask.image_asset),
                selectinload(ReshootTask.review_label),
            )
        )
        count_stmt = select(func.count(ReshootTask.id))

        conditions = []
        if turbine_id:
            conditions.append(ReshootTask.turbine_id == turbine_id)
        if blade_id:
            conditions.append(ReshootTask.blade_id == blade_id)
        if task_status:
            conditions.append(ReshootTask.task_status == ReshootTaskStatus(task_status))
        if severity:
            conditions.append(ReshootTask.severity == ReshootSeverity(severity))
        if defect_type:
            conditions.append(ReshootTask.defect_type == DefectType(defect_type))
        if assigned_to:
            conditions.append(ReshootTask.assigned_to == assigned_to)
        if only_overdue:
            from datetime import datetime as dt
            conditions.append(ReshootTask.deadline < dt.utcnow())
            conditions.append(
                ReshootTask.task_status.in_(
                    [ReshootTaskStatus.OPEN, ReshootTaskStatus.IN_PROGRESS]
                )
            )

        if conditions:
            stmt = stmt.where(and_(*conditions))
            count_stmt = count_stmt.where(and_(*conditions))

        stmt = stmt.order_by(
            ReshootTask.priority.desc(),
            ReshootTask.created_at.desc(),
        )

        total = (await db.execute(count_stmt)).scalar() or 0
        offset = (page - 1) * page_size
        stmt = stmt.offset(offset).limit(page_size)

        result = await db.execute(stmt)
        return result.scalars().all(), total

    @staticmethod
    async def update_reshoot_task(
        db: AsyncSession, task_id: int, obj_in: schemas.ReshootTaskUpdate
    ) -> Optional[ReshootTask]:
        task = await CRUDOperations.get_reshoot_task(db, task_id)
        if not task:
            return None

        update_data = obj_in.model_dump(exclude_unset=True)

        if "severity" in update_data and update_data["severity"]:
            update_data["severity"] = ReshootSeverity(update_data["severity"])
        if "task_status" in update_data and update_data["task_status"]:
            update_data["task_status"] = ReshootTaskStatus(update_data["task_status"])

        for key, value in update_data.items():
            if value is not None:
                setattr(task, key, value)

        await db.flush()
        await db.refresh(task)
        return task

    @staticmethod
    async def close_reshoot_task(
        db: AsyncSession,
        task_id: int,
        obj_in: schemas.ReshootTaskClose,
        completed: bool = False,
    ) -> Optional[ReshootTask]:
        task = await CRUDOperations.get_reshoot_task(db, task_id)
        if not task:
            return None

        if task.task_status in (ReshootTaskStatus.COMPLETED, ReshootTaskStatus.CANCELLED):
            raise ValueError(f"ReshootTask {task_id} is already {task.task_status.value}, cannot close again")

        from datetime import datetime as dt
        task.task_status = ReshootTaskStatus.COMPLETED if completed else ReshootTaskStatus.CANCELLED
        task.closed_at = dt.utcnow()
        task.closed_by = obj_in.closed_by
        task.closure_notes = obj_in.closure_notes

        await db.flush()
        await db.refresh(task)
        return task

    @staticmethod
    async def cancel_reshoots_for_review(
        db: AsyncSession,
        review_label_id: int,
        closed_by: str,
        closure_notes: Optional[str] = None,
    ) -> int:
        from datetime import datetime as dt
        result = await db.execute(
            update(ReshootTask)
            .where(
                ReshootTask.review_label_id == review_label_id,
                ReshootTask.task_status.in_(
                    [ReshootTaskStatus.OPEN, ReshootTaskStatus.IN_PROGRESS]
                ),
            )
            .values(
                task_status=ReshootTaskStatus.CANCELLED,
                closed_at=dt.utcnow(),
                closed_by=closed_by,
                closure_notes=closure_notes or "Defect status changed, auto-cancelled",
            )
        )
        return result.rowcount or 0


crud = CRUDOperations()
