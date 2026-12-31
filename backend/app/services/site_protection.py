"""Per-video opt-in requirement for signed OK Donghua playback."""
from app.models.setting import SystemSetting


def protection_key(video_id):
    return 'ok_site_protected:' + str(video_id)


async def is_protected(db, video_id):
    row = await db.get(SystemSetting, protection_key(video_id))
    return bool(row and row.value == 'true')
