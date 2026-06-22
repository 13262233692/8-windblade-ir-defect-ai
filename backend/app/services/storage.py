import os
import io
import hashlib
import aiofiles
from typing import Optional, Tuple
from datetime import datetime
from PIL import Image
from app.config import get_settings

settings = get_settings()


class ObjectStorageService:
    def __init__(self):
        self.base_path = settings.STORAGE_BASE_PATH
        self.thumb_size = settings.THUMBNAIL_SIZE
        self._ensure_directories()
    
    def _ensure_directories(self):
        dirs = [
            self.base_path,
            os.path.join(self.base_path, "originals"),
            os.path.join(self.base_path, "thumbnails"),
            os.path.join(self.base_path, "temp"),
        ]
        for d in dirs:
            os.makedirs(d, exist_ok=True)
    
    def _get_storage_paths(self, batch_code: str, filename: str) -> Tuple[str, str]:
        date_str = datetime.utcnow().strftime("%Y/%m/%d")
        safe_name = self._sanitize_filename(filename)
        unique_id = hashlib.md5(f"{batch_code}_{safe_name}_{datetime.utcnow().timestamp()}".encode()).hexdigest()[:12]
        
        rel_original = f"originals/{date_str}/{batch_code}_{unique_id}_{safe_name}"
        rel_thumbnail = f"thumbnails/{date_str}/{batch_code}_{unique_id}_thumb_{safe_name}"
        
        full_original = os.path.join(self.base_path, rel_original)
        full_thumbnail = os.path.join(self.base_path, rel_thumbnail)
        
        os.makedirs(os.path.dirname(full_original), exist_ok=True)
        os.makedirs(os.path.dirname(full_thumbnail), exist_ok=True)
        
        return full_original, full_thumbnail, rel_original, rel_thumbnail
    
    def _sanitize_filename(self, filename: str) -> str:
        return "".join(c for c in filename if c.isalnum() or c in (" ", ".", "_", "-")).strip()
    
    async def save_image(
        self,
        batch_code: str,
        filename: str,
        file_content: bytes
    ) -> Tuple[str, str, int, int, int, str]:
        full_original, full_thumbnail, rel_original, rel_thumbnail = self._get_storage_paths(batch_code, filename)
        
        async with aiofiles.open(full_original, "wb") as f:
            await f.write(file_content)
        
        file_size = len(file_content)
        file_hash = hashlib.sha256(file_content).hexdigest()
        
        width, height = await self._get_image_dimensions(file_content)
        await self._create_thumbnail(file_content, full_thumbnail)
        
        return rel_original, rel_thumbnail, width, height, file_size, file_hash
    
    async def _get_image_dimensions(self, file_content: bytes) -> Tuple[int, int]:
        try:
            img = Image.open(io.BytesIO(file_content))
            return img.width, img.height
        except Exception:
            return 0, 0
    
    async def _create_thumbnail(self, file_content: bytes, output_path: str):
        try:
            img = Image.open(io.BytesIO(file_content))
            img.thumbnail(self.thumb_size, Image.Resampling.LANCZOS)
            if img.mode in ("RGBA", "P"):
                img = img.convert("RGB")
            img.save(output_path, "JPEG", quality=85)
        except Exception:
            pass
    
    async def get_file_content(self, relative_path: str) -> Optional[bytes]:
        full_path = os.path.join(self.base_path, relative_path)
        if not os.path.exists(full_path):
            return None
        async with aiofiles.open(full_path, "rb") as f:
            return await f.read()
    
    def get_file_url(self, relative_path: str) -> str:
        return f"/storage/{relative_path}"
    
    def get_full_path(self, relative_path: str) -> str:
        return os.path.join(self.base_path, relative_path)
    
    def file_exists(self, relative_path: str) -> bool:
        return os.path.exists(os.path.join(self.base_path, relative_path))
    
    def delete_file(self, relative_path: str) -> bool:
        full_path = os.path.join(self.base_path, relative_path)
        if os.path.exists(full_path):
            os.remove(full_path)
            return True
        return False


storage_service = ObjectStorageService()
