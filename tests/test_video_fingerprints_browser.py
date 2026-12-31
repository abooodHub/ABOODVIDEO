"""Exercise the duplicate review dialog with isolated API responses."""
import os
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest
from jinja2 import Environment
from shared.i18n import LocalizedLoader, configure_environment, WEB_DIR

pytestmark = pytest.mark.skipif(os.getenv("ABOODVIDEO_RUN_BROWSER_TEST") != "1",
                                reason="Chromium opt-in")
ROOT = Path(__file__).resolve().parents[1]


def test_duplicate_review_paging_and_safe_titles():
    playwright = pytest.importorskip("playwright.sync_api")
    env = configure_environment(Environment(
        loader=LocalizedLoader(str(ROOT / "backend/app/templates")), autoescape=True))
    html = env.get_template("drive.html").render(page_id="content", admin_name="Test", admin_role="Owner")
    with playwright.sync_playwright() as runner:
        browser = runner.chromium.launch(headless=True)
        page = browser.new_page()
        def route(r):
            url = urlsplit(r.request.url)
            path = url.path
            if path == "/admin/videos":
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
            elif path == "/api/v1/drive/duplicates":
                number = int(parse_qs(url.query)["page"][0])
                r.fulfill(status=200, json={"total": 11, "unindexed": 2, "items": [
                    {"kind": "file_sha256", "count": 2, "videos": [
                        {"id": str(number), "title": "<img src=x onerror=alert(1)>"},
                        {"id": "other", "title": "Other"}]}]})
            elif path == "/api/v1/drive/tree":
                r.fulfill(status=200, json={"tree": [], "trash_count": 0})
            elif path == "/api/v1/drive/scope":
                r.fulfill(status=200, json={"items": [], "breadcrumbs": [], "total_items": 0})
            else:
                r.fulfill(status=404)
        page.route("**/*", route)
        page.goto("http://duplicates.test/admin/videos", wait_until="networkidle")
        page.locator("#openDuplicateReview").click()
        assert page.locator("#duplicateReview").is_visible()
        page.wait_for_function("document.querySelector('#duplicatePage').textContent === '1 / 2'")
        assert page.locator("#duplicateReviewResults img").count() == 0
        assert "<img src=x onerror=alert(1)>" in page.locator("#duplicateReviewResults").inner_text()
        page.locator("#duplicateNext").click()
        page.wait_for_function("document.querySelector('#duplicatePage').textContent === '2 / 2'")
        assert page.locator("#duplicateNext").is_disabled()
        page.locator("#closeDuplicateReview").click()
        assert not page.locator("#duplicateReview").is_visible()
        browser.close()
