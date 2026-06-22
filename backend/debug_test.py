import asyncio
import sys
import os
sys.path.insert(0, '.')

async def test_update_status():
    from app.database import Base
    from app.models import (
        Turbine, Blade, InspectionBatch, ImageAsset, ModelDetection,
        ReviewLabel, DefectStatus, DefectType, InferenceStatus
    )
    from app.crud import CRUDOperations
    from app import schemas
    from datetime import datetime
    from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker

    test_db_path = '/tmp/test_debug.db'
    
    if os.path.exists(test_db_path):
        os.remove(test_db_path)
    
    db_url = f'sqlite+aiosqlite:///{test_db_path}'
    engine = create_async_engine(db_url, echo=False, future=True)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    
    TestSessionLocal = async_sessionmaker(
        engine, class_=AsyncSession, expire_on_commit=False, autoflush=False
    )
    session = TestSessionLocal()
    
    try:
        turbine = Turbine(turbine_code='TEST-001', farm_name='Test Farm', capacity_kw=3000)
        session.add(turbine)
        await session.flush()
        
        blade = Blade(turbine_id=turbine.id, blade_number='1', length_meters=75.5)
        session.add(blade)
        await session.flush()
        
        batch = InspectionBatch(
            batch_code='BATCH-TEST-001',
            turbine_id=turbine.id,
            inspection_date=datetime(2026, 1, 1),
            status='completed',
            total_images=1, processed_images=1
        )
        session.add(batch)
        await session.flush()
        
        image = ImageAsset(
            batch_id=batch.id,
            blade_id=blade.id,
            original_filename='test.jpg',
            storage_path='test.jpg',
            thumbnail_path='test_thumb.jpg',
            file_hash='abc123',
            image_width=640,
            image_height=480,
            file_size=10000,
            surface_type='pressure',
            seq_number=0,
            inference_status=InferenceStatus.COMPLETED,
        )
        session.add(image)
        await session.flush()
        
        detection = ModelDetection(
            image_id=image.id,
            defect_type=DefectType.DEBONDING,
            confidence=0.9,
            bbox_x=0.25, bbox_y=0.3, bbox_width=0.2, bbox_height=0.15,
            thermal_anomaly_score=6.5,
            model_version='v1',
        )
        session.add(detection)
        await session.flush()
        
        review = ReviewLabel(
            image_id=image.id,
            detection_id=detection.id,
            defect_type=DefectType.DEBONDING,
            defect_status=DefectStatus.PENDING_REVIEW,
            reviewer_name='test',
            bbox_x=0.25, bbox_y=0.3, bbox_width=0.2, bbox_height=0.15,
            thermal_anomaly_score=6.5,
            is_manual_annotation=False,
            overrides_detection=False,
        )
        session.add(review)
        await session.flush()
        await session.commit()
        await session.refresh(review)
        
        print(f'初始状态: {review.defect_status}')
        print(f'初始状态类型: {type(review.defect_status)}')
        print(f'初始状态值: {review.defect_status.value}')
        
        # 更新状态
        update_data = schemas.ReviewLabelUpdate(defect_status='needs_reshoot', reviewer_name='test2')
        updated = await CRUDOperations.update_review_label(session, review.id, update_data)
        await session.flush()
        
        print(f'更新后状态: {updated.defect_status}')
        print(f'更新后状态类型: {type(updated.defect_status)}')
        print(f'更新后状态值: {updated.defect_status.value}')
        print(f'比较结果: {updated.defect_status == DefectStatus.NEEDS_RESHOOT}')
        print(f'DefectStatus.NEEDS_RESHOOT: {DefectStatus.NEEDS_RESHOOT}')
        print(f'DefectStatus.NEEDS_RESHOOT类型: {type(DefectStatus.NEEDS_RESHOOT)}')
        
        # 尝试创建任务
        review_full = await CRUDOperations.get_review_label_with_image(session, review.id)
        print(f'review_full: {review_full}')
        print(f'review_full.image: {review_full.image}')
        print(f'review_full.image.blade: {review_full.image.blade}')
        
        try:
            task = await CRUDOperations.create_reshoot_task(session, review_full)
            print(f'任务创建成功: {task.task_code}')
            print(f'任务状态: {task.task_status}')
            print(f'任务严重度: {task.severity}')
        except Exception as e:
            print(f'任务创建失败: {e}')
            import traceback
            traceback.print_exc()
        
        await session.commit()
        
    finally:
        await session.close()
        await engine.dispose()
        if os.path.exists(test_db_path):
            os.remove(test_db_path)

asyncio.run(test_update_status())
