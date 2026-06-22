from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    APP_NAME: str = "Windblade IR Defect AI Platform"
    DEBUG: bool = True
    
    DATABASE_URL: str = "sqlite+aiosqlite:///./windblade.db"
    SYNC_DATABASE_URL: str = "sqlite:///./windblade.db"
    
    STORAGE_BASE_PATH: str = "./storage"
    THUMBNAIL_SIZE: tuple = (300, 200)
    
    INFERENCE_QUEUE_MAX_SIZE: int = 1000
    INFERENCE_WORKER_COUNT: int = 2
    INFERENCE_SIMULATE_FAILURE_RATE: float = 0.05
    INFERENCE_MIN_DELAY: float = 1.0
    INFERENCE_MAX_DELAY: float = 3.0
    
    DEFECT_TYPES: list = ["debonding", "water_intrusion", "lightning_hotspot", "edge_crack"]
    DEFECT_STATUSES: list = ["pending_review", "confirmed_defect", "false_positive", "needs_reshoot"]
    
    class Config:
        env_file = ".env"


@lru_cache()
def get_settings():
    return Settings()
