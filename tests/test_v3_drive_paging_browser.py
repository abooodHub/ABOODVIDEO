"""Exercise server paging through the actual library controls."""
import os
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest
from jinja2 import Environment
from shared.i18n import LocalizedLoader, configure_environment, WEB_DIR

pytestmark = pytest.mark.skipif(os.getenv("ABOODVIDEO_RUN_BROWSER_TEST") != "1",
                                reason="Chromium opt-in")
ROOT = Path(__file__).resolve().parents[1]


def test_library_next_page_and_scope_search():
    playwright = pytest.importorskip("playwright.sync_api")
    templates = ROOT / "backend/app/templates"
    env = configure_environment(Environment(loader=LocalizedLoader(str(templates)), autoescape=True))
    html = env.get_template("drive.html").render(page_id="content", admin_name="Test", admin_role="Owner")
    requests = []
    items = [{"id":f"00000000-0000-4000-8000-{i:012d}", "type":"video", "name":f"Clip {i:03d}"}
             for i in range(125)]
    with playwright.sync_playwright() as runner:
        browser = runner.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width":1440,"height":900})
        def route(r):
            url = urlsplit(r.request.url)
            path = url.path
            if path == "/admin/videos":
                r.fulfill(status=200, content_type="text/html", body=html)
            elif path.startswith("/static/"):
                base = WEB_DIR if path.startswith("/static/i18n/") else ROOT/"backend/app/static"
                rel = Path(path).name if base == WEB_DIR else path.removeprefix("/static/")
                file = (base/rel).resolve()
                if not file.is_relative_to(base.resolve()) or not file.is_file():
                    r.fulfill(status=404)
                else:
                    mime = {".js":"application/javascript", ".css":"text/css", ".svg":"image/svg+xml"}.get(file.suffix, "application/octet-stream")
                    r.fulfill(status=200, content_type=mime, body=file.read_bytes())
            elif path == "/api/v1/drive/scope":
                query = parse_qs(url.query)
                requests.append(query)
                number = int(query.get("page", ["1"])[0])
                limit = int(query.get("limit", ["100"])[0])
                term = query.get("scope_q", [""])[0]
                filtered = [item for item in items if term in item["name"]]
                r.fulfill(status=200, json={"server_paged":True, "page":number,
                    "pages":max(1,(len(filtered)+limit-1)//limit), "total_items":len(filtered),
                    "items":filtered[(number-1)*limit:number*limit], "breadcrumbs":[]})
            elif path == "/api/v1/drive/tree":
                r.fulfill(status=200, json={"tree":[],"trash_count":0})
            else:
                r.fulfill(status=404)
        page.route("**/*", route)
        page.goto("http://library.test/admin/videos", wait_until="networkidle")
        page.wait_for_function("document.querySelectorAll('.drive-row').length === 100")
        page.locator("#driveNextPage").click()
        page.wait_for_function("document.querySelectorAll('.drive-row').length === 25")
        assert requests[-1]["page"] == ["2"]
        page.locator("#scopeFind").fill("Clip 124")
        page.wait_for_function("document.querySelectorAll('.drive-row').length === 1")
        assert requests[-1]["scope_q"] == ["Clip 124"]
        assert requests[-1]["page"] == ["1"]
        browser.close()
