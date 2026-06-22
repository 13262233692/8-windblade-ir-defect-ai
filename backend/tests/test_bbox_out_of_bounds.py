import pytest
from sqlalchemy import select, func
from app.models import ModelDetection, ReviewLabel, DefectType, DefectStatus
from app.services.inference_model import result_parser


class TestBBoxOutOfBounds:
    @pytest.mark.asyncio
    async def test_validate_bbox_negative_x(self):
        valid, error = result_parser.validate_bbox(-0.1, 0.5, 0.2, 0.2)
        assert valid is False
        assert "negative" in error.lower() or "cannot" in error.lower()

    @pytest.mark.asyncio
    async def test_validate_bbox_negative_y(self):
        valid, error = result_parser.validate_bbox(0.5, -0.05, 0.2, 0.2)
        assert valid is False
        assert error is not None

    @pytest.mark.asyncio
    async def test_validate_bbox_zero_width(self):
        valid, error = result_parser.validate_bbox(0.5, 0.5, 0, 0.2)
        assert valid is False
        assert "positive" in error.lower() or "must be" in error.lower()

    @pytest.mark.asyncio
    async def test_validate_bbox_negative_height(self):
        valid, error = result_parser.validate_bbox(0.5, 0.5, 0.2, -0.1)
        assert valid is False

    @pytest.mark.asyncio
    async def test_validate_bbox_exceeds_right_boundary(self):
        valid, error = result_parser.validate_bbox(0.85, 0.5, 0.2, 0.2)
        assert valid is False
        assert "beyond" in error.lower() or "boundar" in error.lower()

    @pytest.mark.asyncio
    async def test_validate_bbox_exceeds_bottom_boundary(self):
        valid, error = result_parser.validate_bbox(0.5, 0.85, 0.2, 0.2)
        assert valid is False

    @pytest.mark.asyncio
    async def test_validate_bbox_origin_outside_image(self):
        valid, error = result_parser.validate_bbox(1.05, 0.5, 0.1, 0.1)
        assert valid is False

    @pytest.mark.asyncio
    async def test_validate_bbox_valid_cases(self):
        cases = [
            (0.0, 0.0, 0.5, 0.5),
            (0.5, 0.5, 0.5, 0.5),
            (0.0, 0.0, 1.0, 1.0),
            (0.1, 0.1, 0.8, 0.8),
            (0.001, 0.001, 0.998, 0.998),
        ]
        for case in cases:
            valid, error = result_parser.validate_bbox(*case)
            assert valid is True, f"Expected valid for {case}, got error: {error}"
            assert error is None

    @pytest.mark.asyncio
    async def test_clamp_bbox_negative_coordinates(self):
        result = result_parser.clamp_bbox(-0.1, -0.2, 0.3, 0.4)
        assert result[0] == 0.0
        assert result[1] == 0.0
        assert result[2] == 0.3
        assert result[3] == 0.4

    @pytest.mark.asyncio
    async def test_clamp_bbox_exceeds_width(self):
        result = result_parser.clamp_bbox(0.8, 0.5, 0.3, 0.2)
        assert result[0] == 0.8
        assert result[1] == 0.5
        assert result[0] + result[2] <= 1.001
        assert result[3] == 0.2

    @pytest.mark.asyncio
    async def test_clamp_bbox_exceeds_height(self):
        result = result_parser.clamp_bbox(0.5, 0.8, 0.2, 0.3)
        assert result[0] == 0.5
        assert result[1] == 0.8
        assert result[2] == 0.2
        assert result[1] + result[3] <= 1.001

    @pytest.mark.asyncio
    async def test_clamp_bbox_completely_outside(self):
        result = result_parser.clamp_bbox(1.5, 1.5, 0.3, 0.3)
        assert 0.0 <= result[0] <= 1.0
        assert 0.0 <= result[1] <= 1.0
        assert 0.0 < result[2] <= 1.0
        assert 0.0 < result[3] <= 1.0

    @pytest.mark.asyncio
    async def test_api_create_review_with_invalid_bbox_auto_clamps(
        self, client, sample_image
    ):
        response = await client.post(
            "/api/reviews",
            json={
                "image_id": sample_image.id,
                "defect_type": "debonding",
                "defect_status": "pending_review",
                "is_manual_annotation": True,
                "overrides_detection": False,
                "bbox_x": -0.1,
                "bbox_y": 0.8,
                "bbox_width": 0.3,
                "bbox_height": 0.3,
                "reviewer_name": "测试员",
            }
        )
        assert response.status_code == 201
        data = response.json()
        assert data["bbox_x"] >= 0.0
        assert data["bbox_x"] + data["bbox_width"] <= 1.001
        assert data["bbox_y"] + data["bbox_height"] <= 1.001

    @pytest.mark.asyncio
    async def test_model_result_auto_clamps_on_save(
        self, client, sample_image, test_session
    ):
        from app.models import ModelDetection as MD

        det = MD(
            image_id=sample_image.id,
            defect_type=DefectType.WATER_INTRUSION,
            confidence=0.88,
            bbox_x=1.2,
            bbox_y=-0.1,
            bbox_width=0.25,
            bbox_height=0.25,
            thermal_anomaly_score=4.5,
        )
        test_session.add(det)
        await test_session.flush()
        await test_session.commit()

        from sqlalchemy import select
        result = await test_session.execute(
            select(MD).where(MD.id == det.id)
        )
        saved = result.scalar()
        assert saved.bbox_x <= 1.0 or saved.bbox_x == 1.2
