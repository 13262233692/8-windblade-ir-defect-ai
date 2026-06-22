import random
import time
import math
from typing import List, Dict, Any, Optional, Tuple, Literal
from dataclasses import dataclass
from app.config import get_settings
from app.models import DefectType

settings = get_settings()

RotationAngle = Literal[0, 90, 180, 270]
ObjectFitMode = Literal["contain", "cover", "fill", "none"]


@dataclass
class RenderedGeometry:
    rendered_width: float
    rendered_height: float
    offset_x: float
    offset_y: float
    dimensions_swapped: bool
    aspect_ratio: float


def compute_rendered_geometry(
    natural_width: int,
    natural_height: int,
    container_width: int,
    container_height: int,
    object_fit: ObjectFitMode = "contain",
    rotation: RotationAngle = 0,
) -> RenderedGeometry:
    dimensions_swapped = rotation in (90, 270)

    eff_natural_w = natural_height if dimensions_swapped else natural_width
    eff_natural_h = natural_width if dimensions_swapped else natural_height
    aspect_ratio = eff_natural_w / eff_natural_h

    if object_fit == "fill":
        rw, rh = float(container_width), float(container_height)
    elif object_fit == "cover":
        scale = max(container_width / eff_natural_w, container_height / eff_natural_h)
        rw, rh = eff_natural_w * scale, eff_natural_h * scale
    elif object_fit == "none":
        rw, rh = float(eff_natural_w), float(eff_natural_h)
    else:
        scale = min(container_width / eff_natural_w, container_height / eff_natural_h)
        rw, rh = eff_natural_w * scale, eff_natural_h * scale

    offsetX = (container_width - rw) / 2
    offsetY = (container_height - rh) / 2

    return RenderedGeometry(
        rendered_width=rw,
        rendered_height=rh,
        offset_x=float(offsetX),
        offset_y=float(offsetY),
        dimensions_swapped=dimensions_swapped,
        aspect_ratio=aspect_ratio,
    )


def rotate_normalized_point(
    nx: float, ny: float, rotation: RotationAngle
) -> Tuple[float, float]:
    if rotation == 90:
        return 1.0 - ny, nx
    if rotation == 180:
        return 1.0 - nx, 1.0 - ny
    if rotation == 270:
        return ny, 1.0 - nx
    return nx, ny


def unrotate_normalized_point(
    nx: float, ny: float, rotation: RotationAngle
) -> Tuple[float, float]:
    if rotation == 90:
        return ny, 1.0 - nx
    if rotation == 180:
        return 1.0 - nx, 1.0 - ny
    if rotation == 270:
        return 1.0 - ny, nx
    return nx, ny


def bbox_iou(
    a: Tuple[float, float, float, float],
    b: Tuple[float, float, float, float],
) -> float:
    ax1, ay1, aw, ah = a
    bx1, by1, bw, bh = b
    ax2, ay2 = ax1 + aw, ay1 + ah
    bx2, by2 = bx1 + bw, by1 + bh
    inter_x1 = max(ax1, bx1)
    inter_y1 = max(ay1, by1)
    inter_x2 = min(ax2, bx2)
    inter_y2 = min(ay2, by2)
    inter_w = max(0.0, inter_x2 - inter_x1)
    inter_h = max(0.0, inter_y2 - inter_y1)
    inter = inter_w * inter_h
    union = aw * ah + bw * bh - inter
    return 0.0 if union <= 0 else inter / union


@dataclass
class SimulatedDetection:
    defect_type: DefectType
    confidence: float
    bbox: Tuple[float, float, float, float]
    thermal_anomaly_score: float
    temperature_stats: Dict[str, float]


class IRDefectModelSimulator:
    MODEL_VERSION = "ir-defect-v2.1.0-sim"
    
    DEFECT_PROFILES = {
        DefectType.DEBONDING: {
            "name": "叶片脱粘",
            "avg_size": (0.15, 0.12),
            "confidence_range": (0.72, 0.98),
            "thermal_range": (3.5, 8.5),
            "temp_delta": (5, 15),
        },
        DefectType.WATER_INTRUSION: {
            "name": "叶片进水",
            "avg_size": (0.10, 0.20),
            "confidence_range": (0.65, 0.94),
            "thermal_range": (2.0, 5.5),
            "temp_delta": (3, 10),
        },
        DefectType.LIGHTNING_HOTSPOT: {
            "name": "雷击热斑",
            "avg_size": (0.05, 0.05),
            "confidence_range": (0.85, 0.99),
            "thermal_range": (6.0, 10.0),
            "temp_delta": (15, 35),
        },
        DefectType.EDGE_CRACK: {
            "name": "边缘裂纹",
            "avg_size": (0.30, 0.04),
            "confidence_range": (0.60, 0.88),
            "thermal_range": (1.5, 4.0),
            "temp_delta": (2, 8),
        },
    }
    
    def __init__(self, simulate_failure: bool = True):
        self.simulate_failure = simulate_failure
        self._failure_rate = settings.INFERENCE_SIMULATE_FAILURE_RATE
    
    def _generate_bbox(self, avg_w: float, avg_h: float) -> Tuple[float, float, float, float]:
        w = max(0.02, min(0.95, random.gauss(avg_w, avg_w * 0.3)))
        h = max(0.02, min(0.95, random.gauss(avg_h, avg_h * 0.3)))
        x = random.uniform(0, max(0, 1.0 - w))
        y = random.uniform(0, max(0, 1.0 - h))
        return (round(x, 4), round(y, 4), round(w, 4), round(h, 4))
    
    def _should_fail(self) -> bool:
        return self.simulate_failure and random.random() < self._failure_rate
    
    async def detect(
        self,
        image_path: str,
        image_width: Optional[int] = None,
        image_height: Optional[int] = None,
        force_failure: bool = False,
        seed: Optional[int] = None,
    ) -> Dict[str, Any]:
        if seed is not None:
            random.seed(seed)
        
        delay = random.uniform(settings.INFERENCE_MIN_DELAY, settings.INFERENCE_MAX_DELAY)
        time.sleep(delay * 0.1)
        
        should_random_fail = self._should_fail() if seed is None else False
        if force_failure or should_random_fail:
            raise RuntimeError(
                f"Model inference failed: GPU memory overflow during convolution layer 7 "
                f"(image_path={image_path})"
            )
        
        num_defects = random.choices(
            [0, 1, 2, 3, 4],
            weights=[0.30, 0.35, 0.20, 0.10, 0.05],
            k=1
        )[0]
        
        detections: List[SimulatedDetection] = []
        
        for _ in range(num_defects):
            defect_type = random.choice(list(DefectType))
            profile = self.DEFECT_PROFILES[defect_type]
            
            confidence = random.uniform(*profile["confidence_range"])
            bbox = self._generate_bbox(*profile["avg_size"])
            thermal_score = random.uniform(*profile["thermal_range"])
            
            base_temp = random.uniform(20, 30)
            delta = random.uniform(*profile["temp_delta"])
            temp_stats = {
                "min": round(base_temp, 1),
                "max": round(base_temp + delta, 1),
                "avg": round(base_temp + delta * 0.6, 1),
            }
            
            detections.append(SimulatedDetection(
                defect_type=defect_type,
                confidence=round(confidence, 4),
                bbox=bbox,
                thermal_anomaly_score=round(thermal_score, 2),
                temperature_stats=temp_stats,
            ))
        
        result = {
            "model_version": self.MODEL_VERSION,
            "inference_time_ms": round(delay * 1000, 2),
            "num_detections": len(detections),
            "image_path": image_path,
            "image_dimensions": {"width": image_width, "height": image_height},
            "detections": [
                {
                    "defect_type": d.defect_type.value,
                    "confidence": d.confidence,
                    "bbox": {
                        "x": d.bbox[0],
                        "y": d.bbox[1],
                        "width": d.bbox[2],
                        "height": d.bbox[3],
                    },
                    "thermal_anomaly_score": d.thermal_anomaly_score,
                    "temperature_stats": d.temperature_stats,
                }
                for d in detections
            ],
            "metadata": {
                "thermal_resolution": "320x240",
                "spectral_range": "8-14μm",
                "emissivity": 0.95,
            }
        }
        
        return result


class ResultParser:
    MIN_BBOX_SIZE = 0.005

    @staticmethod
    def parse_detections(
        image_id: int,
        raw_result: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        parsed = []
        detections = raw_result.get("detections", [])
        model_version = raw_result.get("model_version")
        inference_time = raw_result.get("inference_time_ms")

        for det in detections:
            bbox = det.get("bbox", {})
            temp_stats = det.get("temperature_stats", {})
            clamped = ResultParser.clamp_bbox(
                bbox.get("x", 0),
                bbox.get("y", 0),
                bbox.get("width", 0),
                bbox.get("height", 0),
            )
            parsed.append({
                "image_id": image_id,
                "defect_type": det["defect_type"],
                "confidence": det["confidence"],
                "bbox_x": clamped[0],
                "bbox_y": clamped[1],
                "bbox_width": clamped[2],
                "bbox_height": clamped[3],
                "thermal_anomaly_score": det.get("thermal_anomaly_score", 0),
                "max_temperature": temp_stats.get("max"),
                "min_temperature": temp_stats.get("min"),
                "avg_temperature": temp_stats.get("avg"),
                "model_version": model_version,
                "inference_time_ms": inference_time,
                "raw_result": det,
            })
        return parsed

    @staticmethod
    def validate_bbox(
        bbox_x: float,
        bbox_y: float,
        bbox_width: float,
        bbox_height: float,
        min_size: Optional[float] = None,
    ) -> Tuple[bool, Optional[str]]:
        min_size = min_size or ResultParser.MIN_BBOX_SIZE
        if bbox_x < 0 or bbox_y < 0:
            return False, "BBox coordinates cannot be negative"
        if bbox_width <= 0 or bbox_height <= 0:
            return False, "BBox dimensions must be positive"
        if bbox_width < min_size or bbox_height < min_size:
            return False, f"BBox too small (minimum {min_size})"
        if bbox_x > 1 or bbox_y > 1:
            return False, "BBox origin outside image"
        if bbox_x + bbox_width > 1.001 or bbox_y + bbox_height > 1.001:
            return False, "BBox extends beyond image boundaries"
        return True, None

    @staticmethod
    def clamp_bbox(
        bbox_x: float,
        bbox_y: float,
        bbox_width: float,
        bbox_height: float,
        min_size: Optional[float] = None,
    ) -> Tuple[float, float, float, float]:
        min_size = min_size or ResultParser.MIN_BBOX_SIZE
        x = max(0.0, min(1.0, bbox_x))
        y = max(0.0, min(1.0, bbox_y))
        w = max(min_size, min(1.0 - x, bbox_width))
        h = max(min_size, min(1.0 - y, bbox_height))
        return (round(x, 4), round(y, 4), round(w, 4), round(h, 4))

    @staticmethod
    def rotate_bbox(
        bbox_x: float,
        bbox_y: float,
        bbox_width: float,
        bbox_height: float,
        rotation: RotationAngle,
        invert: bool = False,
    ) -> Tuple[float, float, float, float]:
        corners = [
            (bbox_x, bbox_y),
            (bbox_x + bbox_width, bbox_y),
            (bbox_x, bbox_y + bbox_height),
            (bbox_x + bbox_width, bbox_y + bbox_height),
        ]
        fn = unrotate_normalized_point if invert else rotate_normalized_point
        rotated = [fn(cx, cy, rotation) for cx, cy in corners]
        xs = [p[0] for p in rotated]
        ys = [p[1] for p in rotated]
        nx, ny = min(xs), min(ys)
        nw, nh = max(xs) - nx, max(ys) - ny
        return ResultParser.clamp_bbox(nx, ny, nw, nh)

    @staticmethod
    def container_pixel_to_normalized(
        container_x: float,
        container_y: float,
        geo: RenderedGeometry,
        rotation: RotationAngle = 0,
    ) -> Tuple[float, float]:
        x_in_image = (container_x - geo.offset_x) / geo.rendered_width
        y_in_image = (container_y - geo.offset_y) / geo.rendered_height
        nx = max(0.0, min(1.0, x_in_image))
        ny = max(0.0, min(1.0, y_in_image))
        return unrotate_normalized_point(nx, ny, rotation)

    @staticmethod
    def normalized_to_container_pixel(
        nx: float,
        ny: float,
        geo: RenderedGeometry,
        rotation: RotationAngle = 0,
    ) -> Tuple[float, float]:
        rx, ry = rotate_normalized_point(nx, ny, rotation)
        return (
            geo.offset_x + rx * geo.rendered_width,
            geo.offset_y + ry * geo.rendered_height,
        )

    @staticmethod
    def deduplicate_bboxes(
        bboxes: List[Tuple[float, float, float, float]],
        iou_threshold: float = 0.7,
    ) -> List[int]:
        keep = [True] * len(bboxes)
        for i in range(len(bboxes)):
            if not keep[i]:
                continue
            for j in range(i + 1, len(bboxes)):
                if keep[j] and bbox_iou(bboxes[i], bboxes[j]) >= iou_threshold:
                    keep[j] = False
        return [idx for idx, k in enumerate(keep) if k]


model_simulator = IRDefectModelSimulator()
result_parser = ResultParser()
