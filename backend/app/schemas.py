from datetime import datetime
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field, field_validator, ConfigDict
from app.models import DefectType, DefectStatus, InferenceStatus


class BBoxMixin(BaseModel):
    model_config = ConfigDict(protected_namespaces=())
    
    bbox_x: float = Field(..., ge=0, le=1, description="Normalized bbox x [0,1]")
    bbox_y: float = Field(..., ge=0, le=1, description="Normalized bbox y [0,1]")
    bbox_width: float = Field(..., gt=0, le=1, description="Normalized width [0,1]")
    bbox_height: float = Field(..., gt=0, le=1, description="Normalized height [0,1]")
    
    @field_validator("bbox_x", "bbox_y")
    @classmethod
    def check_bbox_origin(cls, v):
        if v < 0 or v > 1:
            raise ValueError("BBox origin must be in [0, 1]")
        return v
    
    @field_validator("bbox_width", "bbox_height")
    @classmethod
    def check_bbox_size(cls, v):
        if v <= 0 or v > 1:
            raise ValueError("BBox size must be in (0, 1]")
        return v


class TurbineBase(BaseModel):
    turbine_code: str
    farm_name: str
    location: Optional[str] = None
    capacity_kw: Optional[float] = None


class TurbineCreate(TurbineBase):
    pass


class Turbine(TurbineBase):
    id: int
    created_at: datetime
    updated_at: datetime
    
    class Config:
        from_attributes = True


class BladeBase(BaseModel):
    turbine_id: int
    blade_number: str
    blade_serial: Optional[str] = None
    length_meters: Optional[float] = None
    manufacturer: Optional[str] = None


class BladeCreate(BladeBase):
    pass


class Blade(BladeBase):
    id: int
    created_at: datetime
    
    class Config:
        from_attributes = True


class InspectionBatchBase(BaseModel):
    batch_code: str
    turbine_id: int
    inspection_date: datetime
    inspector_name: Optional[str] = None
    weather_condition: Optional[str] = None
    notes: Optional[str] = None


class InspectionBatchCreate(InspectionBatchBase):
    pass


class InspectionBatchUpdate(BaseModel):
    inspector_name: Optional[str] = None
    weather_condition: Optional[str] = None
    notes: Optional[str] = None
    status: Optional[str] = None


class InspectionBatch(InspectionBatchBase):
    id: int
    total_images: int
    processed_images: int
    status: str
    created_at: datetime
    updated_at: datetime
    
    class Config:
        from_attributes = True


class InspectionBatchDetail(InspectionBatch):
    turbine: Turbine


class ImageAssetBase(BaseModel):
    batch_id: int
    blade_id: int
    original_filename: str
    surface_type: Optional[str] = None
    capture_angle: Optional[float] = None
    seq_number: Optional[int] = 0


class ImageAssetCreate(ImageAssetBase):
    file_hash: Optional[str] = None
    storage_path: str
    thumbnail_path: Optional[str] = None
    image_width: Optional[int] = None
    image_height: Optional[int] = None
    file_size: Optional[int] = None


class ImageAsset(BaseModel):
    id: int
    batch_id: int
    blade_id: int
    original_filename: str
    storage_path: str
    thumbnail_path: Optional[str] = None
    image_width: Optional[int] = None
    image_height: Optional[int] = None
    file_size: Optional[int] = None
    surface_type: Optional[str] = None
    capture_angle: Optional[float] = None
    seq_number: int
    inference_status: InferenceStatus
    inference_error: Optional[str] = None
    created_at: datetime
    
    class Config:
        from_attributes = True


class ImageAssetWithDetails(ImageAsset):
    blade: Blade
    detections: List["ModelDetection"] = []
    reviews: List["ReviewLabel"] = []


class ModelDetectionBase(BBoxMixin):
    image_id: int
    defect_type: DefectType
    confidence: float = Field(..., ge=0, le=1)
    thermal_anomaly_score: Optional[float] = Field(0.0, ge=0, le=10)
    max_temperature: Optional[float] = None
    min_temperature: Optional[float] = None
    avg_temperature: Optional[float] = None


class ModelDetectionCreate(ModelDetectionBase):
    model_version: Optional[str] = None
    inference_time_ms: Optional[float] = None
    raw_result: Optional[Dict[str, Any]] = None


class ModelDetection(ModelDetectionBase):
    id: int
    model_version: Optional[str] = None
    inference_time_ms: Optional[float] = None
    created_at: datetime
    review_label: Optional["ReviewLabel"] = None
    
    class Config:
        from_attributes = True


class ReviewLabelBase(BaseModel):
    image_id: int
    defect_type: DefectType
    defect_status: DefectStatus = DefectStatus.PENDING_REVIEW
    reviewer_notes: Optional[str] = None
    reviewer_name: Optional[str] = None


class ReviewLabelCreate(ReviewLabelBase):
    detection_id: Optional[int] = None
    bbox_x: Optional[float] = Field(None, ge=0, le=1)
    bbox_y: Optional[float] = Field(None, ge=0, le=1)
    bbox_width: Optional[float] = Field(None, gt=0, le=1)
    bbox_height: Optional[float] = Field(None, gt=0, le=1)
    thermal_anomaly_score: Optional[float] = Field(None, ge=0, le=10)
    is_manual_annotation: bool = False
    overrides_detection: bool = False
    
    @field_validator("bbox_x", "bbox_y", "bbox_width", "bbox_height")
    @classmethod
    def check_optional_bbox(cls, v, info):
        if v is not None:
            field_name = info.field_name
            if field_name in ("bbox_x", "bbox_y") and (v < 0 or v > 1):
                raise ValueError(f"{field_name} must be in [0, 1]")
            if field_name in ("bbox_width", "bbox_height") and (v <= 0 or v > 1):
                raise ValueError(f"{field_name} must be in (0, 1]")
        return v


class ReviewLabelUpdate(BaseModel):
    defect_status: Optional[DefectStatus] = None
    reviewer_notes: Optional[str] = None
    reviewer_name: Optional[str] = None
    defect_type: Optional[DefectType] = None
    bbox_x: Optional[float] = Field(None, ge=0, le=1)
    bbox_y: Optional[float] = Field(None, ge=0, le=1)
    bbox_width: Optional[float] = Field(None, gt=0, le=1)
    bbox_height: Optional[float] = Field(None, gt=0, le=1)
    thermal_anomaly_score: Optional[float] = Field(None, ge=0, le=10)
    overrides_detection: Optional[bool] = None


class ReviewLabel(ReviewLabelBase):
    id: int
    detection_id: Optional[int] = None
    bbox_x: Optional[float] = None
    bbox_y: Optional[float] = None
    bbox_width: Optional[float] = None
    bbox_height: Optional[float] = None
    thermal_anomaly_score: Optional[float] = None
    is_manual_annotation: bool
    overrides_detection: bool
    reviewed_at: datetime
    created_at: datetime
    
    class Config:
        from_attributes = True


class InferenceTaskRequest(BaseModel):
    image_ids: List[int]


class InferenceTaskResult(BaseModel):
    image_id: int
    status: str
    detections: List[ModelDetectionCreate] = []
    error_message: Optional[str] = None


class DefectQueryParams(BaseModel):
    turbine_code: Optional[str] = None
    blade_number: Optional[str] = None
    defect_type: Optional[DefectType] = None
    defect_status: Optional[DefectStatus] = None
    confidence_min: Optional[float] = Field(None, ge=0, le=1)
    confidence_max: Optional[float] = Field(None, ge=0, le=1)
    batch_id: Optional[int] = None
    page: int = Field(1, ge=1)
    page_size: int = Field(50, ge=1, le=200)


class BatchUploadResponse(BaseModel):
    batch: InspectionBatch
    uploaded_images: int
    duplicate_images: int
    queued_for_inference: int


class PaginatedResponse(BaseModel):
    total: int
    page: int
    page_size: int
    items: List[Any]


ImageAssetWithDetails.model_rebuild()
ModelDetection.model_rebuild()
