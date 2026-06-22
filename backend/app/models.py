import enum
import json
from datetime import datetime
from sqlalchemy import (
    Column, Integer, String, Float, DateTime, ForeignKey, Text,
    Boolean, Enum, UniqueConstraint, Index, TypeDecorator, JSON as SAJSON
)
from sqlalchemy.orm import relationship
from app.database import Base


class JSON(TypeDecorator):
    impl = SAJSON
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if dialect.name == "sqlite":
            return json.dumps(value)
        return value

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        if dialect.name == "sqlite" and isinstance(value, str):
            try:
                return json.loads(value)
            except (json.JSONDecodeError, TypeError):
                return value
        return value


class DefectType(str, enum.Enum):
    DEBONDING = "debonding"
    WATER_INTRUSION = "water_intrusion"
    LIGHTNING_HOTSPOT = "lightning_hotspot"
    EDGE_CRACK = "edge_crack"


class DefectStatus(str, enum.Enum):
    PENDING_REVIEW = "pending_review"
    CONFIRMED_DEFECT = "confirmed_defect"
    FALSE_POSITIVE = "false_positive"
    NEEDS_RESHOOT = "needs_reshoot"


class InferenceStatus(str, enum.Enum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


class Turbine(Base):
    __tablename__ = "turbines"
    
    id = Column(Integer, primary_key=True, index=True)
    turbine_code = Column(String(50), unique=True, nullable=False, index=True)
    farm_name = Column(String(100), nullable=False)
    location = Column(String(200))
    capacity_kw = Column(Float)
    installation_date = Column(DateTime)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    blades = relationship("Blade", back_populates="turbine", cascade="all, delete-orphan")
    inspection_batches = relationship("InspectionBatch", back_populates="turbine")


class Blade(Base):
    __tablename__ = "blades"
    
    id = Column(Integer, primary_key=True, index=True)
    turbine_id = Column(Integer, ForeignKey("turbines.id", ondelete="CASCADE"), nullable=False)
    blade_number = Column(String(10), nullable=False)
    blade_serial = Column(String(100))
    length_meters = Column(Float)
    manufacturer = Column(String(100))
    created_at = Column(DateTime, default=datetime.utcnow)
    
    turbine = relationship("Turbine", back_populates="blades")
    image_assets = relationship("ImageAsset", back_populates="blade")
    
    __table_args__ = (
        UniqueConstraint("turbine_id", "blade_number", name="uq_turbine_blade"),
    )


class InspectionBatch(Base):
    __tablename__ = "inspection_batches"
    
    id = Column(Integer, primary_key=True, index=True)
    batch_code = Column(String(100), unique=True, nullable=False, index=True)
    turbine_id = Column(Integer, ForeignKey("turbines.id"), nullable=False)
    inspection_date = Column(DateTime, nullable=False)
    inspector_name = Column(String(100))
    weather_condition = Column(String(100))
    notes = Column(Text)
    total_images = Column(Integer, default=0)
    processed_images = Column(Integer, default=0)
    status = Column(String(50), default="uploading")
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    turbine = relationship("Turbine", back_populates="inspection_batches")
    image_assets = relationship("ImageAsset", back_populates="batch", cascade="all, delete-orphan")


class ImageAsset(Base):
    __tablename__ = "image_assets"
    
    id = Column(Integer, primary_key=True, index=True)
    batch_id = Column(Integer, ForeignKey("inspection_batches.id", ondelete="CASCADE"), nullable=False)
    blade_id = Column(Integer, ForeignKey("blades.id"), nullable=False)
    original_filename = Column(String(255), nullable=False)
    file_hash = Column(String(64), index=True)
    storage_path = Column(String(500), nullable=False)
    thumbnail_path = Column(String(500))
    image_width = Column(Integer)
    image_height = Column(Integer)
    file_size = Column(Integer)
    surface_type = Column(String(50))
    capture_angle = Column(Float)
    seq_number = Column(Integer, default=0)
    inference_status = Column(Enum(InferenceStatus), default=InferenceStatus.PENDING, index=True)
    inference_error = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    batch = relationship("InspectionBatch", back_populates="image_assets")
    blade = relationship("Blade", back_populates="image_assets")
    model_detections = relationship("ModelDetection", back_populates="image", cascade="all, delete-orphan")
    review_labels = relationship("ReviewLabel", back_populates="image", cascade="all, delete-orphan")
    
    __table_args__ = (
        UniqueConstraint("batch_id", "file_hash", name="uq_batch_file_hash"),
        Index("ix_image_blade_batch", "blade_id", "batch_id"),
    )


class ModelDetection(Base):
    __tablename__ = "model_detections"
    
    id = Column(Integer, primary_key=True, index=True)
    image_id = Column(Integer, ForeignKey("image_assets.id", ondelete="CASCADE"), nullable=False)
    defect_type = Column(Enum(DefectType), nullable=False, index=True)
    confidence = Column(Float, nullable=False)
    bbox_x = Column(Float, nullable=False)
    bbox_y = Column(Float, nullable=False)
    bbox_width = Column(Float, nullable=False)
    bbox_height = Column(Float, nullable=False)
    thermal_anomaly_score = Column(Float, default=0.0)
    max_temperature = Column(Float)
    min_temperature = Column(Float)
    avg_temperature = Column(Float)
    model_version = Column(String(50))
    inference_time_ms = Column(Float)
    raw_result = Column(JSON)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    image = relationship("ImageAsset", back_populates="model_detections")
    review_label = relationship("ReviewLabel", back_populates="detection", uselist=False)
    
    __table_args__ = (
        Index("ix_detection_defect_confidence", "defect_type", "confidence"),
    )


class ReviewLabel(Base):
    __tablename__ = "review_labels"
    
    id = Column(Integer, primary_key=True, index=True)
    image_id = Column(Integer, ForeignKey("image_assets.id", ondelete="CASCADE"), nullable=False)
    detection_id = Column(Integer, ForeignKey("model_detections.id"), nullable=True)
    defect_type = Column(Enum(DefectType), nullable=False)
    defect_status = Column(Enum(DefectStatus), default=DefectStatus.PENDING_REVIEW, index=True)
    reviewer_notes = Column(Text)
    reviewer_name = Column(String(100))
    bbox_x = Column(Float)
    bbox_y = Column(Float)
    bbox_width = Column(Float)
    bbox_height = Column(Float)
    thermal_anomaly_score = Column(Float)
    is_manual_annotation = Column(Boolean, default=False)
    overrides_detection = Column(Boolean, default=False)
    reviewed_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    image = relationship("ImageAsset", back_populates="review_labels")
    detection = relationship("ModelDetection", back_populates="review_label")
    
    __table_args__ = (
        Index("ix_review_status_type", "defect_status", "defect_type"),
    )
