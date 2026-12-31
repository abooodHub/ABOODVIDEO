"""Read-only host metrics visible to the API container."""
import csv
import io
import shutil
import subprocess
import threading
import time
from pathlib import Path
from app.services.io_counters import IoSampler

_lock = threading.Lock()
_sample_at = 0.0
_sample = {}
_io_sampler = IoSampler()


def parse_io_pressure(text: str) -> dict | None:
    """Read Linux PSI percentages. Missing or malformed sensors stay unknown."""
    result = {}
    for line in text.splitlines():
        parts = line.split()
        if not parts or parts[0] not in ("some", "full"):
            continue
        fields = dict(part.split("=", 1) for part in parts[1:] if "=" in part)
        try:
            values = {key: float(fields[key]) for key in ("avg10", "avg60", "avg300")}
        except (KeyError, ValueError):
            continue
        if all(0 <= value <= 100 for value in values.values()):
            result[parts[0]] = values
    return result or None


def _cpu_ticks():
    values = [int(value) for value in Path("/proc/stat").read_text().splitlines()[0].split()[1:9]]
    return sum(values), values[3] + values[4]


def read_system_telemetry() -> dict:
    """Cache samples briefly and report unavailable sensors explicitly."""
    global _sample_at, _sample
    with _lock:
        if _sample and time.monotonic() - _sample_at < 10:
            return dict(_sample)
        result = {"cpu_percent": None, "memory_percent": None, "gpus": None, "io_pressure": None,
                  "container_io": _io_sampler.sample(time.monotonic())}
        try:
            result["io_pressure"] = parse_io_pressure(Path("/proc/pressure/io").read_text())
        except OSError:
            pass
        try:
            total1, idle1 = _cpu_ticks()
            time.sleep(0.12)
            total2, idle2 = _cpu_ticks()
            if total2 > total1:
                result["cpu_percent"] = round(max(0, min(100, 100 * (1 - (idle2 - idle1) / (total2 - total1)))), 1)
        except (OSError, ValueError, IndexError):
            pass
        try:
            memory = {}
            for line in Path("/proc/meminfo").read_text().splitlines():
                key, value = line.split(":", 1)
                memory[key] = int(value.split()[0])
            if memory.get("MemTotal") and "MemAvailable" in memory:
                result["memory_percent"] = round(100 * (1 - memory["MemAvailable"] / memory["MemTotal"]), 1)
        except (OSError, ValueError, IndexError):
            pass
        executable = shutil.which("nvidia-smi")
        if executable:
            try:
                output = subprocess.run(
                    [executable, "--query-gpu=name,utilization.gpu,memory.used,memory.total",
                     "--format=csv,noheader,nounits"],
                    capture_output=True, text=True, check=True, timeout=2,
                ).stdout
                result["gpus"] = [
                    {"name": row[0].strip(), "utilization_percent": float(row[1]),
                     "memory_used_mb": float(row[2]), "memory_total_mb": float(row[3])}
                    for row in csv.reader(io.StringIO(output)) if len(row) == 4
                ]
            except (OSError, ValueError, subprocess.SubprocessError):
                pass
        _sample, _sample_at = result, time.monotonic()
        return dict(result)
