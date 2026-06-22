from datetime import datetime
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field, field_validator, ConfigDict
from app.models import DefectType, DefectStatus, InferenceStatus


class BBoxMixin(BaseModel):
    model_config = ConfigDict(protected_namespaces=())
    
    bbox_x: float = Field(..., description="Normalized bbox x (auto-clamped to [0,1])")
    bbox_y: float = Field(..., description="Normalized bbox y (auto-clamped to [0,1])")
    bbox_width: float = Field(..., description="Normalized width (auto-clamped)")
    bbox_height: float = Field(..., description="Normalized height (auto-clamped)")
    
    @field_validator("bbox_width", "bbox_height")
    @classmethod
    def reject_zero_size(cls, v):
        if v is not None and v < -2:
            raise ValueError("Size out of range")
        if v is not None and v > 3:
            raise ValueError("Size out of range")
        return v
    
    @field_validator("bbox_x", "bbox_y")
    @classmethod
    def allow_range_for_clamp(cls, v):
        if v is not None and (v < -2 or v > 3):
            raise ValueError("Coordinate out of reasonable range")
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
    bbox_x: Optional[float] = None
    bbox_y: Optional[float] = None
    bbox_width: Optional[float] = None
    bbox_height: Optional[float] = None
    thermal_anomaly_score: Optional[float] = Field(None, ge=0, le=10)
    is_manual_annotation: bool = False
    overrides_detection: bool = False

    @field_validator("bbox_x", "bbox_y")
    @classmethod
    def allow_loose_bbox_origin(cls, v):
        if v is not None and (v < -2 or v > 3):
            raise ValueError("Coordinate out of reasonable range")
        return v

    @field_validator("bbox_width", "bbox_height")
    @classmethod
    def allow_loose_bbox_size(cls, v):
        if v is not None and (v < -2 or v > 3):
            raise ValueError("Size out of reasonable range")
        return v


class ReviewLabelUpdate(BaseModel):
    defect_status: Optional[DefectStatus] = None
    reviewer_notes: Optional[str] = None
    reviewer_name: Optional[str] = None
    defect_type: Optional[DefectType] = None
    bbox_x: Optional[float] = None
    bbox_y: Optional[float] = None
    bbox_width: Optional[float] = None
    bbox_height: Optional[float] = None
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


class PixelToNormalizedRequest(BaseModel):
    natural_width: int = Field(..., gt=0)
    natural_height: int = Field(..., gt=0)
    container_width: int = Field(..., gt=0)
    container_height: int = Field(..., gt=0)
    pixel_x: float
    pixel_y: float
    object_fit: str = "contain"
    rotation: int = 0


class NormalizedToPixelRequest(BaseModel):
    natural_width: int = Field(..., gt=0)
    natural_height: int = Field(..., gt=0)
    container_width: int = Field(..., gt=0)
    container_height: int = Field(..., gt=0)
    normalized_x: float = Field(..., ge=0, le=1)
    normalized_y: float = Field(..., ge=0, le=1)
    object_fit: str = "contain"
    rotation: int = 0


class BboxIouRequest(BaseModel):
    a_x: float = Field(..., ge=0, le=1)
    a_y: float = Field(..., ge=0, le=1)
    a_width: float = Field(..., gt=0, le=1)
    a_height: float = Field(..., gt=0, le=1)
    b_x: float = Field(..., ge=0, le=1)
    b_y: float = Field(..., ge=0, le=1)
    b_width: float = Field(..., gt=0, le=1)
    b_height: float = Field(..., gt=0, le=1)


class ReshootTaskBase(BaseModel):
    severity: Optional[str] = "medium"
    deadline: Optional[datetime] = None
    assigned_to: Optional[str] = None
    priority: Optional[int] = Field(5, ge=1, le=10)
    notes: Optional[str] = None
    suggested_camera_angle: Optional[float] = None
    suggested_focal_length: Optional[str] = None
    flight_altitude_meters: Optional[float] = None
    thermal_position_hint: Optional[str] = None


class ReshootTaskCreateFromReview(ReshootTaskBase):
    review_label_id: int = Field(..., gt=0)


class ReshootTaskDispatchRequest(BaseModel):
    turbine_id: Optional[int] = None
    blade_id: Optional[int] = None
    min_severity: Optional[str] = "medium"
    min_thermal_score: Optional[float] = None
    defect_type: Optional[str] = None
    auto_assign_to: Optional[str] = None
    deadline_days: Optional[int] = Field(7, ge=1, le=90)


class ReshootTaskUpdate(BaseModel):
    task_status: Optional[str] = None
    assigned_to: Optional[str] = None
    priority: Optional[int] = Field(None, ge=1, le=10)
    severity: Optional[str] = None
    deadline: Optional[datetime] = None
    notes: Optional[str] = None
    closure_notes: Optional[str] = None
    suggested_camera_angle: Optional[float] = None
    thermal_position_hint: Optional[str] = None


class ReshootTaskClose(BaseModel):
    closed_by: str
    closure_notes: Optional[str] = None


class ReshootTask(ReshootTaskBase):
    id: int
    task_code: str
    review_label_id: int
    image_asset_id: int
    blade_id: int
    turbine_id: int
    defect_type: str
    task_status: str
    bbox_x: Optional[float] = None
    bbox_y: Optional[float] = None
    bbox_width: Optional[float] = None
    bbox_height: Optional[float] = None
    thermal_anomaly_score: Optional[float] = None
    closed_at: Optional[datetime] = None
    closed_by: Optional[str] = None
    closure_notes: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    turbine: Optional[Turbine] = None
    blade: Optional[Blade] = None
    image_asset: Optional[ImageAsset] = None
    review_label: Optional[ReviewLabel] = None

    class Config:
        from_attributes = True


class ReshootTaskDispatchResult(BaseModel):
    tasks_created: int
    tasks_skipped_existing: int
    tasks_skipped_invalid: int
    task_ids: List[int]


ImageAssetWithDetails.model_rebuild()
ModelDetection.model_rebuild()
ReviewLabel.model_rebuild()
ReshootTask.model_rebuild()
