import pytest
import io
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from app.models import ImageAsset, InspectionBatch


class TestDuplicateImages:
    @pytest.mark.asyncio
    async def test_upload_duplicate_image_in_same_batch(
        self, client, sample_batch, sample_blade, sample_image_bytes, test_session, test_storage
    ):
        upload_url = f"/api/batches/{sample_batch.id}/upload"
        files_data = {
            "files": ("test_dup_1.jpg", sample_image_bytes, "image/jpeg"),
        }
        data = {
            "blade_number": sample_blade.blade_number,
            "surface_type": "pressure",
            "auto_inference": "false",
        }

        response1 = await client.post(
            upload_url,
            files=[("files", ("image1.jpg", sample_image_bytes, "image/jpeg"))],
            data=data,
        )
        assert response1.status_code == 200
        data1 = response1.json()
        assert data1["uploaded_images"] == 1
        assert data1["duplicate_images"] == 0

        response2 = await client.post(
            upload_url,
            files=[("files", ("image2.jpg", sample_image_bytes, "image/jpeg"))],
            data=data,
        )
        assert response2.status_code == 200
        data2 = response2.json()
        assert data2["uploaded_images"] == 0
        assert data2["duplicate_images"] == 1

        batch_after = await client.get(f"/api/batches/{sample_batch.id}")
        batch_data = batch_after.json()
        assert batch_data["total_images"] == 1

        count_result = await test_session.execute(
            select(func.count(ImageAsset.id)).where(ImageAsset.batch_id == sample_batch.id)
        )
        total_in_db = count_result.scalar() or 0
        assert total_in_db == 1

    @pytest.mark.asyncio
    async def test_upload_different_images_not_duplicate(
        self, client, sample_batch, sample_blade, sample_image_bytes, sample_image_bytes_2, test_session
    ):
        upload_url = f"/api/batches/{sample_batch.id}/upload"
        data = {
            "blade_number": sample_blade.blade_number,
            "surface_type": "pressure",
            "auto_inference": "false",
        }

        response1 = await client.post(
            upload_url,
            files=[("files", ("image_a.jpg", sample_image_bytes, "image/jpeg"))],
            data=data,
        )
        assert response1.status_code == 200
        data1 = response1.json()
        assert data1["uploaded_images"] == 1

        response2 = await client.post(
            upload_url,
            files=[("files", ("image_b.jpg", sample_image_bytes_2, "image/jpeg"))],
            data=data,
        )
        assert response2.status_code == 200
        data2 = response2.json()
        assert data2["uploaded_images"] == 1
        assert data2["duplicate_images"] == 0

        count_result = await test_session.execute(
            select(func.count(ImageAsset.id)).where(ImageAsset.batch_id == sample_batch.id)
        )
        total_in_db = count_result.scalar() or 0
        assert total_in_db == 2

    @pytest.mark.asyncio
    async def test_upload_multiple_with_one_duplicate(
        self, client, sample_batch, sample_blade, sample_image_bytes, sample_image_bytes_2, test_session
    ):
        upload_url = f"/api/batches/{sample_batch.id}/upload"
        data = {
            "blade_number": sample_blade.blade_number,
            "auto_inference": "false",
        }

        response1 = await client.post(
            upload_url,
            files=[("files", ("a.jpg", sample_image_bytes, "image/jpeg"))],
            data=data,
        )
        assert response1.json()["uploaded_images"] == 1

        response2 = await client.post(
            upload_url,
            files=[
                ("files", ("a_dup.jpg", sample_image_bytes, "image/jpeg")),
                ("files", ("b.jpg", sample_image_bytes_2, "image/jpeg")),
            ],
            data=data,
        )
        result = response2.json()
        assert result["uploaded_images"] == 1
        assert result["duplicate_images"] == 1

        count_result = await test_session.execute(
            select(func.count(ImageAsset.id)).where(ImageAsset.batch_id == sample_batch.id)
        )
        assert count_result.scalar() == 2

    @pytest.mark.asyncio
    async def test_same_image_in_different_batches_allowed(
        self, client, sample_turbine, sample_blade, sample_image_bytes, test_session
    ):
        from app.models import InspectionBatch
        from datetime import datetime

        batch1 = InspectionBatch(
            batch_code="BATCH-DUP-TEST-1",
            turbine_id=sample_turbine.id,
            inspection_date=datetime(2026, 1, 1),
            status="uploading",
        )
        batch2 = InspectionBatch(
            batch_code="BATCH-DUP-TEST-2",
            turbine_id=sample_turbine.id,
            inspection_date=datetime(2026, 1, 2),
            status="uploading",
        )
        test_session.add_all([batch1, batch2])
        await test_session.flush()

        data = {"blade_number": sample_blade.blade_number, "auto_inference": "false"}

        r1 = await client.post(
            f"/api/batches/{batch1.id}/upload",
            files=[("files", ("img.jpg", sample_image_bytes, "image/jpeg"))],
            data=data,
        )
        assert r1.json()["uploaded_images"] == 1

        r2 = await client.post(
            f"/api/batches/{batch2.id}/upload",
            files=[("files", ("img.jpg", sample_image_bytes, "image/jpeg"))],
            data=data,
        )
        assert r2.json()["uploaded_images"] == 1
        assert r2.json()["duplicate_images"] == 0

        count1 = await test_session.execute(
            select(func.count(ImageAsset.id)).where(ImageAsset.batch_id == batch1.id)
        )
        count2 = await test_session.execute(
            select(func.count(ImageAsset.id)).where(ImageAsset.batch_id == batch2.id)
        )
        assert count1.scalar() == 1
        assert count2.scalar() == 1
