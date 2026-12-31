import secrets
import uuid
import pytest
from playwright.sync_api import sync_playwright, expect
from app.core.database import SyncSessionLocal
from app.models.user import User, UserRole
from app.models.video import Video, VideoStatus
from app.security.hashing import hash_password
from test_admin_actions_isolated import portal


@pytest.mark.parametrize("width", [1440, 390])
def test_console_search_identity_and_quality_dialog(portal, width):
    name = "console" + uuid.uuid4().hex[:10]
    password = secrets.token_urlsafe(24)
    with SyncSessionLocal() as db:
        owner = User(id=uuid.uuid4(), username=name, email=name+"@example.invalid",
                     hashed_password=hash_password(password), role=UserRole.OWNER, is_active=True)
        other = User(id=uuid.uuid4(), username=name+"other", email=name+"other@example.invalid",
                     hashed_password=hash_password(password), role=UserRole.OWNER, is_active=True)
        db.add_all([owner, other]); db.flush()
        db.add_all([
            Video(id=uuid.uuid4(), user_id=owner.id, title=name+" episode", series_name=name,
                  season_number=1, episode_number=1, source_filename="test.mp4", status=VideoStatus.READY),
            Video(id=uuid.uuid4(), user_id=other.id, title=name+" private", series_name=name+" private",
                  source_filename="other.mp4", status=VideoStatus.READY)
        ])
        db.commit()
    with sync_playwright() as engine:
        browser = engine.chromium.launch()
        page = browser.new_page(viewport={"width":width,"height":860})
        page.route("**/*", lambda r: r.continue_() if r.request.url.startswith(portal+"/") else r.abort())
        assert page.request.get(portal+"/api/v1/admin/console-search?q=abc").status in (401, 403)
        page.goto(portal+"/admin/login")
        page.locator("#username").fill(name); page.locator("#password").fill(password)
        page.locator("#login-submit").click(); page.wait_for_url("**/admin")
        page.locator("#consoleSearchOpen").click()
        page.locator("#consoleSearchInput").fill(name)
        expect(page.locator("#consoleSearchResults")).to_contain_text(name+" episode")
        expect(page.locator("#consoleSearchResults")).not_to_contain_text(name+" private")
        page.locator("#consoleSearchClose").click()
        page.goto(portal+"/admin/series/detail?s="+name)
        expect(page.locator("#sd-title")).to_have_text(name)
        page.locator("#sd-episode-search").fill("missing")
        expect(page.locator("#sd-filter-count")).to_contain_text("0 من 1")
        page.locator("#sd-episode-search").fill("episode")
        expect(page.locator("#sd-filter-count")).to_contain_text("1 من 1")
        page.goto(portal+"/admin/settings#branding")
        page.locator('[data-console-accent="#76b7ff"]').click()
        expect(page.locator("#console-accent-value")).to_have_text("#76b7ff")
        with page.expect_response(lambda r: r.url.endswith("/api/v1/admin/branding") and r.request.method == "PUT") as saved:
            page.locator("#platform-brand-form button[type=submit]").click()
        assert saved.value.ok
        page.reload()
        expect(page.locator("#console-accent-value")).to_have_text("#76b7ff")
        assert page.request.get(portal+"/api/v1/admin/analytics/series?quality=invalid").status == 422
        assert page.request.get(portal+"/api/v1/admin/analytics/series?quality=720p&q="+name).ok
        page.goto(portal+"/admin/quality?s="+name)
        page.route("**/api/v1/admin/quality-settings/series?*", lambda r: r.fulfill(json={
            "available_qualities":["360p","720p"],"disabled_qualities":[],
            "ready_counts":{"360p":1,"720p":1},"size_bytes":{"360p":1000,"720p":2000},
            "unknown_size_counts":{}}))
        calls = []
        def preview(route):
            payload = route.request.post_data_json
            calls.append(payload["confirm"])
            route.fulfill(json={"eligible_count":1,"size_bytes":1000,"skipped_count":0,
                                "removed_bytes":1000,"pending_cleanup_count":0})
        page.route("**/api/v1/admin/quality-settings/series/delete?*", preview)
        page.locator("#quality-center-series").select_option(name)
        page.locator("#series-quality-options input[value='360p']").check()
        page.locator("#series-quality-delete").click()
        expect(page.locator("#qualityConfirmDialog")).to_be_visible()
        expect(page.locator("#qualityConfirmSubmit")).to_be_disabled()
        page.locator("#qualityConfirmDialog button[value=cancel]").click()
        assert calls == [None]
        browser.close()
