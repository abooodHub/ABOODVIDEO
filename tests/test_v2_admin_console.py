from pathlib import Path

from app.api.admin_routes import render_admin_template, router


def test_shared_admin_shell_renders_rtl():
    response = render_admin_template(
        "admin_dashboard.html", admin_name="Test Owner", admin_role="Owner"
    )
    html = response.body.decode("utf-8")

    assert response.status_code == 200
    assert '<html lang="ar" dir="rtl">' in html
    assert "/static/js/admin_dashboard.js" in html
    assert "/static/js/admin_shell.js" in html
    assert "Template error" not in html


def test_v2_admin_route_is_registered_with_owner_admin_guard():
    route = next(route for route in router.routes if getattr(route, "path", None) == "/admin/v2")

    assert route.endpoint.__name__ == "admin_v2_page"
    source = Path(route.endpoint.__code__.co_filename).read_text(encoding="utf-8-sig")
    assert "get_optional_admin_user(request, db)" in source
    assert "RedirectResponse(url=\"/admin/login\"" in source
import uuid

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete

from app.api.admin_routes import router
from app.core.database import AsyncSessionLocal
from app.main import create_application
from app.models.setting import SystemSetting
from app.services.encoder_settings import ENCODER_SETTING_KEY
from app.services.quality_settings import SETTING_KEY
from test_admin_auth_and_management import admin_fixture


@pytest.fixture
async def clean_v2_encoder_settings():
    async with AsyncSessionLocal() as db:
        await db.execute(delete(SystemSetting).where(SystemSetting.key.in_([SETTING_KEY, ENCODER_SETTING_KEY])))
        await db.commit()
    yield
    async with AsyncSessionLocal() as db:
        await db.execute(delete(SystemSetting).where(SystemSetting.key.in_([SETTING_KEY, ENCODER_SETTING_KEY])))
        await db.commit()


@pytest.mark.asyncio
async def test_authenticated_v2_console_uses_live_apis_and_persists_management_changes(admin_fixture, clean_v2_encoder_settings):
    app = create_application()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://localhost") as client:
        unauthenticated = await client.get("/admin/v2", follow_redirects=False)
        assert unauthenticated.status_code == 302
        assert unauthenticated.headers["location"] == "/admin/login"

        owner = admin_fixture["owner"]
        login = await client.post("/api/v1/auth/login", json={"username_or_email": owner.username, "password": admin_fixture["owner_pass"]})
        assert login.status_code == 200, login.text
        csrf = login.json()["csrf_token"]
        headers = {"X-CSRF-Token": csrf}

        old_page = await client.get("/admin/v2", follow_redirects=False)
        assert old_page.status_code == 302
        assert old_page.headers["location"] == "/admin"
        page = await client.get("/admin")
        assert page.status_code == 200
        assert "/static/js/admin_dashboard.js" in page.text

        dashboard = await client.get("/api/v1/admin/dashboard")
        library = await client.get("/api/v1/drive/scope?filter=content&limit=50", headers=headers)
        jobs = await client.get("/api/v1/admin/transcodes?tab=active&page=1&limit=10")
        analytics = await client.get("/api/v1/admin/analytics/overview?days=7")
        readiness = await client.get("/api/v2/health/ready")
        assert dashboard.status_code == 200, dashboard.text
        assert library.status_code == 200, library.text
        assert jobs.status_code == 200, jobs.text
        assert analytics.status_code == 200, analytics.text
        assert readiness.status_code == 200, readiness.text
        assert readiness.json()["components"]["database"] == "healthy"
        assert readiness.json()["components"]["redis"] == "healthy"

        folder_name = f"V2 Console {uuid.uuid4().hex[:8]}"
        created = await client.post("/api/v1/drive/folders", json={"name": folder_name}, headers=headers)
        assert created.status_code == 201, created.text
        folder_id = created.json()["folder"]["id"]
        listed = await client.get("/api/v1/drive/scope?filter=content&limit=50", headers=headers)
        assert any(item.get("id") == folder_id for item in listed.json()["items"])
        renamed = f"{folder_name} Renamed"
        rename = await client.patch(f"/api/v1/drive/folders/{folder_id}/rename", json={"name": renamed}, headers=headers)
        assert rename.status_code == 200, rename.text
        trashed = await client.post("/api/v1/drive/trash", json={"items":[{"id":folder_id,"type":"folder"}]}, headers=headers)
        assert trashed.status_code == 200, trashed.text
        restored = await client.post("/api/v1/drive/restore", json={"items":[{"id":folder_id,"type":"folder"}]}, headers=headers)
        assert restored.status_code == 200, restored.text
        trashed_again = await client.post("/api/v1/drive/trash", json={"items":[{"id":folder_id,"type":"folder"}]}, headers=headers)
        assert trashed_again.status_code == 200, trashed_again.text
        removed = await client.post("/api/v1/drive/trash/delete-permanent", json={"items":[{"id":folder_id,"type":"folder"}]}, headers=headers)
        assert removed.status_code == 200, removed.text

        original = await client.get("/api/v1/admin/quality-settings/encoder")
        assert original.status_code == 200, original.text
        profile = {"video_codec":"h265", "acceleration":"cpu", "preset":"veryfast", "video_bitrate_percent":100, "enabled_qualities":["360p"]}
        saved = await client.put("/api/v1/admin/quality-settings/encoder", json=profile, headers=headers)
        assert saved.status_code == 200, saved.text
        persisted = await client.get("/api/v1/admin/quality-settings/encoder")
        assert persisted.json()["video_codec"] == "h265"
        assert persisted.json()["acceleration"] == "cpu"
