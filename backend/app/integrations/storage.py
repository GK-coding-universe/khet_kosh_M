from pathlib import Path
import uuid
from typing import Optional

import httpx

from app.config import get_settings


class StorageResult:
    def __init__(self, url: str, provider: str, object_key: str):
        self.url = url
        self.provider = provider
        self.object_key = object_key


async def upload_residue_image(
    file_bytes: bytes,
    filename: str,
    content_type: str = "image/jpeg",
) -> StorageResult:
    """
    Upload a residue image to Supabase Storage when configured; otherwise save
    locally under backend/uploads/ so development and tests work seamlessly.
    """
    settings = get_settings()
    ext = Path(filename).suffix.lower() or ".jpg"
    if ext not in {".jpg", ".jpeg", ".png", ".webp"}:
        ext = ".jpg"
    object_key = f"residues/{uuid.uuid4().hex}{ext}"

    if settings.SUPABASE_URL and settings.SUPABASE_SERVICE_ROLE_KEY:
        upload_url = (
            f"{settings.SUPABASE_URL.rstrip('/')}/storage/v1/object/"
            f"{settings.SUPABASE_STORAGE_BUCKET}/{object_key}"
        )
        headers = {
            "Authorization": f"Bearer {settings.SUPABASE_SERVICE_ROLE_KEY}",
            "apikey": settings.SUPABASE_SERVICE_ROLE_KEY,
            "Content-Type": content_type,
            "x-upsert": "true",
        }
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.post(upload_url, content=file_bytes, headers=headers)
            if resp.status_code in (200, 201):
                public_url = (
                    f"{settings.SUPABASE_URL.rstrip('/')}/storage/v1/object/public/"
                    f"{settings.SUPABASE_STORAGE_BUCKET}/{object_key}"
                )
                return StorageResult(url=public_url, provider="supabase_storage", object_key=object_key)

    # Local persistent fallback
    target_path = settings.uploads_dir / object_key
    target_path.parent.mkdir(parents=True, exist_ok=True)
    target_path.write_bytes(file_bytes)
    return StorageResult(url=f"/uploads/{object_key}", provider="local_disk", object_key=object_key)


def storage_status() -> dict:
    settings = get_settings()
    configured = bool(settings.SUPABASE_URL and settings.SUPABASE_SERVICE_ROLE_KEY)
    return {
        "provider": "supabase_storage" if configured else "local_disk",
        "supabase_configured": configured,
        "bucket": settings.SUPABASE_STORAGE_BUCKET if configured else None,
    }
