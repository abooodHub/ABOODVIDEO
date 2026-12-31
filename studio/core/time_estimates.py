"""Conservative estimates from measured jobs in the current workspace."""
from statistics import median


def positive(value):
    try:
        number = float(value)
        return number if number > 0 else None
    except (ValueError, TypeError):
        return None


def clock_seconds(value):
    try:
        parts = str(value).split(":")
        if len(parts) != 3:
            return None
        h, m, s = map(float, parts)
        total = h * 3600 + m * 60 + s
        return total if total > 0 and min(h, m, s) >= 0 else None
    except (ValueError, TypeError):
        return None


def estimate_batch(episodes):
    encode_rates, upload_rates = [], []
    for ep in episodes:
        duration = positive(ep.get("duration_seconds"))
        elapsed = positive(ep.get("encoding_elapsed_seconds"))
        if duration and elapsed:
            encode_rates.append(elapsed / duration)
        history = (ep.get("processing_history") or {}).get("upload_attempts") or []
        for attempt in history:
            seconds = positive(attempt.get("upload_duration_seconds"))
            size = positive(ep.get("package_bytes"))
            if attempt.get("success") and seconds and size:
                upload_rates.append(seconds / size)
    encoding_rate = median(encode_rates) if encode_rates else None
    upload_rate = median(upload_rates) if upload_rates else None
    results, unknown, total = {}, 0, 0.0
    for ep in episodes:
        state = ep.get("state")
        remaining = None
        if state in {"READY", "SKIPPED"}:
            remaining = 0.0
        elif state == "ENCODING":
            remaining = clock_seconds(ep.get("eta"))
        elif state == "UPLOADING":
            remaining = clock_seconds(ep.get("upload_eta"))
        elif state == "READY_TO_UPLOAD":
            size = positive(ep.get("package_bytes"))
            if size and upload_rate:
                remaining = size * upload_rate
        elif state in {"PENDING", "READY_TO_ENCODE"}:
            duration = positive(ep.get("duration_seconds"))
            size = positive(ep.get("output_estimate_bytes"))
            if duration and encoding_rate and size and upload_rate:
                remaining = duration * encoding_rate + size * upload_rate
        results[ep["id"]] = round(remaining) if remaining is not None else None
        if remaining is None:
            unknown += 1
        else:
            total += remaining
    return {"episodes": results, "total_seconds": round(total) if not unknown else None,
            "unknown_count": unknown}
