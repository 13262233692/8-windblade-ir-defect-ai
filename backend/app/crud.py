from typing import Optional, List, Tuple
from sqlalchemy import select, func, update, and_, or_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from app.models import (
    Turbine, Blade, InspectionBatch, ImageAsset, ModelDetection, ReviewLabel,
    DefectType, DefectStatus, InferenceStatus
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


crud = CRUDOperations()
