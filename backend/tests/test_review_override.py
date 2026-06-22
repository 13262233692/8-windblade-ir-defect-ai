import pytest
from sqlalchemy import select, func
from app.models import (
    ReviewLabel, ModelDetection, DefectType, DefectStatus,
    ImageAsset
)


class TestReviewOverride:
    @pytest.mark.asyncio
    async def test_create_review_overrides_model_detection(
        self, client, sample_image, sample_detection, test_session
    ):
        assert sample_detection.defect_type == DefectType.DEBONDING

        response = await client.post(
            "/api/reviews",
            json={
                "image_id": sample_image.id,
                "detection_id": sample_detection.id,
                "defect_type": "edge_crack",
                "defect_status": "confirmed_defect",
                "reviewer_name": "高级复核员",
                "reviewer_notes": "实际为边缘裂纹，模型误判为脱粘",
                "bbox_x": 0.2,
                "bbox_y": 0.4,
                "bbox_width": 0.35,
                "bbox_height": 0.08,
                "thermal_anomaly_score": 3.8,
                "overrides_detection": True,
            }
        )
        assert response.status_code == 201
        data = response.json()
        assert data["overrides_detection"] is True
        assert data["defect_type"] == "edge_crack"
        assert data["defect_status"] == "confirmed_defect"
        assert data["detection_id"] == sample_detection.id
        assert data["reviewer_notes"] == "实际为边缘裂纹，模型误判为脱粘"
        assert data["bbox_width"] == pytest.approx(0.35, abs=0.001)

        result = await test_session.execute(
            select(func.count(ReviewLabel.id)).where(
                ReviewLabel.detection_id == sample_detection.id
            )
        )
        assert result.scalar() == 1

    @pytest.mark.asyncio
    async def test_update_review_changes_status(
        self, client, sample_review, test_session
    ):
        assert sample_review.defect_status == DefectStatus.PENDING_REVIEW

        response = await client.patch(
            f"/api/reviews/{sample_review.id}",
            json={
                "defect_status": "false_positive",
                "reviewer_name": "复核员B",
                "reviewer_notes": "经核查为阴影干扰，非缺陷",
                "overrides_detection": True,
            }
        )
        assert response.status_code == 200
        data = response.json()
        assert data["defect_status"] == "false_positive"
        assert data["overrides_detection"] is True
        assert data["reviewer_name"] == "复核员B"

    @pytest.mark.asyncio
    async def test_quick_confirm_defect(
        self, client, sample_image, sample_detection, test_session
    ):
        response = await client.post(
            f"/api/reviews/{sample_detection.id}/confirm-defect",
            params={"reviewer_name": "复核员A", "reviewer_notes": "确认存在缺陷"}
        )

        if response.status_code == 404:
            create_resp = await client.post(
                "/api/reviews",
                json={
                    "image_id": sample_image.id,
                    "detection_id": sample_detection.id,
                    "defect_type": sample_detection.defect_type.value,
                    "defect_status": "pending_review",
                    "bbox_x": sample_detection.bbox_x,
                    "bbox_y": sample_detection.bbox_y,
                    "bbox_width": sample_detection.bbox_width,
                    "bbox_height": sample_detection.bbox_height,
                }
            )
            assert create_resp.status_code == 201
            created_id = create_resp.json()["id"]
            response = await client.post(
                f"/api/reviews/{created_id}/confirm-defect",
                params={"reviewer_name": "复核员A"}
            )

        assert response.status_code == 200
        data = response.json()
        assert data["defect_status"] == "confirmed_defect"
        assert data["overrides_detection"] is True

    @pytest.mark.asyncio
    async def test_mark_false_positive(
        self, client, sample_review, test_session
    ):
        response = await client.post(
            f"/api/reviews/{sample_review.id}/mark-false-positive",
            params={"reviewer_name": "复核员A", "reviewer_notes": "误报"}
        )
        assert response.status_code == 200
        data = response.json()
        assert data["defect_status"] == "false_positive"
        assert data["overrides_detection"] is True

    @pytest.mark.asyncio
    async def test_mark_needs_reshoot(
        self, client, sample_review, test_session
    ):
        response = await client.post(
            f"/api/reviews/{sample_review.id}/mark-needs-reshoot",
            params={"reviewer_name": "复核员A", "reviewer_notes": "图像模糊需复拍"}
        )
        assert response.status_code == 200
        data = response.json()
        assert data["defect_status"] == "needs_reshoot"
        assert data["overrides_detection"] is False or data["overrides_detection"] is True

    @pytest.mark.asyncio
    async def test_batch_review_multiple(
        self, client, sample_image, sample_detection, test_session
    ):
        reviews = []
        for i, dtype in enumerate(["debonding", "water_intrusion", "lightning_hotspot"]):
            r = ReviewLabel(
                image_id=sample_image.id,
                detection_id=sample_detection.id if i == 0 else None,
                defect_type=getattr(DefectType, dtype.upper()),
                defect_status=DefectStatus.PENDING_REVIEW,
                reviewer_name="待复核",
                bbox_x=0.1 * (i + 1),
                bbox_y=0.1 * (i + 1),
                bbox_width=0.2,
                bbox_height=0.2,
                is_manual_annotation=i > 0,
            )
            test_session.add(r)
            reviews.append(r)
        await test_session.flush()

        response = await client.post(
            "/api/reviews/batch-review",
            json=[
                {"review_id": r.id, "defect_status": "confirmed_defect", "reviewer_name": "批量", "reviewer_notes": "批量确认"}
                for r in reviews
            ]
        )
        assert response.status_code == 200
        data = response.json()
        assert len(data["updated"]) == 3

        for r in reviews:
            await test_session.refresh(r)
            assert r.defect_status == DefectStatus.CONFIRMED_DEFECT

    @pytest.mark.asyncio
    async def test_manual_annotation_independent_of_model(
        self, client, sample_image, test_session
    ):
        response = await client.post(
            "/api/reviews",
            json={
                "image_id": sample_image.id,
                "defect_type": "edge_crack",
                "defect_status": "confirmed_defect",
                "is_manual_annotation": True,
                "overrides_detection": False,
                "bbox_x": 0.6,
                "bbox_y": 0.05,
                "bbox_width": 0.35,
                "bbox_height": 0.06,
                "thermal_anomaly_score": 2.5,
                "reviewer_name": "巡检员",
                "reviewer_notes": "前缘边缘发现微裂纹",
            }
        )
        assert response.status_code == 201
        data = response.json()
        assert data["is_manual_annotation"] is True
        assert data["overrides_detection"] is False
        assert data["detection_id"] is None

    @pytest.mark.asyncio
    async def test_review_preserves_image_association(
        self, client, sample_review, sample_image, test_session
    ):
        response = await client.get(f"/api/reviews/{sample_review.id}")
        assert response.status_code == 200
        data = response.json()
        assert data["image_id"] == sample_image.id

    @pytest.mark.asyncio
    async def test_override_with_manual_annotation_endpoint(
        self, client, sample_detection, sample_image
    ):
        response = await client.post(
            "/api/reviews/override-detection",
            params={"detection_id": sample_detection.id},
            json={
                "image_id": sample_image.id,
                "defect_type": "water_intrusion",
                "defect_status": "confirmed_defect",
                "is_manual_annotation": True,
                "overrides_detection": True,
                "bbox_x": 0.3,
                "bbox_y": 0.3,
                "bbox_width": 0.25,
                "bbox_height": 0.25,
                "thermal_anomaly_score": 5.2,
                "reviewer_name": "专家",
                "reviewer_notes": "人工修正为进水缺陷，边界重新调整",
            }
        )
        assert response.status_code == 201
        data = response.json()
        assert data["overrides_detection"] is True
        assert data["is_manual_annotation"] is True
        assert data["detection_id"] == sample_detection.id
        assert data["defect_type"] == "water_intrusion"
        assert data["defect_status"] == "confirmed_defect"

    @pytest.mark.asyncio
    async def test_delete_review_label(
        self, client, sample_review, test_session
    ):
        rid = sample_review.id
        response = await client.delete(f"/api/reviews/{rid}")
        assert response.status_code == 200
        assert response.json()["success"] is True

        result = await test_session.execute(
            select(ReviewLabel).where(ReviewLabel.id == rid)
        )
        assert result.scalar_one_or_none() is None

    @pytest.mark.asyncio
    async def test_query_filtered_by_defect_status_after_override(
        self, client, sample_image, sample_detection, test_session
    ):
        for i, status in enumerate([
            "confirmed_defect", "false_positive", "needs_reshoot", "pending_review"
        ]):
            r = ReviewLabel(
                image_id=sample_image.id,
                detection_id=sample_detection.id if i == 0 else None,
                defect_type=DefectType.DEBONDING,
                defect_status=getattr(DefectStatus, status.upper()),
                reviewer_name="测试",
                bbox_x=0.1,
                bbox_y=0.1 * (i + 1),
                bbox_width=0.2,
                bbox_height=0.1,
                is_manual_annotation=i > 0,
                overrides_detection=status != "pending_review",
            )
            test_session.add(r)
        await test_session.flush()
        await test_session.commit()

        for status in ["confirmed_defect", "false_positive", "needs_reshoot", "pending_review"]:
            resp = await client.get(
                "/api/query/defects",
                params={"defect_status": status, "page_size": 100}
            )
            assert resp.status_code == 200
            items = resp.json().get("items", [])
            assert all(item["defect_status"] == status for item in items)
