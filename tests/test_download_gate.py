import pytest

from app.models.setting import SystemSetting
from app.models.video import Video
from app.services.drive_service import DriveService
from app.services.download_settings import DOWNLOADS_ENABLED_KEY, downloads_enabled, set_downloads_enabled


class SettingsDB:
    def __init__(self):
        self.rows = {}

    async def get(self, model, key):
        return self.rows.get(key) if model is SystemSetting else None

    def add(self, row):
        self.rows[row.key] = row

    async def commit(self):
        pass


@pytest.mark.asyncio
async def test_global_download_block_overrides_explicit_allow():
    db = SettingsDB()
    video = Video(title="Episode", source_filename="episode.mkv", allow_download_policy="ALLOW")
    assert await downloads_enabled(db)
    assert await DriveService.get_effective_download_policy(db, video)
    await set_downloads_enabled(db, False)
    assert db.rows[DOWNLOADS_ENABLED_KEY].value == "false"
    assert not await DriveService.get_effective_download_policy(db, video)
    await set_downloads_enabled(db, True)
    assert await DriveService.get_effective_download_policy(db, video)
    video.allow_download_policy = "DENY"
    assert not await DriveService.get_effective_download_policy(db, video)
