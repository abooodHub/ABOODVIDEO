"""Linux cgroup v2 I/O counters for the current container and its children."""
from pathlib import Path


def parse_io_stat(text):
    devices = {}
    for line in text.splitlines():
        parts = line.split()
        if not parts or len(parts[0].split(":")) != 2:
            continue
        try:
            fields = dict(item.split("=", 1) for item in parts[1:] if "=" in item)
            read, write = int(fields["rbytes"]), int(fields["wbytes"])
            if min(read, write) >= 0:
                devices[parts[0]] = (read, write)
        except (KeyError, ValueError):
            continue
    return devices or None


def read_io_stat():
    try:
        return parse_io_stat(Path("/sys/fs/cgroup/io.stat").read_text())
    except OSError:
        return None


def io_rates(previous, current, elapsed):
    """Return unknown on first sample, device changes or counter resets."""
    if not previous or not current or elapsed <= 0 or previous.keys() != current.keys():
        return None
    deltas = [(current[k][0] - previous[k][0], current[k][1] - previous[k][1]) for k in current]
    if any(min(pair) < 0 for pair in deltas):
        return None
    return {"read_bytes_per_second": round(sum(p[0] for p in deltas) / elapsed),
            "write_bytes_per_second": round(sum(p[1] for p in deltas) / elapsed)}


class IoSampler:
    def __init__(self):
        self.previous = None
        self.at = None

    def sample(self, now):
        current = read_io_stat()
        rates = io_rates(self.previous, current, now - self.at) if self.at is not None else None
        self.previous, self.at = current, now
        return rates
