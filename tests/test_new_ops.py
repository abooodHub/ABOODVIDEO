import importlib.util
import asyncio
from contextlib import asynccontextmanager
import json
import secrets
import uuid
from datetime import datetime, timezone
from pathlib import Path

import httpx
import pytest
from cryptography.exceptions import InvalidTag

from app.core.config import settings
from app.core.database import SyncSessionLocal
from app.models.user import User, UserRole
from app.models.video import Video, VideoStatus
from app.security.hashing import hash_password
from app.services.database_backup import encrypt_file
from app.services.disk_forecast import forecast
from app.services import daily_report
from test_admin_actions_isolated import portal


def test_disk_forecast_requires_real_history():
    now = datetime(2026, 12, 3, tzinfo=timezone.utc)
    history = {f"2026-12-0{i}": json.dumps({"used": i * 100, "total": 1000}) for i in (1, 2, 3)}
    assert forecast({}, 700, 1000, now)["days_remaining"] is None
    result = forecast(history, 700, 1000, now)
    assert result["growth_bytes_per_day"] == 100
    assert result["days_remaining"] == 7
    assert result["estimated_date"] == "2026-12-10"
    assert forecast(history, 700, 2000, now)["days_remaining"] is None


def test_daily_report_is_saved_once_per_utc_day(monkeypatch):
    from collections import namedtuple
    class Cache(dict):
        async def get(self, key): return super().get(key)
        async def set(self, key, value, **kwargs): self[key] = value
    @asynccontextmanager
    async def factory():
        yield object()
    calls = []
    async def collect(db, start, end):
        calls.append((start, end))
        return {"views": 2, "traffic_bytes": 100}
    monkeypatch.setattr(daily_report, "collect", collect)
    cache = Cache()
    disk = namedtuple("Disk", "used free total")(20, 80, 100)
    now = datetime(2026, 12, 3, 12, tzinfo=timezone.utc)
    asyncio.run(daily_report.save_previous_day(cache, factory, disk, now))
    asyncio.run(daily_report.save_previous_day(cache, factory, disk, now))
    assert len(calls) == 1 and calls[0][0].date().isoformat() == "2026-12-02"
    assert json.loads(cache[daily_report.PREFIX + "latest"])["disk_at_generation"]["free"] == 80


def test_downloaded_backup_decrypts_and_detects_tampering(tmp_path):
    path = Path(__file__).resolve().parents[1] / "scripts" / "restore_backup_check.py"
    spec = importlib.util.spec_from_file_location("restore_check", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    plain, encrypted, restored = (tmp_path / x for x in ("plain", "encrypted", "restored"))
    plain.write_bytes(b"PGDMP" + b"test" * 1024)
    encrypt_file(plain, encrypted)
    key = settings.BACKUP_ENCRYPTION_KEY or settings.SECRET_KEY
    module.decrypt(encrypted, restored, key)
    assert restored.read_bytes() == plain.read_bytes()
    content = bytearray(encrypted.read_bytes())
    content[-1] ^= 1
    encrypted.write_bytes(content)
    with pytest.raises(InvalidTag):
        module.decrypt(encrypted, tmp_path / "bad", key)


def test_numbering_preview_conflict_and_undo(portal):
    name = "ops" + uuid.uuid4().hex[:10]
    password = secrets.token_urlsafe(24)
    ids = [uuid.uuid4() for _ in range(3)]
    with SyncSessionLocal() as db:
        owner = User(id=uuid.uuid4(), username=name, email=name+"@example.invalid",
                     hashed_password=hash_password(password), role=UserRole.OWNER, is_active=True)
        db.add(owner); db.flush()
        db.add_all([Video(id=vid, user_id=owner.id, title=name+str(i), series_name=name,
                          season_number=1, episode_number=i+1, source_filename="test.mp4",
                          status=VideoStatus.READY) for i, vid in enumerate(ids)])
        db.commit()
    with httpx.Client(base_url=portal) as client:
        login = client.post("/api/v1/auth/login", json={"username_or_email":name, "password":password})
        assert login.status_code == 200 and login.json()["success"]
        headers = {"X-CSRF-Token": login.json()["csrf_token"]}
        base = "/api/v1/admin/operations"
        payload = {"ids": [str(x) for x in ids[:2]], "season": 1, "start": 4}
        preview = client.post(base+"/episode-numbering", json=payload, headers=headers)
        assert preview.status_code == 200, preview.text
        digest = preview.json()["digest"]
        assert client.post(base+"/episode-numbering", json={**payload, "digest":"0"*64}, headers=headers).status_code == 409
        applied = client.post(base+"/episode-numbering", json={**payload, "digest":digest}, headers=headers)
        assert applied.status_code == 200, applied.text
        event = applied.json()["event_id"]
        assert client.get(base+"/changes").json()["items"][0]["id"] == event
        assert client.post(base+"/changes/"+event+"/undo", json={"confirm":True}, headers=headers).status_code == 200
        assert client.post(base+"/changes/"+event+"/undo", json={"confirm":True}, headers=headers).status_code == 409
        assert client.get(base+"/recovery").status_code == 200
        report = client.get(base+"/report")
        assert report.status_code == 200, report.text
        assert {"views", "traffic_bytes", "qualities"} <= report.json()["recent"].keys()
    with SyncSessionLocal() as db:
        assert [db.get(Video, x).episode_number for x in ids] == [1, 2, 3]


@pytest.mark.parametrize("width", [1440, 390])
def test_operations_workspace_browser(portal, width):
    from playwright.sync_api import sync_playwright, expect
    name = "uiops" + uuid.uuid4().hex[:10]
    password = secrets.token_urlsafe(24)
    with SyncSessionLocal() as db:
        owner = User(id=uuid.uuid4(), username=name, email=name+"@example.invalid",
                     hashed_password=hash_password(password), role=UserRole.OWNER, is_active=True)
        db.add(owner); db.flush()
        db.add_all([Video(id=uuid.uuid4(), user_id=owner.id, title=name+str(i), series_name=name,
                          season_number=1, episode_number=i+1, source_filename="test.mp4",
                          status=VideoStatus.READY) for i in range(2)])
        db.commit()
    with sync_playwright() as engine:
        browser = engine.chromium.launch()
        page = browser.new_page(viewport={"width": width, "height": 860})
        page.route("**/*", lambda r: r.continue_() if r.request.url.startswith(portal+"/") else r.abort())
        page.goto(portal+"/admin/login")
        page.locator("#username").fill(name); page.locator("#password").fill(password)
        page.locator("#login-submit").click(); page.wait_for_url("**/admin")
        expect(page.get_by_role("heading", name="حالة الموارد والتنبيهات")).to_be_visible()
        page.goto(portal+"/admin/series/detail?s="+name)
        master = page.locator("#work-select-all")
        expect(master).to_be_enabled()
        master.check()
        expect(page.locator("#selected-count")).to_contain_text("2")
        page.locator("#work-start").fill("3")
        page.once("dialog", lambda d: d.accept())
        with page.expect_response(lambda r: r.url.endswith("/series-folders/organize") and r.request.method == "POST") as reply:
            page.locator("#work-bulk").click()
        assert reply.value.ok
        expect(page.locator("#work-bulk-status")).to_contain_text("تم تحديث الحلقات")
        expect(page.locator("#selected-count")).to_contain_text("0")
        page.goto(portal+"/admin/audit")
        expect(page.get_by_role("heading", name="سجل العمليات")).to_be_visible()
        page.goto(portal+"/admin/storage")
        expect(page.get_by_role("heading", name="توقع امتلاء القرص")).to_be_visible()
        page.goto(portal+"/admin/processing")
        expect(page.get_by_role("heading", name="مركز الاستعادة")).to_be_visible()
        page.goto(portal+"/admin/analytics")
        expect(page.get_by_role("heading", name="التقرير اليومي وجودة المشاهدة")).to_be_visible()
        browser.close()
