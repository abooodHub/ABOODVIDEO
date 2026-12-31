"""Verify unsaved embed settings protection and reset in a browser."""
import os
from pathlib import Path
from urllib.parse import urlsplit

import pytest
from jinja2 import Environment
from shared.i18n import LocalizedLoader, configure_environment, WEB_DIR

pytestmark = pytest.mark.skipif(os.getenv("ABOODVIDEO_RUN_BROWSER_TEST") != "1",
                                reason="Chromium opt-in")
ROOT = Path(__file__).resolve().parents[1]


def test_embed_settings_warn_and_reset():
    playwright = pytest.importorskip("playwright.sync_api")
    env = configure_environment(Environment(
        loader=LocalizedLoader(str(ROOT / "backend/app/templates")), autoescape=True))
    html = env.get_template("admin_settings.html").render(
        page_id="settings", admin_name="Test", admin_role="Owner")
    settings = {"default_color": "#00d2be", "default_watermark": "ABOODVIDEO",
                "default_skip_intro": 85, "default_skip_outro": 12}
    with playwright.sync_playwright() as runner:
        browser = runner.chromium.launch(headless=True)
        page = browser.new_page()

        def route(r):
            path = urlsplit(r.request.url).path
            if path == "/admin/settings":
                r.fulfill(status=200, content_type="text/html", body=html)
            elif path.startswith("/static/"):
                base = WEB_DIR if path.startswith("/static/i18n/") else ROOT / "backend/app/static"
                rel = Path(path).name if base == WEB_DIR else path.removeprefix("/static/")
                file = (base / rel).resolve()
                if not file.is_relative_to(base.resolve()) or not file.is_file():
                    r.fulfill(status=404)
                    return
                mime = {".js": "application/javascript", ".css": "text/css",
                        ".svg": "image/svg+xml"}.get(file.suffix, "application/octet-stream")
                r.fulfill(status=200, content_type=mime, body=file.read_bytes())
            elif path == "/api/v1/admin/embed-settings":
                if r.request.method == "PUT":
                    settings.update(r.request.post_data_json)
                r.fulfill(status=200, json=settings)
            else:
                r.fulfill(status=503, json={})

        page.route("**/*", route)
        page.goto("http://settings.test/admin/settings", wait_until="networkidle")
        page.wait_for_function("document.querySelector('#embed-default-outro').value === '12'")
        warning = """() => {
          const event = new Event('beforeunload', {cancelable:true});
          window.dispatchEvent(event);
          return event.defaultPrevented;
        }"""
        assert not page.evaluate(warning)
        page.locator("#settings-tab-player").click()
        page.locator("#embed-default-outro").fill("20")
        assert page.evaluate(warning)
        page.locator("#btn-reset-settings").click()
        assert page.locator("#embed-default-outro").input_value() == "12"
        assert not page.evaluate(warning)
        browser.close()
