import httpx
import pytest

from studio.core import uploader


@pytest.mark.parametrize(("address", "expected"), [
    ("https://stream.example.test/", "https://stream.example.test/api/v1"),
    ("https://stream.example.test/api/v1/", "https://stream.example.test/api/v1"),
    ("http://localhost:8000/api", "http://localhost:8000/api/v1"),
    ("https://example.test/proxy/api/v1", "https://example.test/proxy/api/v1"),
])
def test_normalize_server_url(address, expected):
    assert uploader.clean_server_url(address) == expected


def test_connection_uses_api_base(monkeypatch):
    original_client = httpx.Client
    seen = []

    def handle(request):
        seen.append(str(request.url))
        return httpx.Response(200, json={"scopes": ["packages:create", "packages:write", "packages:publish"]})

    monkeypatch.setattr(uploader.httpx, "Client", lambda **kwargs: original_client(
        transport=httpx.MockTransport(handle), **kwargs))
    assert uploader.test_connection("https://example.test", "test", True)["ok"]
    assert seen == ["https://example.test/api/v1/studio/packages/verify"]


def test_invalid_url_is_reported():
    assert uploader.test_connection("", "test")["server_status"] == "invalid_url"
