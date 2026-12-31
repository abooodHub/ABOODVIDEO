"""Display name for the platform console."""
from fastapi import APIRouter, Depends, Response
import re
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.models.setting import SystemSetting
from app.security.auth import require_owner_or_admin
from app.security.csrf import check_csrf_protection

router = APIRouter(tags=["Platform branding"])
KEY = "platform_display_name"
DEFAULT = "ABOODVIDEO"
ACCENT_KEY = "admin_console_accent"
DEFAULT_ACCENT = "#4cddc9"


def luminance(color: str) -> float:
    channels = [int(color[i:i+2], 16) / 255 for i in (1, 3, 5)]
    linear = [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in channels]
    return sum(v * weight for v, weight in zip(linear, (0.2126, 0.7152, 0.0722)))


class BrandName(BaseModel):
    name: str = Field(min_length=1, max_length=48)
    accent: str | None = None

    @field_validator("accent")
    @classmethod
    def validate_accent(cls, value):
        if value is None:
            return value
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", value):
            raise ValueError("Invalid accent")
        if (luminance(value) + 0.05) / (luminance("#092824") + 0.05) < 4.5:
            raise ValueError("Insufficient contrast")
        return value.lower()

    @field_validator("name")
    @classmethod
    def validate_name(cls, value):
        value = value.strip()
        if not value or any(ord(c) < 32 or ord(c) == 127 for c in value):
            raise ValueError("Invalid display name")
        return value


@router.get("/branding")
async def read_branding(response: Response, db: AsyncSession = Depends(get_db)):
    response.headers["Cache-Control"] = "no-store"
    row = await db.get(SystemSetting, KEY)
    accent = await db.get(SystemSetting, ACCENT_KEY)
    return {"name": row.value if row else DEFAULT, "accent": accent.value if accent else DEFAULT_ACCENT}


@router.put("/admin/branding", dependencies=[
    Depends(require_owner_or_admin), Depends(check_csrf_protection),
])
async def save_branding(payload: BrandName, db: AsyncSession = Depends(get_db)):
    row = await db.get(SystemSetting, KEY)
    if row:
        row.value = payload.name
    else:
        db.add(SystemSetting(key=KEY, value=payload.name))
    if payload.accent is not None:
        accent = await db.get(SystemSetting, ACCENT_KEY)
        if accent:
            accent.value = payload.accent
        else:
            db.add(SystemSetting(key=ACCENT_KEY, value=payload.accent))
    await db.commit()
    accent = await db.get(SystemSetting, ACCENT_KEY)
    return {"name": payload.name, "accent": accent.value if accent else DEFAULT_ACCENT}
