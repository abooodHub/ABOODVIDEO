import threading
import httpx
import pytest
from studio.core.upload_retry import retryable, run_with_retry


class ImmediateEvent:
    def __init__(self):
        self.waits = []
    def is_set(self):
        return False
    def wait(self, delay):
        self.waits.append(delay)
        return False


def test_transient_retry_and_permanent_failure():
    event = ImmediateEvent()
    calls = []
    def operation():
        calls.append(1)
        if len(calls) < 3:
            raise httpx.ReadTimeout("timeout")
        return "READY"
    assert run_with_retry(operation, event) == "READY"
    assert event.waits == [2, 4]
    assert retryable(RuntimeError("فشل رفع (503)"))
    assert not retryable(ValueError("invalid manifest"))
    with pytest.raises(ValueError):
        run_with_retry(lambda: (_ for _ in ()).throw(ValueError("invalid manifest")), event)


def test_cancel_prevents_upload():
    event = threading.Event()
    event.set()
    with pytest.raises(RuntimeError):
        run_with_retry(lambda: pytest.fail("unexpected upload"), event)
