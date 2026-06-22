import asyncio
import sys
import os
sys.path.insert(0, '.')

async def test_api_update():
    from app.database import Base, get_db
    from app.models import (
        Turbine, Blade, InspectionBatch, ImageAsset, ModelDetection,
        ReviewLabel, DefectStatus, DefectType, InferenceStatus
    )
    from app.crud import CRUDOperations, crud
    from app import schemas
    from app.main import app as fastapi_app
    from datetime import datetime
    from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
    from httpx import AsyncClient, ASGITransport

    test_db_path = '/tmp/test_api_debug.db'
    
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
    
    # 创建基础数据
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
    print(f'review id: {review.id}')
    
    # 覆盖 get_db 依赖
    async def _get_test_db():
        yield session
    
    fastapi_app.dependency_overrides[get_db] = _get_test_db
    
    transport = ASGITransport(app=fastapi_app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        # 调用 PATCH
        response = await client.patch(
            f"/api/reviews/{review.id}",
            json={
                "defect_status": "needs_reshoot",
                "reviewer_name": "test_reviewer",
                "reviewer_notes": "改为需复拍",
            },
        )
        print(f'PATCH status: {response.status_code}')
        print(f'PATCH response: {response.json()}')
        
        # 查任务列表
        task_response = await client.get("/api/reshoot/tasks")
        print(f'任务列表 status: {task_response.status_code}')
        print(f'任务列表: {task_response.json()}')
        
        # 直接从 DB 查
        from app.models import ReshootTask
        result = await session.execute(
            __import__('sqlalchemy').select(ReshootTask)
        )
        tasks = result.scalars().all()
        print(f'直接从 DB 查任务数: {len(tasks)}')
        for t in tasks:
            print(f'  - {t.task_code}: {t.task_status}')
    
    fastapi_app.dependency_overrides.clear()
    await session.close()
    await engine.dispose()
    if os.path.exists(test_db_path):
        os.remove(test_db_path)

try:
    asyncio.run(test_api_update())
except Exception as e:
    print(f"Error: {e}")
    import traceback
    traceback.print_exc()