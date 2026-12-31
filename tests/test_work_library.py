import secrets
import uuid
import pytest
from app.core.database import SyncSessionLocal
from app.models import User, Video
from app.models.folder import Folder
from app.models.series import Series
from app.models.user import UserRole
from app.models.video import VideoStatus, VideoVisibility
from app.security.hashing import hash_password
from test_admin_actions_isolated import portal

@pytest.mark.parametrize("width", [1440, 390])
def test_work_library_inline(portal, width):
    from playwright.sync_api import sync_playwright, expect
    uid, fid, sid = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    name = "Work" + uid.hex[:8]
    password = secrets.token_urlsafe(24)
    with SyncSessionLocal() as db:
        db.add(User(id=uid, username=name, email=name+"@example.invalid", hashed_password=hash_password(password), role=UserRole.OWNER, is_active=True))
        db.flush()
        db.add(Folder(id=fid, user_id=uid, name=name))
        db.flush()
        db.add(Series(id=sid, owner_id=uid, title=name, parent_folder_id=fid))
        db.flush()
        db.add(Video(user_id=uid, folder_id=fid, series_id=sid, series_name=name, title="Episode 1", source_filename="test.mp4", status=VideoStatus.READY, visibility=VideoVisibility.UNLISTED, season_number=1, episode_number=1))
        db.commit()
    with sync_playwright() as p:
        browser = p.chromium.launch()
        context = browser.new_context(viewport={"width":width,"height":900})
        context.route("**/*", lambda route: route.continue_() if route.request.url.startswith(portal+"/") else route.abort())
        assert context.request.post(portal+"/api/v1/auth/login", data={"username_or_email":name,"password":password}).ok
        page = context.new_page()
        page.goto(portal+"/admin/videos")
        page.locator(".drive-row .name-primary").filter(has_text=name).first.click()
        expect(page.locator("#work-library-open")).to_be_visible()
        expect(page.locator("#work-library")).to_be_hidden()
        assert page.url == portal+"/admin/videos" and len(context.pages) == 1
        page.locator("#work-library-open").click()
        expect(page.locator("#work-library")).to_be_visible()
        frame = page.frame_locator("#work-library-frame")
        expect(frame.locator("#sd-title")).to_have_text(name)
        expect(frame.locator("#sd-share-series")).to_be_visible()
        expect(frame.locator("#sd-open-quality")).to_be_visible()
        page.locator("#work-library-back").click()
        expect(page.locator("#work-library")).to_be_hidden()
        expect(page.locator("#work-library-open")).to_be_visible()
        assert page.url == portal+"/admin/videos" and len(context.pages) == 1
        browser.close()
