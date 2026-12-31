import secrets
import uuid

import pytest
from app.core.database import SyncSessionLocal
from app.models.user import User, UserRole
from app.security.hashing import hash_password
from test_admin_actions_isolated import portal


@pytest.mark.parametrize("width", [1440, 390])
def test_viewer_protection_setting(portal, width):
    from playwright.sync_api import sync_playwright, expect
    name, password = "qa" + uuid.uuid4().hex[:12], secrets.token_urlsafe(24)
    with SyncSessionLocal() as db:
        db.add(User(id=uuid.uuid4(), username=name, email=name+"@example.invalid",
                    hashed_password=hash_password(password), role=UserRole.OWNER, is_active=True))
        db.commit()
    with sync_playwright() as p:
        browser = p.chromium.launch()
        ctx = browser.new_context(viewport={"width": width, "height": 900})
        ctx.route("**/*", lambda route: route.continue_() if route.request.url.startswith(portal+"/") else route.abort())
        assert ctx.request.post(portal+"/api/v1/auth/login",
                                data={"username_or_email": name, "password": password}).ok
        page = ctx.new_page()
        page.goto(portal+"/admin/settings#protection")
        control = page.locator('[name="segment_pacing"]')
        expect(control).to_be_visible()
        expect(control).to_be_checked()
        for checked in (False, True):
            control.set_checked(checked)
            with page.expect_response(lambda r: r.url.endswith("/admin/viewer-protection") and r.request.method == "PUT") as result:
                page.locator("#viewer-policy button").click()
            assert result.value.ok
            expect(page.locator("#viewer-policy-status")).to_contain_text("تم حفظ")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
        browser.close()
