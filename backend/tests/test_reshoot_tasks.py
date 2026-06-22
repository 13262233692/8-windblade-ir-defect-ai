import pytest
from datetime import datetime, timedelta
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from httpx import AsyncClient

from app.models import (
    ReviewLabel, DefectStatus, DefectType,
    ReshootTask, ReshootTaskStatus, ReshootSeverity,
    Turbine, Blade, ImageAsset, ModelDetection, InferenceStatus
)
from app import crud, schemas


@pytest.fixture(scope="function")
async def sample_review_needs_reshoot(test_session, sample_image, sample_detection):
    review = ReviewLabel(
        image_id=sample_image.id,
        detection_id=sample_detection.id,
        defect_type=DefectType.DEBONDING,
        defect_status=DefectStatus.NEEDS_RESHOOT,
        reviewer_notes="缺陷不清晰，需要复拍",
        reviewer_name="测试复核员",
        bbox_x=sample_detection.bbox_x,
        bbox_y=sample_detection.bbox_y,
        bbox_width=sample_detection.bbox_width,
        bbox_height=sample_detection.bbox_height,
        thermal_anomaly_score=sample_detection.thermal_anomaly_score,
        is_manual_annotation=False,
        overrides_detection=True,
    )
    test_session.add(review)
    await test_session.flush()
    await test_session.commit()
    await test_session.refresh(review)
    return review


@pytest.fixture(scope="function")
async def sample_review_needs_reshoot_2(test_session, sample_image_2, sample_detection_2):
    review = ReviewLabel(
        image_id=sample_image_2.id,
        detection_id=sample_detection_2.id,
        defect_type=DefectType.WATER_INTRUSION,
        defect_status=DefectStatus.NEEDS_RESHOOT,
        reviewer_notes="进水缺陷需复拍确认",
        reviewer_name="测试复核员",
        bbox_x=sample_detection_2.bbox_x,
        bbox_y=sample_detection_2.bbox_y,
        bbox_width=sample_detection_2.bbox_width,
        bbox_height=sample_detection_2.bbox_height,
        thermal_anomaly_score=sample_detection_2.thermal_anomaly_score,
        is_manual_annotation=False,
        overrides_detection=True,
    )
    test_session.add(review)
    await test_session.flush()
    await test_session.commit()
    await test_session.refresh(review)
    return review


@pytest.fixture(scope="function")
async def sample_batch_2(test_session, sample_turbine):
    batch = type('MockBatch', (), {
        'id': test_session,
        'batch_code': 'BATCH-TEST-2',
    })()
    from app.models import InspectionBatch
    batch = InspectionBatch(
        batch_code="BATCH-TEST-2026-002",
        turbine_id=sample_turbine.id,
        inspection_date=datetime(2026, 1, 15),
        status="completed",
        total_images=1,
        processed_images=1,
    )
    test_session.add(batch)
    await test_session.flush()
    await test_session.commit()
    await test_session.refresh(batch)
    return batch


@pytest.fixture(scope="function")
async def sample_image_2(test_session, sample_batch_2, sample_blade, sample_image_bytes_2, test_storage):
    storage_path, thumbnail_path, width, height, file_size, file_hash = await test_storage.save_image(
        batch_code=sample_batch_2.batch_code,
        filename="test_image_2.jpg",
        file_content=sample_image_bytes_2,
    )
    image = ImageAsset(
        batch_id=sample_batch_2.id,
        blade_id=sample_blade.id,
        original_filename="test_image_2.jpg",
        storage_path=storage_path,
        thumbnail_path=thumbnail_path,
        file_hash=file_hash,
        image_width=width,
        image_height=height,
        file_size=file_size,
        surface_type="suction",
        seq_number=0,
        inference_status=InferenceStatus.COMPLETED,
    )
    test_session.add(image)
    await test_session.flush()
    await test_session.commit()
    await test_session.refresh(image)
    return image


@pytest.fixture(scope="function")
async def sample_detection_2(test_session, sample_image_2):
    detection = ModelDetection(
        image_id=sample_image_2.id,
        defect_type=DefectType.WATER_INTRUSION,
        confidence=0.88,
        bbox_x=0.60,
        bbox_y=0.40,
        bbox_width=0.18,
        bbox_height=0.22,
        thermal_anomaly_score=8.5,
        max_temperature=55.0,
        min_temperature=22.0,
        avg_temperature=38.5,
        model_version="ir-defect-v2.1.0-sim",
        inference_time_ms=1100.0,
        raw_result={"mock": True},
    )
    test_session.add(detection)
    await test_session.flush()
    await test_session.commit()
    await test_session.refresh(detection)
    return detection


@pytest.fixture(scope="function")
async def sample_reshoot_task(test_session, sample_review_needs_reshoot):
    review_full = await crud.CRUDOperations.get_review_label_with_image(
        test_session, sample_review_needs_reshoot.id
    )
    task = await crud.CRUDOperations.create_reshoot_task(test_session, review_full)
    return task


class TestReshootTaskCreation:

    @pytest.mark.asyncio
    async def test_create_reshoot_task_from_needs_reshoot_review(
        self, test_session: AsyncSession, sample_review_needs_reshoot
    ):
        review_full = await crud.CRUDOperations.get_review_label_with_image(
            test_session, sample_review_needs_reshoot.id
        )
        task = await crud.CRUDOperations.create_reshoot_task(test_session, review_full)

        assert task is not None
        assert task.review_label_id == sample_review_needs_reshoot.id
        assert task.image_asset_id == sample_review_needs_reshoot.image_id
        assert task.defect_type == DefectType.DEBONDING
        assert task.task_status == ReshootTaskStatus.OPEN
        assert task.severity == ReshootSeverity.HIGH
        assert task.thermal_position_hint is not None
        assert task.deadline is not None
        assert task.task_code.startswith("RSHT-")
        assert abs(task.deadline - (datetime.utcnow() + timedelta(days=7))).total_seconds() < 60

    @pytest.mark.asyncio
    async def test_severity_mapping_from_thermal_score(self, test_session: AsyncSession):
        from app.crud import CRUDOperations
        severity_fn = CRUDOperations._severity_from_thermal_score

        assert severity_fn(1.5) == ReshootSeverity.LOW
        assert severity_fn(2.9) == ReshootSeverity.LOW
        assert severity_fn(3.0) == ReshootSeverity.MEDIUM
        assert severity_fn(5.9) == ReshootSeverity.MEDIUM
        assert severity_fn(6.0) == ReshootSeverity.HIGH
        assert severity_fn(7.9) == ReshootSeverity.HIGH
        assert severity_fn(8.0) == ReshootSeverity.CRITICAL
        assert severity_fn(10.0) == ReshootSeverity.CRITICAL

    @pytest.mark.asyncio
    async def test_suggested_camera_angle_by_surface_type(self, test_session: AsyncSession):
        from app.crud import CRUDOperations
        angle_fn = CRUDOperations._estimate_camera_angle

        assert angle_fn("pressure", 0.2) == 210.0
        assert angle_fn("pressure", 0.7) == 150.0
        assert angle_fn("suction", 0.2) == -30.0
        assert angle_fn("suction", 0.7) == 30.0
        assert angle_fn("leading_edge", 0.5) == 0.0
        assert angle_fn("trailing_edge", 0.5) == 180.0
        assert angle_fn("tip", 0.5) == -90.0
        assert angle_fn("root", 0.5) == 90.0
        assert angle_fn(None, 0.5) is None
        assert angle_fn("unknown", 0.5) is None

    @pytest.mark.asyncio
    async def test_thermal_position_hint_generation(self, test_session: AsyncSession):
        from app.crud import CRUDOperations
        hint_fn = CRUDOperations._thermal_position_hint

        h1 = hint_fn(0.05, 0.05, 0.2, 0.2)
        assert "叶根" in h1
        assert "前缘" in h1

        h2 = hint_fn(0.7, 0.7, 0.2, 0.2)
        assert "叶尖" in h2
        assert "后缘" in h2

        h3 = hint_fn(0.05, 0.4, 0.2, 0.2)
        assert "前缘" in h3
        assert "中段" in h3

        h4 = hint_fn(0.7, 0.4, 0.2, 0.2)
        assert "后缘" in h4
        assert "中段" in h4

        h5 = hint_fn(0.4, 0.4, 0.2, 0.2)
        assert "中段" in h5
        assert "中部" in h5


class TestReshootDuplicatePrevention:

    @pytest.mark.asyncio
    async def test_has_open_reshoot_check(
        self, test_session: AsyncSession, sample_review_needs_reshoot, sample_reshoot_task
    ):
        has_open = await crud.CRUDOperations.has_open_reshoot_for_review(
            test_session, sample_review_needs_reshoot.id
        )
        assert has_open is True

    @pytest.mark.asyncio
    async def test_cannot_create_duplicate_open_task(
        self, test_session: AsyncSession, sample_review_needs_reshoot, sample_reshoot_task
    ):
        review_full = await crud.CRUDOperations.get_review_label_with_image(
            test_session, sample_review_needs_reshoot.id
        )
        with pytest.raises(Exception):
            await crud.CRUDOperations.create_reshoot_task(test_session, review_full)

    @pytest.mark.asyncio
    async def test_cannot_create_duplicate_open_task_via_api(
        self, client: AsyncClient, sample_review_needs_reshoot, sample_reshoot_task
    ):
        response = await client.post(
            "/api/reshoot/tasks/from-review",
            json={"review_label_id": sample_review_needs_reshoot.id},
        )
        assert response.status_code == 400
        assert "open reshoot task" in response.json()["detail"].lower()

    @pytest.mark.asyncio
    async def test_after_close_can_create_new_task(
        self, test_session: AsyncSession, sample_review_needs_reshoot, sample_reshoot_task
    ):
        close_data = schemas.ReshootTaskClose(closed_by="tester", closure_notes="复拍完成")
        await crud.CRUDOperations.close_reshoot_task(
            test_session, sample_reshoot_task.id, close_data, completed=True
        )
        has_open = await crud.CRUDOperations.has_open_reshoot_for_review(
            test_session, sample_review_needs_reshoot.id
        )
        assert has_open is False

        review_full = await crud.CRUDOperations.get_review_label_with_image(
            test_session, sample_review_needs_reshoot.id
        )
        new_task = await crud.CRUDOperations.create_reshoot_task(test_session, review_full)
        assert new_task is not None
        assert new_task.id != sample_reshoot_task.id


class TestReshootDispatch:

    @pytest.mark.asyncio
    async def test_batch_dispatch_creates_multiple_tasks(
        self, test_session: AsyncSession, sample_review_needs_reshoot, sample_review_needs_reshoot_2
    ):
        req = schemas.ReshootTaskDispatchRequest(
            min_severity="low", deadline_days=5, auto_assign_to="drone_pilot_01"
        )
        result = await crud.CRUDOperations.dispatch_reshoot_tasks(test_session, req)

        assert result.tasks_created == 2
        assert result.tasks_skipped_existing == 0
        assert len(result.task_ids) == 2

        tasks_result = await crud.CRUDOperations.list_reshoot_tasks(test_session)
        assert tasks_result.total == 2
        for t in tasks_result.items:
            assert t.assigned_to == "drone_pilot_01"
            assert abs(t.deadline - (datetime.utcnow() + timedelta(days=5))).total_seconds() < 60

    @pytest.mark.asyncio
    async def test_dispatch_skips_existing_open_tasks(
        self, test_session: AsyncSession, sample_review_needs_reshoot, sample_review_needs_reshoot_2,
        sample_reshoot_task
    ):
        req = schemas.ReshootTaskDispatchRequest(min_severity="low")
        result = await crud.CRUDOperations.dispatch_reshoot_tasks(test_session, req)

        assert result.tasks_created == 1
        assert result.tasks_skipped_existing == 1
        assert len(result.task_ids) == 1

    @pytest.mark.asyncio
    async def test_dispatch_filters_by_severity(
        self, test_session: AsyncSession, sample_review_needs_reshoot, sample_review_needs_reshoot_2
    ):
        req = schemas.ReshootTaskDispatchRequest(min_severity="critical")
        result = await crud.CRUDOperations.dispatch_reshoot_tasks(test_session, req)

        assert result.tasks_created == 1
        assert result.tasks_skipped_invalid == 1

    @pytest.mark.asyncio
    async def test_dispatch_filters_by_defect_type(
        self, test_session: AsyncSession, sample_review_needs_reshoot, sample_review_needs_reshoot_2
    ):
        req = schemas.ReshootTaskDispatchRequest(
            defect_type="water_intrusion", min_severity="low"
        )
        result = await crud.CRUDOperations.dispatch_reshoot_tasks(test_session, req)

        assert result.tasks_created == 1
        assert result.tasks_skipped_invalid == 1

    @pytest.mark.asyncio
    async def test_api_dispatch_endpoint(
        self, client: AsyncClient, sample_review_needs_reshoot, sample_review_needs_reshoot_2
    ):
        response = await client.post(
            "/api/reshoot/dispatch",
            json={
                "min_severity": "low",
                "deadline_days": 3,
                "auto_assign_to": "drone_pilot_01",
            },
        )

        assert response.status_code == 201
        data = response.json()
        assert data["tasks_created"] == 2
        assert len(data["task_ids"]) == 2

    @pytest.mark.asyncio
    async def test_dispatch_with_turbine_filter(
        self, client: AsyncClient, sample_review_needs_reshoot, sample_turbine
    ):
        response = await client.post(
            "/api/reshoot/dispatch",
            json={
                "turbine_id": sample_turbine.id,
                "min_severity": "low",
            },
        )
        assert response.status_code == 201
        data = response.json()
        assert data["tasks_created"] == 1


class TestReshootStatusChanges:

    @pytest.mark.asyncio
    async def test_complete_reshoot_task(
        self, test_session: AsyncSession, sample_reshoot_task
    ):
        close_data = schemas.ReshootTaskClose(
            closed_by="pilot_01", closure_notes="复拍完成，缺陷确认存在"
        )
        closed = await crud.CRUDOperations.close_reshoot_task(
            test_session, sample_reshoot_task.id, close_data, completed=True
        )

        assert closed is not None
        assert closed.task_status == ReshootTaskStatus.COMPLETED
        assert closed.closed_by == "pilot_01"
        assert closed.closure_notes == "复拍完成，缺陷确认存在"
        assert closed.closed_at is not None

    @pytest.mark.asyncio
    async def test_cancel_reshoot_task(
        self, test_session: AsyncSession, sample_reshoot_task
    ):
        close_data = schemas.ReshootTaskClose(
            closed_by="manager", closure_notes="缺陷已修复，无需复拍"
        )
        closed = await crud.CRUDOperations.close_reshoot_task(
            test_session, sample_reshoot_task.id, close_data, completed=False
        )

        assert closed is not None
        assert closed.task_status == ReshootTaskStatus.CANCELLED
        assert closed.closed_by == "manager"

    @pytest.mark.asyncio
    async def test_cannot_close_already_closed_task(
        self, test_session: AsyncSession, sample_reshoot_task
    ):
        close_data = schemas.ReshootTaskClose(closed_by="pilot")
        await crud.CRUDOperations.close_reshoot_task(
            test_session, sample_reshoot_task.id, close_data, completed=True
        )

        with pytest.raises(Exception):
            close_data2 = schemas.ReshootTaskClose(closed_by="manager")
            await crud.CRUDOperations.close_reshoot_task(
                test_session, sample_reshoot_task.id, close_data2, completed=False
            )

    @pytest.mark.asyncio
    async def test_update_reshoot_task(
        self, test_session: AsyncSession, sample_reshoot_task
    ):
        update_data = schemas.ReshootTaskUpdate(
            assigned_to="new_pilot",
            priority=9,
            notes="优先处理",
        )
        updated = await crud.CRUDOperations.update_reshoot_task(
            test_session, sample_reshoot_task.id, update_data
        )

        assert updated is not None
        assert updated.assigned_to == "new_pilot"
        assert updated.priority == 9
        assert updated.notes == "优先处理"


class TestReviewStatusIntegration:

    @pytest.mark.asyncio
    async def test_create_review_with_needs_reshoot_creates_task(
        self, client: AsyncClient, sample_image, sample_detection
    ):
        response = await client.post(
            "/api/reviews",
            json={
                "image_id": sample_image.id,
                "detection_id": sample_detection.id,
                "defect_type": "debonding",
                "defect_status": "needs_reshoot",
                "reviewer_name": "test_reviewer",
                "reviewer_notes": "需要复拍",
                "bbox_x": 0.25,
                "bbox_y": 0.30,
                "bbox_width": 0.20,
                "bbox_height": 0.15,
                "thermal_anomaly_score": 7.2,
                "overrides_detection": True,
            },
        )
        assert response.status_code == 201
        review = response.json()

        task_response = await client.get(
            "/api/reshoot/tasks",
            params={"review_label_id": review["id"]},
        )
        assert task_response.status_code == 200
        task_data = task_response.json()
        assert task_data["total"] == 1
        assert task_data["items"][0]["review_label_id"] == review["id"]

    @pytest.mark.asyncio
    async def test_update_review_to_needs_reshoot_creates_task(
        self, client: AsyncClient, sample_review
    ):
        assert sample_review.defect_status != DefectStatus.NEEDS_RESHOOT

        response = await client.patch(
            f"/api/reviews/{sample_review.id}",
            json={
                "defect_status": "needs_reshoot",
                "reviewer_name": "test_reviewer",
                "reviewer_notes": "改为需复拍",
            },
        )
        assert response.status_code == 200

        task_response = await client.get("/api/reshoot/tasks")
        assert task_response.status_code == 200
        task_data = task_response.json()
        assert task_data["total"] == 1
        assert task_data["items"][0]["review_label_id"] == sample_review.id

    @pytest.mark.asyncio
    async def test_update_review_from_needs_reshoot_cancels_task(
        self, client: AsyncClient, sample_review_needs_reshoot, sample_reshoot_task
    ):
        assert sample_review_needs_reshoot.defect_status == DefectStatus.NEEDS_RESHOOT

        response = await client.patch(
            f"/api/reviews/{sample_review_needs_reshoot.id}",
            json={
                "defect_status": "confirmed_defect",
                "reviewer_name": "test_reviewer",
                "reviewer_notes": "已确认缺陷",
            },
        )
        assert response.status_code == 200

        task_response = await client.get(
            f"/api/reshoot/tasks/{sample_reshoot_task.id}"
        )
        assert task_response.status_code == 200
        task = task_response.json()
        assert task["task_status"] == "cancelled"

    @pytest.mark.asyncio
    async def test_mark_needs_reshoot_endpoint_creates_task(
        self, client: AsyncClient, sample_review
    ):
        response = await client.post(
            f"/api/reviews/{sample_review.id}/mark-needs-reshoot",
            params={"reviewer_name": "test_reviewer", "notes": "需复拍确认"},
        )
        assert response.status_code == 200

        task_response = await client.get("/api/reshoot/tasks")
        assert task_response.status_code == 200
        task_data = task_response.json()
        assert task_data["total"] == 1

    @pytest.mark.asyncio
    async def test_confirm_defect_endpoint_cancels_task(
        self, client: AsyncClient, sample_review_needs_reshoot, sample_reshoot_task
    ):
        response = await client.post(
            f"/api/reviews/{sample_review_needs_reshoot.id}/confirm-defect",
            params={"reviewer_name": "test_reviewer", "notes": "确认缺陷"},
        )
        assert response.status_code == 200

        task_response = await client.get(
            f"/api/reshoot/tasks/{sample_reshoot_task.id}"
        )
        assert task_response.status_code == 200
        task = task_response.json()
        assert task["task_status"] == "cancelled"

    @pytest.mark.asyncio
    async def test_batch_review_status_change_triggers_tasks(
        self, client: AsyncClient, sample_review, sample_review_needs_reshoot, sample_reshoot_task
    ):
        response = await client.post(
            "/api/reviews/batch-review",
            json=[
                {
                    "review_id": sample_review.id,
                    "defect_status": "needs_reshoot",
                    "reviewer_name": "batch_reviewer",
                    "reviewer_notes": "批量标记需复拍",
                },
                {
                    "review_id": sample_review_needs_reshoot.id,
                    "defect_status": "confirmed_defect",
                    "reviewer_name": "batch_reviewer",
                    "reviewer_notes": "批量确认缺陷",
                },
            ],
        )
        assert response.status_code == 200
        data = response.json()
        assert len(data["updated"]) == 2

        task_response = await client.get("/api/reshoot/tasks")
        task_data = task_response.json()
        assert task_data["total"] == 2

        cancelled_task = next(
            (t for t in task_data["items"] if t["task_status"] == "cancelled"), None
        )
        assert cancelled_task is not None

        new_open_task = next(
            (t for t in task_data["items"] if t["review_label_id"] == sample_review.id), None
        )
        assert new_open_task is not None
        assert new_open_task["task_status"] == "open"


class TestReshootAPI:

    @pytest.mark.asyncio
    async def test_list_reshoot_tasks_with_filters(
        self, client: AsyncClient, sample_reshoot_task
    ):
        response = await client.get(
            "/api/reshoot/tasks",
            params={
                "task_status": "open",
                "severity": "medium",
                "page": 1,
                "page_size": 10,
            },
        )
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 1
        assert data["items"][0]["id"] == sample_reshoot_task.id

    @pytest.mark.asyncio
    async def test_get_reshoot_task_detail(
        self, client: AsyncClient, sample_reshoot_task
    ):
        response = await client.get(f"/api/reshoot/tasks/{sample_reshoot_task.id}")
        assert response.status_code == 200
        data = response.json()
        assert data["id"] == sample_reshoot_task.id
        assert "thermal_position_hint" in data
        assert "suggested_camera_angle" in data
        assert "deadline" in data

    @pytest.mark.asyncio
    async def test_get_nonexistent_task_returns_404(
        self, client: AsyncClient
    ):
        response = await client.get("/api/reshoot/tasks/99999")
        assert response.status_code == 404

    @pytest.mark.asyncio
    async def test_complete_task_via_api(
        self, client: AsyncClient, sample_reshoot_task
    ):
        response = await client.post(
            f"/api/reshoot/tasks/{sample_reshoot_task.id}/complete",
            json={"closed_by": "pilot_01", "closure_notes": "复拍完成"},
        )
        assert response.status_code == 200
        data = response.json()
        assert data["task_status"] == "completed"

    @pytest.mark.asyncio
    async def test_cancel_task_via_api(
        self, client: AsyncClient, sample_reshoot_task
    ):
        response = await client.post(
            f"/api/reshoot/tasks/{sample_reshoot_task.id}/cancel",
            json={"closed_by": "manager", "closure_notes": "无需复拍"},
        )
        assert response.status_code == 200
        data = response.json()
        assert data["task_status"] == "cancelled"

    @pytest.mark.asyncio
    async def test_update_task_via_api(
        self, client: AsyncClient, sample_reshoot_task
    ):
        response = await client.patch(
            f"/api/reshoot/tasks/{sample_reshoot_task.id}",
            json={
                "assigned_to": "new_pilot",
                "priority": 10,
                "task_status": "in_progress",
            },
        )
        assert response.status_code == 200
        data = response.json()
        assert data["assigned_to"] == "new_pilot"
        assert data["priority"] == 10
        assert data["task_status"] == "in_progress"

    @pytest.mark.asyncio
    async def test_get_stats_summary(
        self, client: AsyncClient, sample_reshoot_task
    ):
        response = await client.get("/api/reshoot/stats/summary")
        assert response.status_code == 200
        data = response.json()
        assert "total" in data
        assert "open" in data
        assert "completed" in data
        assert "cancelled" in data
        assert "by_severity" in data
        assert data["total"] >= 1
        assert data["open"] >= 1

    @pytest.mark.asyncio
    async def test_overdue_filter(
        self, test_session: AsyncSession, client: AsyncClient, sample_review_needs_reshoot_2
    ):
        review_full = await crud.CRUDOperations.get_review_label_with_image(
            test_session, sample_review_needs_reshoot_2.id
        )
        task = await crud.CRUDOperations.create_reshoot_task(
            test_session, review_full, deadline_days=-1
        )

        response = await client.get(
            "/api/reshoot/tasks",
            params={"only_overdue": True},
        )
        assert response.status_code == 200
        data = response.json()
        assert data["total"] >= 1
        ids = [t["id"] for t in data["items"]]
        assert task.id in ids
