import httpx
import pytest

from studio.core.uploader import _retry_after_seconds, _wait_upload_retry, _upload_archive_chunk
from studio.core.upload_retry import TemporaryUploadError


class RecordingEvent:
    def __init__(self):
        self.delay = None

    def wait(self, delay):
        self.delay = delay
        return False


def test_retry_after_respects_server_delay():
    response = httpx.Response(429, headers={"Retry-After": "30"})
    event = RecordingEvent()
    _wait_upload_retry(1, event, _retry_after_seconds(response))
    assert event.delay == 30


def test_invalid_or_long_retry_after():
    assert _retry_after_seconds(httpx.Response(429, headers={"Retry-After": "invalid"})) is None
    with pytest.raises(TemporaryUploadError):
        _wait_upload_retry(0, RecordingEvent(), 300)


def test_unknown_acknowledgement_never_resends(monkeypatch):
    monkeypatch.setattr("studio.core.uploader._wait_upload_retry", lambda *args: None)
    methods = []
    def handle(request):
        methods.append(request.method)
        raise httpx.ReadTimeout("offline", request=request)
    with httpx.Client(transport=httpx.MockTransport(handle)) as client:
        with pytest.raises(TemporaryUploadError):
            _upload_archive_chunk(client, "http://local.test/chunk", "http://local.test/status", {}, 0, b"data")
    assert methods == ["PUT"] + ["GET"] * 6
