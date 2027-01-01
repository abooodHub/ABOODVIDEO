"""Responsive console checks against the disposable local platform."""
import os
from pathlib import Path
import secrets
import uuid
import sys

import pytest
from app.core.database import SyncSessionLocal
from app.models.user import User, UserRole
from app.security.hashing import hash_password
from test_admin_actions_isolated import portal

@pytest.mark.parametrize("width", [1440, 390])
def test_console_responsive(portal, width):
    if sys.platform == "win32":
        os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(Path.home() / "AppData/Local/ms-playwright")
    from playwright.sync_api import sync_playwright, expect
    name = "design" + uuid.uuid4().hex[:10]
    password = secrets.token_urlsafe(24)
    with SyncSessionLocal() as db:
        db.add(User(id=uuid.uuid4(), username=name, email=name+"@example.invalid",
                    hashed_password=hash_password(password), role=UserRole.OWNER, is_active=True))
        db.commit()
    with sync_playwright() as engine:
        browser = engine.chromium.launch()
        page = browser.new_page(viewport={"width":width,"height":860}, reduced_motion="reduce")
        page.set_default_timeout(8000)
        page.route("**/*", lambda route: route.continue_() if route.request.url.startswith(portal+"/") else route.abort())
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(portal+"/admin/login")
        page.locator("#username").fill(name)
        page.locator("#password").fill(password)
        page.locator("#login-submit").click()
        page.wait_for_url("**/admin")
        expect(page.locator("#kpiVideosVal")).not_to_have_class(__import__("re").compile("is-loading"), timeout=15000)
        shots = Path(os.environ["ABOODVIDEO_TEST_STORAGE_PATH"]).parent / "console-screenshots"
        shots.mkdir(exist_ok=True)
        brief = page.locator(".studio-home>.brief").bounding_box()
        audience = page.locator(".studio-home>.audience").bounding_box()
        services = page.locator(".studio-home>.dash-service-panel").bounding_box()
        assert brief and audience and services and brief["y"] < audience["y"]
        if width >= 1150:
            assert abs(audience["y"] - services["y"]) < 3
        else:
            assert services["y"] > audience["y"]
        page.screenshot(path=str(shots / f"dashboard-{width}.png"), full_page=True)
        expect(page.locator("#dashServices")).to_be_visible()
        page.get_by_role("button", name="الخادم والشبكة").click()
        expect(page.locator("#serverPanels")).to_be_visible()
        page.get_by_role("button", name="المحتوى والنشاط").click()
        response = page.request.get(portal + "/api/v1/admin/dashboard")
        assert response.ok
        sample = response.json()
        sample["daily"] = [{"date":"2026-12-27","plays":2},{"date":"2026-12-28","plays":8},{"date":"2026-12-29","plays":4}]
        page.route("**/api/v1/admin/dashboard", lambda route: route.fulfill(json=sample))
        page.reload()
        expect(page.locator("#audienceChart svg .audience-line")).to_have_count(1)
        expect(page.locator("#audienceChart .audience-point")).to_have_count(3)
        page.screenshot(path=str(shots / f"chart-{width}.png"), full_page=True)
        if width < 900:
            page.locator("#sidebarToggleBtn").click()
            expect(page.locator("#sidebarToggleBtn")).to_have_attribute("aria-expanded","true")
            page.locator("#sidebarCloseBtn").click()
        for route in ["/admin/videos", "/admin/series", "/admin/shares", "/admin/upload",
                      "/admin/processing", "/admin/quality", "/admin/analytics", "/admin/storage",
                      "/admin/settings", "/admin/users", "/admin/api-keys", "/admin/security", "/admin/audit"]:
            response = page.goto(portal+route)
            assert response and response.ok, route
            expect(page.locator("#adminSidebar")).to_have_count(1)
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1"), route
            if route == "/admin/videos":
                page.route("**/api/v1/drive/duplicates?*", lambda r: r.fulfill(json={"items":[],"total":0,"unindexed":0}))
                page.route("**/api/v1/drive/visual-review*", lambda r: r.fulfill(json={"status":"idle"}))
                page.locator("#openDuplicateReview").click()
                dialog = page.locator("#duplicateReview")
                expect(dialog).to_be_visible()
                box = dialog.bounding_box()
                assert box and abs(box["x"] + box["width"]/2 - width/2) < 3
                assert abs(box["y"] + box["height"]/2 - 860/2) < 3
                page.locator("#duplicateVisualTab").click()
                expect(page.locator("#duplicateVisualPane")).to_be_visible()
                expect(page.locator(".duplicate-review-footer")).to_be_hidden()
                page.locator("#duplicateVisualTab").press("Home")
                expect(page.locator("#duplicateDigitalPane")).to_be_visible()
                page.screenshot(path=str(shots / f"duplicate-{width}.png"))
                page.keyboard.press("Escape")
                expect(dialog).to_be_hidden()
            if route == "/admin/settings":
                items = page.locator("#tab-overview .sd-item:visible")
                expect(items.first).to_be_visible()
                assert items.evaluate_all("""items => items.every(item => {
                    const box = item.getBoundingClientRect();
                    const group = item.closest('.sd-group').getBoundingClientRect();
                    return box.left >= group.left - 1 && box.right <= group.right + 1;
                })""")
                if width >= 1200:
                    toggle = page.locator("#desktopRail")
                    toggle.click()
                    expect(page.locator("#adminSidebar")).to_be_hidden()
                    page.reload()
                    expect(toggle).to_have_attribute("aria-expanded", "false")
                    toggle.click()
                    expect(page.locator("#adminSidebar")).to_be_visible()
            if route == "/admin/quality":
                calls = []
                def health_response(route):
                    calls.append(route.request.url)
                    if len(calls) == 1:
                        route.fulfill(status=503, json={"detail":"unavailable"})
                    elif len(calls) == 2:
                        route.fulfill(json={"videos":1,"counts":{"ok":0,"missing":1,"invalid":0,"unknown":0},
                            "issues":[{"video_id":"test","title":"Test","status":"missing","reason":"segment_missing"}],"next":"cursor"})
                    else:
                        route.fulfill(json={"videos":1,"counts":{"ok":1,"missing":0,"invalid":0,"unknown":0},"issues":[],"next":None})
                page.route("**/quality-review/integrity?*", health_response)
                page.locator("#health-start").click()
                expect(page.locator("#health-start")).to_be_enabled()
                page.locator("#health-start").click()
                expect(page.locator("#health-issues li")).to_have_count(1)
                expect(page.locator("#health-start")).to_be_disabled()
                assert "after=cursor" in calls[-1]
                page.locator("#health-filter").select_option("invalid")
                expect(page.locator("#health-issues li")).to_have_count(0)
                page.locator("#health-reset").click()
                expect(page.locator("#health-start")).to_be_enabled()
                page.unroute("**/quality-review/integrity?*", health_response)
            if route == "/admin/security":
                with page.expect_response(lambda r: r.url.endswith("/auth/security/sessions") and r.request.method == "GET") as refreshed:
                    page.locator("#security-refresh").click()
                assert refreshed.value.ok
                expect(page.locator("#security-refresh")).to_be_enabled()
            if route in ["/admin/users", "/admin/audit"]:
                rows = page.locator("#users-rows tr" if route.endswith("users") else "#audit-rows tr")
                expect(rows.first).to_be_visible()
                assert rows.first.locator("td").first.get_attribute("data-label")
                if width < 850:
                    assert rows.first.evaluate("row => getComputedStyle(row).display") == "grid"
            if route in ["/admin/storage", "/admin/shares", "/admin/upload", "/admin/settings"]:
                page.screenshot(path=str(shots / (route.rsplit("/",1)[1] + f"-{width}.png")), full_page=True)
        page.add_init_script("""(() => {
            const original = window.fetch.bind(window);
            const gate = new Promise(resolve => { window.releaseEmbedSettings = resolve; });
            window.fetch = async (...args) => {
                const response = await original(...args);
                if (location.hash === '#player' && String(args[0]).endsWith('/admin/embed-settings')) await gate;
                return response;
            };
        })()""")
        page.goto(portal+"/admin/settings#player")
        expect(page.locator("#tab-player")).to_have_class(__import__("re").compile("is-active"))
        page.locator('[data-player-color="#3b82f6"]').click()
        expect(page.locator("#embed-default-color")).to_have_value("#3b82f6")
        page.evaluate("window.releaseEmbedSettings()")
        expect(page.locator("#sticky-save-bar")).to_have_class(__import__("re").compile("is-visible"))
        expect(page.locator("#embed-default-color")).to_have_value("#3b82f6")
        preview = page.locator("#player-preview").bounding_box()
        panel = page.locator(".player-panel:has(#player-preview)").bounding_box()
        assert preview and panel and preview["x"] >= panel["x"] and preview["x"] + preview["width"] <= panel["x"] + panel["width"] + 1
        page.screenshot(path=str(shots / f"player-{width}.png"), full_page=True)
        page.goto(portal+"/admin/settings#banner")
        page.locator("#embed-banner-enabled").check()
        page.locator("#embed-banner-title").fill("Preview")
        expect(page.locator("#banner-preview-title")).to_have_text("Preview")
        expect(page.locator("#banner-preview-message")).to_be_visible()
        assert not errors, errors
        browser.close()
