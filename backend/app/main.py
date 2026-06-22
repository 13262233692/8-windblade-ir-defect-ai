from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from app.config import get_settings
from app.database import init_db
from app.services.inference_queue import inference_queue
from app.api import turbines, batches, images, inference, reviews, query, reshoot
import os

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    os.makedirs(settings.STORAGE_BASE_PATH, exist_ok=True)
    await init_db()
    await inference_queue.start()
    yield
    await inference_queue.stop()


app = FastAPI(
    title=settings.APP_NAME,
    description="海上风电场风机叶片红外巡检缺陷标注平台 API",
    version="1.0.0",
    lifespan=lifespan
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

storage_dir = os.path.abspath(settings.STORAGE_BASE_PATH)
if os.path.exists(storage_dir):
    app.mount("/storage", StaticFiles(directory=storage_dir), name="storage")


@app.get("/api/health")
async def health_check():
    return {
        "status": "healthy",
        "app": settings.APP_NAME,
        "queue_size": inference_queue.get_queue_size(),
        "workers_running": len(inference_queue._workers)
    }


app.include_router(turbines.router)
app.include_router(batches.router)
app.include_router(images.router)
app.include_router(inference.router)
app.include_router(reviews.router)
app.include_router(query.router)
app.include_router(reshoot.router)


@app.get("/")
async def root():
    return {
        "name": settings.APP_NAME,
        "version": "1.0.0",
        "docs": "/docs",
        "api_prefix": "/api"
    }
