import pytest
import asyncio
import io
import os
import sys
from pathlib import Path
from datetime import datetime
from PIL import Image

sys.path.insert(0, str(Path(__file__).parent.parent))

from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from sqlalchemy.orm import declarative_base
from httpx import AsyncClient, ASGITransport

from app.config import get_settings
from app.database import get_db, Base
from app.main import app as fastapi_app
from app.models import (
    Turbine, Blade, InspectionBatch, ImageAsset,
    ModelDetection, ReviewLabel, DefectType, DefectStatus, InferenceStatus
)
from app.services.storage import ObjectStorageService

settings = get_settings()

TEST_DB_PATH = "./test_windblade.db"
TEST_STORAGE_PATH = "./test_storage"


@pytest.fixture(scope="function")
async def test_engine():
    db_url = f"sqlite+aiosqlite:///{TEST_DB_PATH}"
    engine = create_async_engine(db_url, echo=False, future=True)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    await engine.dispose()
    if os.path.exists(TEST_DB_PATH):
        try:
            os.remove(TEST_DB_PATH)
        except:
            pass


@pytest.fixture(scope="function")
async def test_session(test_engine):
    TestSessionLocal = async_sessionmaker(
        test_engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False
    )
    session = TestSessionLocal()
    try:
        yield session
    finally:
        await session.rollback()
        await session.close()


@pytest.fixture(scope="function")
async def test_storage():
    os.makedirs(TEST_STORAGE_PATH, exist_ok=True)
    old_base = settings.STORAGE_BASE_PATH
    settings.STORAGE_BASE_PATH = TEST_STORAGE_PATH
    storage = ObjectStorageService()
    storage.base_path = TEST_STORAGE_PATH
    storage._ensure_directories()
    yield storage
    settings.STORAGE_BASE_PATH = old_base
    import shutil
    if os.path.exists(TEST_STORAGE_PATH):
        try:
            shutil.rmtree(TEST_STORAGE_PATH)
        except:
            pass


@pytest.fixture(scope="function")
def sample_image_bytes():
    img = Image.new('RGB', (640, 480), color=(128, 128, 128))
    buf = io.BytesIO()
    img.save(buf, format='JPEG')
    buf.seek(0)
    return buf.read()


@pytest.fixture(scope="function")
def sample_image_bytes_2():
    img = Image.new('RGB', (800, 600), color=(200, 50, 50))
    buf = io.BytesIO()
    img.save(buf, format='JPEG')
    buf.seek(0)
    return buf.read()


@pytest.fixture(scope="function")
async def sample_turbine(test_session):
    turbine = Turbine(
        turbine_code="WT-TEST-001",
        farm_name="测试风电场",
        location="东海",
        capacity_kw=3000,
        installation_date=datetime(2023, 6, 1),
    )
    test_session.add(turbine)
    await test_session.flush()
    await test_session.commit()
    await test_session.refresh(turbine)
    return turbine


@pytest.fixture(scope="function")
async def sample_blade(test_session, sample_turbine):
    blade = Blade(
        turbine_id=sample_turbine.id,
        blade_number="1",
        blade_serial="BL-TEST-2023-001",
        length_meters=75.5,
        manufacturer="测试叶片公司",
    )
    test_session.add(blade)
    await test_session.flush()
    await test_session.commit()
    await test_session.refresh(blade)
    return blade


@pytest.fixture(scope="function")
async def sample_batch(test_session, sample_turbine):
    batch = InspectionBatch(
        batch_code="BATCH-TEST-20260101-001",
        turbine_id=sample_turbine.id,
        inspection_date=datetime(2026, 1, 1),
        inspector_name="测试巡检员",
        weather_condition="晴朗",
        status="uploading",
        total_images=0,
        processed_images=0,
    )
    test_session.add(batch)
    await test_session.flush()
    await test_session.commit()
    await test_session.refresh(batch)
    return batch


@pytest.fixture(scope="function")
async def sample_image(test_session, sample_batch, sample_blade, sample_image_bytes, test_storage):
    storage_path, thumbnail_path, width, height, file_size, file_hash = await test_storage.save_image(
        batch_code=sample_batch.batch_code,
        filename="test_image_1.jpg",
        file_content=sample_image_bytes
    )
    image = ImageAsset(
        batch_id=sample_batch.id,
        blade_id=sample_blade.id,
        original_filename="test_image_1.jpg",
        storage_path=storage_path,
        thumbnail_path=thumbnail_path,
        file_hash=file_hash,
        image_width=width,
        image_height=height,
        file_size=file_size,
        surface_type="pressure",
        seq_number=0,
        inference_status=InferenceStatus.COMPLETED,
    )
    test_session.add(image)
    await test_session.flush()
    await test_session.commit()
    await test_session.refresh(image)
    return image


@pytest.fixture(scope="function")
async def sample_detection(test_session, sample_image):
    detection = ModelDetection(
        image_id=sample_image.id,
        defect_type=DefectType.DEBONDING,
        confidence=0.92,
        bbox_x=0.25,
        bbox_y=0.30,
        bbox_width=0.20,
        bbox_height=0.15,
        thermal_anomaly_score=6.5,
        max_temperature=42.5,
        min_temperature=25.0,
        avg_temperature=33.2,
        model_version="ir-defect-v2.1.0-sim",
        inference_time_ms=1250.5,
        raw_result={"mock": True},
    )
    test_session.add(detection)
    await test_session.flush()
    await test_session.commit()
    await test_session.refresh(detection)
    return detection


@pytest.fixture(scope="function")
async def sample_review(test_session, sample_image, sample_detection):
    review = ReviewLabel(
        image_id=sample_image.id,
        detection_id=sample_detection.id,
        defect_type=DefectType.DEBONDING,
        defect_status=DefectStatus.PENDING_REVIEW,
        reviewer_notes="待人工复核",
        reviewer_name="测试复核员",
        bbox_x=sample_detection.bbox_x,
        bbox_y=sample_detection.bbox_y,
        bbox_width=sample_detection.bbox_width,
        bbox_height=sample_detection.bbox_height,
        thermal_anomaly_score=sample_detection.thermal_anomaly_score,
        is_manual_annotation=False,
        overrides_detection=False,
    )
    test_session.add(review)
    await test_session.flush()
    await test_session.commit()
    await test_session.refresh(review)
    return review


@pytest.fixture(scope="function")
async def client(test_engine, test_session, test_storage):
    settings.STORAGE_BASE_PATH = TEST_STORAGE_PATH
    _session = test_session

    async def override_get_db():
        yield _session

    fastapi_app.dependency_overrides[get_db] = override_get_db

    transport = ASGITransport(app=fastapi_app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac

    fastapi_app.dependency_overrides.clear()
