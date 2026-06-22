import random
import time
from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass
from app.config import get_settings
from app.models import DefectType

settings = get_settings()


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
        
        if force_failure or self._should_fail():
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
            parsed.append({
                "image_id": image_id,
                "defect_type": det["defect_type"],
                "confidence": det["confidence"],
                "bbox_x": bbox.get("x", 0),
                "bbox_y": bbox.get("y", 0),
                "bbox_width": bbox.get("width", 0),
                "bbox_height": bbox.get("height", 0),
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
        bbox_height: float
    ) -> Tuple[bool, Optional[str]]:
        if bbox_x < 0 or bbox_y < 0:
            return False, "BBox coordinates cannot be negative"
        if bbox_width <= 0 or bbox_height <= 0:
            return False, "BBox dimensions must be positive"
        if bbox_x + bbox_width > 1.001 or bbox_y + bbox_height > 1.001:
            return False, "BBox extends beyond image boundaries"
        if bbox_x > 1 or bbox_y > 1:
            return False, "BBox origin outside image"
        return True, None
    
    @staticmethod
    def clamp_bbox(
        bbox_x: float,
        bbox_y: float,
        bbox_width: float,
        bbox_height: float
    ) -> Tuple[float, float, float, float]:
        x = max(0.0, min(1.0, bbox_x))
        y = max(0.0, min(1.0, bbox_y))
        w = max(0.001, min(1.0 - x, bbox_width))
        h = max(0.001, min(1.0 - y, bbox_height))
        return (round(x, 4), round(y, 4), round(w, 4), round(h, 4))


model_simulator = IRDefectModelSimulator()
result_parser = ResultParser()
