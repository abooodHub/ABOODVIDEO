"""Administrator monitoring configuration and quality reports."""
import re
from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field, model_validator
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.database import get_db
from app.core.redis import get_cache_client
from app.models.setting import SystemSetting
from app.security.auth import require_permission, Permission
from app.security.csrf import check_csrf_protection
from app.services import monitoring as m
from app.services.object_storage import seal_config

router = APIRouter(prefix="/admin/monitoring", tags=["Monitoring"], dependencies=[
    Depends(require_permission(Permission.SETTINGS_WRITE)), Depends(check_csrf_protection)])


class Config(BaseModel):
    enabled: bool = False
    telegram_token: str | None = Field(default=None, max_length=200)
    telegram_chat: str | None = Field(default=None, max_length=100)
    discord_url: str | None = Field(default=None, max_length=500)
    disk_percent: int = Field(default=85, ge=50, le=99)
    stall_percent: int = Field(default=15, ge=1, le=100)
    min_samples: int = Field(default=5, ge=1, le=1000)

    @model_validator(mode="after")
    def validate_secrets(self):
        if self.telegram_token and not re.fullmatch(r"[0-9]+:[A-Za-z0-9_-]+", self.telegram_token):
            raise ValueError("Invalid Telegram token")
        if self.discord_url and not m.discord_valid(self.discord_url):
            raise ValueError("Invalid Discord webhook")
        return self


def public(cfg):
    return {k: v for k, v in cfg.items() if k not in ("telegram_token", "discord_url")} | {
        "telegram_configured": bool(cfg["telegram_token"]), "discord_configured": bool(cfg["discord_url"])}


@router.get("/config")
async def config(response: Response, db: AsyncSession = Depends(get_db)):
    response.headers["Cache-Control"] = "no-store"
    return public(await m.policy(db))


@router.put("/config")
async def save(body: Config, response: Response, db: AsyncSession = Depends(get_db)):
    cfg = await m.policy(db)
    cfg.update(body.model_dump(exclude_none=True))
    if cfg["enabled"] and not ((cfg["telegram_token"] and cfg["telegram_chat"]) or cfg["discord_url"]):
        raise HTTPException(400, "Configure a notification destination first")
    row = await db.get(SystemSetting, m.KEY)
    if row:
        row.value = seal_config(cfg)
    else:
        db.add(SystemSetting(key=m.KEY, value=seal_config(cfg), is_encrypted=True))
    await db.commit()
    response.headers["Cache-Control"] = "no-store"
    return public(cfg)


@router.post("/test")
async def test(db: AsyncSession = Depends(get_db)):
    if not await m.deliver(await m.policy(db), "ABOODVIDEO - اختبار التنبيهات"):
        raise HTTPException(502, "Notification delivery failed or no destination configured")
    return {"ok": True}


@router.get("/report")
async def report(response: Response):
    import json
    response.headers["Cache-Control"] = "no-store"
    cache = get_cache_client()
    status = await cache.get("monitor:status")
    return {"status": json.loads(status) if status else None,
            "day": await m.totals(cache, 24), "week": await m.totals(cache, 168),
            "rankings": await m.rankings(cache, 24)}
