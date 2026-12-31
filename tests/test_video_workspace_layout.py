import uuid
import json
import secrets
import pytest
from app.core.database import SyncSessionLocal
from app.models import User, Video
from app.models.user import UserRole
from app.models.video import VideoStatus, VideoVisibility
from app.security.hashing import hash_password
from test_admin_actions_isolated import portal


@pytest.mark.parametrize("width", [1440, 390])
def test_video_workspace(portal, width):
    from playwright.sync_api import sync_playwright, expect
    uid, vid = uuid.uuid4(), uuid.uuid4()
    name, password = "qa" + uid.hex[:12], secrets.token_urlsafe(24)
    with SyncSessionLocal() as db:
        db.add(User(id=uid, username=name, email=name+"@example.invalid",
                    hashed_password=hash_password(password), role=UserRole.OWNER, is_active=True))
        db.flush()
        db.add(Video(id=vid, user_id=uid, title="Sample episode", source_filename="studio_package_sample.m3u8",
                     description=json.dumps({"series_name":"Sample series","episode_number":1,"relative_source_path":"Sample 001.mkv"}),
                     status=VideoStatus.READY, visibility=VideoVisibility.UNLISTED))
        db.commit()
    with sync_playwright() as p:
        browser = p.chromium.launch()
        ctx = browser.new_context(viewport={"width": width, "height": 900})
        ctx.route("**/*", lambda route: route.continue_() if route.request.url.startswith(portal+"/") else route.abort())
        assert ctx.request.post(portal+"/api/v1/auth/login", data={"username_or_email": name, "password": password}).ok
        page = ctx.new_page()
        page.set_default_timeout(8000)
        page.goto(portal+"/admin/videos/detail?v="+str(vid))
        expect(page.locator("#detail-title")).to_have_text("Sample episode")
        expect(page.locator("#overview-grid")).to_contain_text("Sample 001.mkv")
        expect(page.locator("#overview-grid")).not_to_contain_text("relative_source_path")
        page.locator("#btn-quick-embed").click()
        expect(page.locator("#tab-sharing #detail-policy-select")).to_be_visible()
        for tab in ["media", "subtitles", "sharing", "storage", "processing", "inspection", "analytics", "overview"]:
            page.locator("#tab-btn-"+tab).click()
            expect(page.locator("#tab-"+tab)).to_be_visible()
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
        browser.close()
