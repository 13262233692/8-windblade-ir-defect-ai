import pytest
from app.services.inference_model import (
    ResultParser,
    compute_rendered_geometry,
    rotate_normalized_point,
    unrotate_normalized_point,
    bbox_iou,
)


class TestCoordinateTransform:
    def test_compute_geometry_contain_landscape_in_square_container(self):
        geo = compute_rendered_geometry(
            natural_width=800, natural_height=400,
            container_width=100, container_height=100,
            object_fit="contain", rotation=0,
        )
        assert geo.dimensions_swapped is False
        assert abs(geo.rendered_width - 100) < 0.01
        assert abs(geo.rendered_height - 50) < 0.01
        assert abs(geo.offset_x - 0) < 0.01
        assert abs(geo.offset_y - 25) < 0.01

    def test_compute_geometry_contain_portrait_in_square_container(self):
        geo = compute_rendered_geometry(
            natural_width=400, natural_height=800,
            container_width=100, container_height=100,
            object_fit="contain", rotation=0,
        )
        assert abs(geo.rendered_width - 50) < 0.01
        assert abs(geo.rendered_height - 100) < 0.01
        assert abs(geo.offset_x - 25) < 0.01
        assert abs(geo.offset_y - 0) < 0.01

    def test_compute_geometry_cover_landscape_in_square(self):
        geo = compute_rendered_geometry(
            natural_width=800, natural_height=400,
            container_width=100, container_height=100,
            object_fit="cover", rotation=0,
        )
        assert abs(geo.rendered_width - 200) < 0.01
        assert abs(geo.rendered_height - 100) < 0.01
        assert abs(geo.offset_x - -50) < 0.01
        assert geo.offset_y >= 0

    def test_compute_geometry_rotation_90_swaps_dimensions(self):
        geo = compute_rendered_geometry(
            natural_width=800, natural_height=400,
            container_width=100, container_height=100,
            object_fit="contain", rotation=90,
        )
        assert geo.dimensions_swapped is True
        assert abs(geo.rendered_width - 50) < 0.01
        assert abs(geo.rendered_height - 100) < 0.01
        assert abs(geo.offset_x - 25) < 0.01

    def test_rotate_point_90(self):
        # Original (0, 0) - top-left -> after 90° clockwise should be at bottom-left of new coord
        x, y = rotate_normalized_point(0, 0, 90)
        assert abs(x - 1) < 0.001
        assert abs(y - 0) < 0.001

    def test_rotate_point_180(self):
        x, y = rotate_normalized_point(0.2, 0.3, 180)
        assert abs(x - 0.8) < 0.001
        assert abs(y - 0.7) < 0.001

    def test_unrotate_roundtrip(self):
        for rot in (0, 90, 180, 270):
            rx, ry = rotate_normalized_point(0.3, 0.7, rot)
            ux, uy = unrotate_normalized_point(rx, ry, rot)
            assert abs(ux - 0.3) < 0.001, f"roundtrip rot={rot}"
            assert abs(uy - 0.7) < 0.001, f"roundtrip rot={rot}"

    def test_rotate_bbox_center(self):
        # Center square bbox, no matter rotation, roughly same normalized area
        rotated = ResultParser.rotate_bbox(0.4, 0.4, 0.2, 0.2, 90)
        x, y, w, h = rotated
        assert 0 <= x <= 1 and 0 <= y <= 1
        assert abs(w - 0.2) < 0.02
        assert abs(h - 0.2) < 0.02

    def test_container_pixel_click_center_of_contain(self):
        # 800x400 in 100x100 contain => rendered (100,50), offset(0,25)
        # click at center should map to (0.5, 0.5)
        geo = compute_rendered_geometry(800, 400, 100, 100, "contain", 0)
        nx, ny = ResultParser.container_pixel_to_normalized(50, 50, geo, 0)
        assert abs(nx - 0.5) < 0.02
        assert abs(ny - 0.5) < 0.02

    def test_container_pixel_click_top_left_of_padding_area_clamps(self):
        # click at (0, 0) which is in the padding area (top black bar)
        geo = compute_rendered_geometry(800, 400, 100, 100, "contain", 0)
        nx, ny = ResultParser.container_pixel_to_normalized(0, 0, geo, 0)
        # X is fine (0→0.0), Y is in padding so should clamp to 0
        assert abs(nx - 0.0) < 0.01
        assert abs(ny - 0.0) < 0.01

    def test_normalized_to_pixel_roundtrip(self):
        geo = compute_rendered_geometry(1920, 1080, 1000, 800, "contain", 0)
        for nx_orig, ny_orig in [(0.0, 0.0), (0.5, 0.5), (1.0, 1.0), (0.3, 0.8)]:
            px, py = ResultParser.normalized_to_container_pixel(nx_orig, ny_orig, geo, 0)
            nx, ny = ResultParser.container_pixel_to_normalized(px, py, geo, 0)
            assert abs(nx - nx_orig) < 0.01, f"roundtrip x {nx_orig}"
            assert abs(ny - ny_orig) < 0.01, f"roundtrip y {ny_orig}"

    def test_bbox_iou_identical(self):
        bbox = (0.2, 0.2, 0.4, 0.4)
        assert abs(bbox_iou(bbox, bbox) - 1.0) < 0.001

    def test_bbox_iou_no_overlap(self):
        a = (0.0, 0.0, 0.4, 0.4)
        b = (0.5, 0.5, 0.4, 0.4)
        assert bbox_iou(a, b) == 0.0

    def test_bbox_iou_half_overlap(self):
        a = (0.0, 0.0, 0.4, 0.4)
        b = (0.2, 0.0, 0.4, 0.4)
        iou = bbox_iou(a, b)
        # overlap = 0.2*0.4=0.08, union=0.16+0.16-0.08=0.24, iou=0.333
        assert abs(iou - 0.3333) < 0.01

    def test_deduplicate_removes_high_overlap(self):
        boxes = [
            (0.1, 0.1, 0.2, 0.2),
            (0.11, 0.11, 0.2, 0.2),  # nearly identical → removed
            (0.7, 0.7, 0.2, 0.2),   # distinct → kept
        ]
        kept = ResultParser.deduplicate_bboxes(boxes, iou_threshold=0.7)
        assert kept == [0, 2]

    def test_clamp_normalized_preserves_valid_bbox(self):
        result = ResultParser.clamp_bbox(0.1, 0.2, 0.3, 0.4)
        assert result == (0.1, 0.2, 0.3, 0.4)

    def test_clamp_bbox_fixes_negative_and_out_of_bounds(self):
        x, y, w, h = ResultParser.clamp_bbox(-0.5, 0.8, 1.2, 0.4)
        assert x == 0.0
        assert y == 0.8
        # width clamped by 1 - x = 1 → but since 1.2 > 1, clamp to 1
        assert w == 1.0
        # y + h = 1.2 → clamp to 0.2 (to fit)
        assert h == 0.2

    def test_validate_bbox_min_size(self):
        ok, _ = ResultParser.validate_bbox(0.1, 0.1, 0.0001, 0.3)
        assert ok is False
        ok, _ = ResultParser.validate_bbox(0.1, 0.1, 0.01, 0.01)
        assert ok is True


@pytest.mark.asyncio
class TestCoordinateApiEndpoints:
    async def test_pixel_to_normalized_endpoint(self, client):
        response = await client.post(
            "/api/inference/pixel-to-normalized",
            json={
                "natural_width": 800,
                "natural_height": 400,
                "container_width": 100,
                "container_height": 100,
                "pixel_x": 50,
                "pixel_y": 50,
                "object_fit": "contain",
                "rotation": 0,
            },
        )
        assert response.status_code == 200
        data = response.json()
        assert abs(data["normalized"]["x"] - 0.5) < 0.05
        assert abs(data["normalized"]["y"] - 0.5) < 0.05
        assert data["geometry"]["dimensions_swapped"] is False

    async def test_normalized_to_pixel_endpoint(self, client):
        response = await client.post(
            "/api/inference/normalized-to-pixel",
            json={
                "natural_width": 800,
                "natural_height": 400,
                "container_width": 100,
                "container_height": 100,
                "normalized_x": 0.0,
                "normalized_y": 0.0,
                "object_fit": "contain",
                "rotation": 0,
            },
        )
        assert response.status_code == 200
        data = response.json()
        # top-left: (0,0) → offset_x=0, offset_y=25
        assert abs(data["pixel"]["x"] - 0) < 1
        assert abs(data["pixel"]["y"] - 25) < 1

    async def test_bbox_iou_endpoint(self, client):
        response = await client.post(
            "/api/inference/bbox-iou",
            json={
                "a_x": 0.0, "a_y": 0.0, "a_width": 0.4, "a_height": 0.4,
                "b_x": 0.0, "b_y": 0.0, "b_width": 0.4, "b_height": 0.4,
            },
        )
        assert response.status_code == 200
        assert response.json()["iou"] == 1.0

    async def test_validate_bbox_with_rotation(self, client):
        response = await client.post(
            "/api/inference/validate-bbox",
            params={
                "bbox_x": 0.1, "bbox_y": 0.2,
                "bbox_width": 0.3, "bbox_height": 0.4,
                "rotation": 90,
            },
        )
        assert response.status_code == 200
        data = response.json()
        assert "rotated_bbox" in data
        rotated = data["rotated_bbox"]
        assert 0 <= rotated["bbox_x"] <= 1
        assert 0 <= rotated["bbox_y"] <= 1
