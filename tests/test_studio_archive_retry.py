import httpx
import pytest

from studio.core import uploader


@pytest.mark.parametrize("accepted", [False, True])
def test_chunk_recovers_lost_response(monkeypatch, accepted):
    monkeypatch.setattr(uploader, "_wait_upload_retry", lambda *args: None)
    offset = 0
    puts = 0

    def handle(request):
        nonlocal offset, puts
        if request.method == "GET":
            return httpx.Response(200, json={"offset": offset})
        puts += 1
        if puts == 1:
            if accepted:
                offset = 3
            raise httpx.ReadTimeout("connection lost", request=request)
        offset = 3
        return httpx.Response(200, json={"offset": offset})

    with httpx.Client(transport=httpx.MockTransport(handle)) as client:
        assert uploader._upload_archive_chunk(client, "https://test/chunk", "https://test/status",
                                              {}, 0, b"abc") == 3
    assert puts == (1 if accepted else 2)


def test_finalize_recovers_lost_response(monkeypatch):
    monkeypatch.setattr(uploader, "_wait_upload_retry", lambda *args: None)

    def handle(request):
        if request.method == "POST":
            raise httpx.ReadTimeout("response lost", request=request)
        return httpx.Response(200, json={"status": "QUEUED_FOR_VERIFICATION"})

    with httpx.Client(transport=httpx.MockTransport(handle)) as client:
        uploader._finalize_archive_with_recovery(client, "https://test/api/v1", "session", {})
