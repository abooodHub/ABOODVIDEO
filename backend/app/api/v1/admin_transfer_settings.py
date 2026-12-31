"""Runtime delivery and official admin uploader pacing policy."""
import json
import time

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.models.setting import SystemSetting
from app.security.auth import require_owner_or_admin
from app.security.csrf import check_csrf_protection
from app.services.download_settings import downloads_enabled, set_downloads_enabled

router = APIRouter(
    prefix="/admin/transfer-settings",
    tags=["Admin Transfer Settings"],
    dependencies=[Depends(require_owner_or_admin), Depends(check_csrf_protection)],
)
SETTING_KEY = "transfer_policy"
DEFAULT_POLICY = {"playback_kbps": 0, "upload_kbps": 0, "concurrent_uploads": 2}
_TRANSFER_POLICY_CACHE_SECONDS = 1.0
_transfer_policy_cache: dict | None = None
_transfer_policy_cached_until = 0.0


def invalidate_transfer_policy_cache() -> None:
    global _transfer_policy_cache, _transfer_policy_cached_until
    _transfer_policy_cache = None
    _transfer_policy_cached_until = 0.0


class TransferPolicyPayload(BaseModel):
    playback_kbps: int = Field(default=0, ge=0, le=1_000_000)
    upload_kbps: int = Field(default=0, ge=0, le=1_000_000)
    concurrent_uploads: int = Field(default=2, ge=1, le=8)


class DownloadGatePayload(BaseModel):
    enabled: bool


@router.get("/downloads")
async def read_download_gate(response: Response, db: AsyncSession = Depends(get_db)):
    response.headers["Cache-Control"] = "no-store"
    return {"enabled": await downloads_enabled(db)}


@router.put("/downloads")
async def update_download_gate(payload: DownloadGatePayload, response: Response, db: AsyncSession = Depends(get_db)):
    response.headers["Cache-Control"] = "no-store"
    await set_downloads_enabled(db, payload.enabled)
    return {"enabled": payload.enabled}


async def get_transfer_policy(db: AsyncSession) -> dict:
    global _transfer_policy_cache, _transfer_policy_cached_until
    now = time.monotonic()
    if _transfer_policy_cache is not None and now < _transfer_policy_cached_until:
        return dict(_transfer_policy_cache)
    row = await db.get(SystemSetting, SETTING_KEY)
    value = parse_transfer_policy(row.value if row else None)
    _transfer_policy_cache = dict(value)
    _transfer_policy_cached_until = now + _TRANSFER_POLICY_CACHE_SECONDS
    return value


def parse_transfer_policy(raw_value: str | None) -> dict:
    """Parse a transfer setting read as part of a request's DB snapshot."""
    if not raw_value:
        return dict(DEFAULT_POLICY)
    try:
        return TransferPolicyPayload(**json.loads(raw_value)).model_dump()
    except (ValueError, TypeError):
        return dict(DEFAULT_POLICY)


@router.get("")
async def read_transfer_policy(response: Response, db: AsyncSession = Depends(get_db)):
    response.headers["Cache-Control"] = "no-store"
    return await get_transfer_policy(db)


@router.put("")
async def update_transfer_policy(payload: TransferPolicyPayload, response: Response, db: AsyncSession = Depends(get_db)):
    response.headers["Cache-Control"] = "no-store"
    value = json.dumps(payload.model_dump(), separators=(",", ":"))
    row = await db.get(SystemSetting, SETTING_KEY)
    if row is None:
        db.add(SystemSetting(key=SETTING_KEY, value=value,
                             description="Per-response Nginx playback cap and official browser upload pacing"))
    else:
        row.value = value
    await db.commit()
    invalidate_transfer_policy_cache()
    return payload.model_dump()
