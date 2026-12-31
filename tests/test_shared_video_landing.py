from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from starlette.requests import Request

from app.api import viewer_routes
from app.services.drive_service import DriveService


def request():
    return Request({"type": "http", "method": "GET", "path": "/preview/share/test",
                    "headers": [], "query_string": b"", "scheme": "https",
                    "server": ("localhost", 443)})


@pytest.mark.asyncio
async def test_video_share_opens_scoped_watch(monkeypatch):
    share = SimpleNamespace(token="test")
    monkeypatch.setattr(DriveService, "get_share_by_token", AsyncMock(return_value=share))
    monkeypatch.setattr(viewer_routes, "has_share_access", AsyncMock(return_value=True))
    monkeypatch.setattr(DriveService, "get_shared_scope_contents",
                        AsyncMock(return_value={"target_type": "video", "items": [{"id": "video-id"}]}))
    response = await viewer_routes.shared_anonymous_view_page("test", request(), None, None)
    assert response.status_code == 303
    assert response.headers["location"] == "/preview/share/test/watch/video-id"
    assert response.headers["cache-control"] == "no-store"


@pytest.mark.asyncio
async def test_locked_share_does_not_redirect(monkeypatch):
    monkeypatch.setattr(DriveService, "get_share_by_token", AsyncMock(return_value=SimpleNamespace(token="test")))
    monkeypatch.setattr(viewer_routes, "has_share_access", AsyncMock(return_value=False))
    contents = AsyncMock()
    monkeypatch.setattr(DriveService, "get_shared_scope_contents", contents)
    monkeypatch.setattr(viewer_routes, "render_viewer_template", lambda name, **kw: name)
    assert await viewer_routes.shared_anonymous_view_page("test", request(), None, None) == "share_unlock.html"
    contents.assert_not_awaited()
