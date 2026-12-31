"""Platform-wide gate for direct file downloads."""
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.setting import SystemSetting

DOWNLOADS_ENABLED_KEY = "downloads.enabled"


async def downloads_enabled(db: AsyncSession) -> bool:
    row = await db.get(SystemSetting, DOWNLOADS_ENABLED_KEY)
    # Preserve existing installations until an administrator changes the setting.
    return row is None or row.value == "true"


async def set_downloads_enabled(db: AsyncSession, enabled: bool) -> None:
    row = await db.get(SystemSetting, DOWNLOADS_ENABLED_KEY)
    value = "true" if enabled else "false"
    if row is None:
        db.add(SystemSetting(key=DOWNLOADS_ENABLED_KEY, value=value,
                             description="Allow direct video file downloads platform-wide"))
    else:
        row.value = value
    await db.commit()
