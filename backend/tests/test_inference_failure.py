import pytest
import asyncio
from datetime import datetime
from app.models import InferenceStatus, ImageAsset
from sqlalchemy import select


class TestInferenceFailure:
    @pytest.mark.asyncio
    async def test_sync_inference_simulated_failure(self, client, sample_image):
        response = await client.post(
            f"/api/inference/simulate/{sample_image.id}",
            params={"force_failure": "true", "seed": 42}
        )
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "failed"
        assert "error" in data
        assert data["detections"] == []

    @pytest.mark.asyncio
    async def test_sync_inference_success_with_seed(self, client, sample_image, test_session):
        response = await client.post(
            f"/api/inference/simulate/{sample_image.id}",
            params={"seed": 12345}
        )
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "completed"
        assert "model_version" in data
        assert "inference_time_ms" in data
        assert isinstance(data["detections"], list)

        from sqlalchemy import func
        from app.models import ModelDetection
        count_result = await test_session.execute(
            select(func.count(ModelDetection.id)).where(ModelDetection.image_id == sample_image.id)
        )
        db_count = count_result.scalar() or 0
        assert db_count == len(data["detections"])

    @pytest.mark.asyncio
    async def test_validate_bbox_normal_case(self, client):
        response = await client.post(
            "/api/inference/validate-bbox",
            params={
                "bbox_x": 0.1,
                "bbox_y": 0.2,
                "bbox_width": 0.3,
                "bbox_height": 0.4,
                "auto_clamp": "true"
            }
        )
        assert response.status_code == 200
        data = response.json()
        assert data["valid"] is True
        assert "error" not in data

    @pytest.mark.asyncio
    async def test_validate_bbox_negative_coordinates(self, client):
        response = await client.post(
            "/api/inference/validate-bbox",
            params={
                "bbox_x": -0.05,
                "bbox_y": 0.2,
                "bbox_width": 0.3,
                "bbox_height": 0.4,
                "auto_clamp": "true"
            }
        )
        assert response.status_code == 200
        data = response.json()
        assert data["valid"] is False
        assert "error" in data
        assert "clamped" in data
        assert data["clamped"]["bbox_x"] == 0.0

    @pytest.mark.asyncio
    async def test_validate_bbox_exceeds_boundary(self, client):
        response = await client.post(
            "/api/inference/validate-bbox",
            params={
                "bbox_x": 0.8,
                "bbox_y": 0.8,
                "bbox_width": 0.3,
                "bbox_height": 0.3,
                "auto_clamp": "true"
            }
        )
        assert response.status_code == 200
        data = response.json()
        assert data["valid"] is False
        assert "clamped" in data
        clamped = data["clamped"]
        assert clamped["bbox_x"] + clamped["bbox_width"] <= 1.001
        assert clamped["bbox_y"] + clamped["bbox_height"] <= 1.001

    @pytest.mark.asyncio
    async def test_submit_inference_tasks_then_status(self, client, sample_image):
        submit_response = await client.post(
            "/api/inference/tasks",
            json={"image_ids": [sample_image.id]}
        )
        assert submit_response.status_code == 200
        submit_data = submit_response.json()
        assert submit_data["submitted_tasks"] == 1
        assert len(submit_data["task_ids"]) == 1

        task_id = submit_data["task_ids"][0]
        status_response = await client.get(f"/api/inference/tasks/{task_id}")
        assert status_response.status_code == 200
        status_data = status_response.json()
        assert status_data["task_id"] == task_id
        assert status_data["image_id"] == sample_image.id
        assert "status" in status_data

    @pytest.mark.asyncio
    async def test_submit_inference_invalid_image(self, client):
        response = await client.post(
            "/api/inference/tasks",
            json={"image_ids": [99999]}
        )
        assert response.status_code == 200
        data = response.json()
        assert data["submitted_tasks"] == 0
        assert len(data["skipped"]) == 1

    @pytest.mark.asyncio
    async def test_submit_empty_list(self, client):
        response = await client.post(
            "/api/inference/tasks",
            json={"image_ids": []}
        )
        assert response.status_code == 400
