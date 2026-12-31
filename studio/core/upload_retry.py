"""Bounded retries for resumable Studio uploads."""
import httpx


class TemporaryUploadError(RuntimeError):
    """An interrupted transfer can be resumed with the existing session."""


def retryable(error):
    current, seen = error, set()
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        if isinstance(current, (TemporaryUploadError, httpx.TransportError, TimeoutError)):
            return True
        current = current.__cause__ or current.__context__
    message = str(error).lower()
    import re
    return bool(re.search(r"(?:http |\(|status[ =]+)(408|429|500|502|503|504|520|522|524)\b", message))


def run_with_retry(operation, cancel_event, on_retry=None, attempts=3):
    for attempt in range(attempts):
        if cancel_event.is_set():
            raise RuntimeError("تم إلغاء الرفع.")
        try:
            return operation()
        except Exception as error:
            if cancel_event.is_set() or attempt + 1 == attempts or not retryable(error):
                raise
            delay = min(15, 2 ** (attempt + 1))
            if on_retry:
                on_retry(attempt + 1, delay)
            if cancel_event.wait(delay):
                raise RuntimeError("تم إلغاء الرفع.") from error
