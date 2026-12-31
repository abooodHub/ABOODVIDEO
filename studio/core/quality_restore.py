"""Local HLS quality restoration with deterministic archives and resumable transfer."""
import hashlib
import json
import re
import threading
import time
import zipfile
from pathlib import Path

import httpx
from studio.config import TEMP_DIR, USER_DATA_DIR, load_studio_config
from studio.core.uploader import clean_server_url, _upload_archive_chunk
from studio.core import quality_restore_checkpoint as checkpoint

QUALITIES = {"360p", "480p", "720p", "1080p", "1440p", "2160p"}
SEGMENT = re.compile(r"[A-Za-z0-9_-][A-Za-z0-9_.-]*\.ts")
MAX_BYTES = 8 * 1024**3
CHUNK = 16 * 1024**2
CHECKPOINT = USER_DATA_DIR / "quality-restore-checkpoint.json"


def connection():
    cfg = load_studio_config()
    base = clean_server_url(cfg.get("server_url") or "")
    key = cfg.get("api_key") or ""
    if not key:
        raise ValueError("احفظ مفتاح Studio في إعدادات الاتصال أولًا")
    headers = {"Authorization": "Bearer " + key}
    if cfg.get("server_host_header"):
        headers["Host"] = cfg["server_host_header"]
    return base + "/studio/quality-restore", headers


def catalog(name=None):
    base, headers = connection()
    with httpx.Client(timeout=30) as client:
        response = client.get(base + "/catalog", headers=headers, params={"name": name} if name else {})
        if response.status_code != 200:
            raise ValueError(f"تعذر تحميل قائمة المنصة ({response.status_code})")
        return response.json()


def scan(root):
    root = Path(root).resolve(strict=True)
    groups = {}
    for index in root.rglob("index.m3u8"):
        if index.parent.name not in QUALITIES or index.is_symlink() or not index.resolve().is_relative_to(root):
            continue
        if len(groups) >= 5000 or index.stat().st_size > 1024**2:
            continue
        lines = [s.strip() for s in index.read_text(encoding="utf-8-sig").splitlines() if s.strip()]
        names = [s for s in lines if not s.startswith("#")]
        if (not lines or lines[0] != "#EXTM3U" or lines[-1] != "#EXT-X-ENDLIST" or not names
                or len(names) != len(set(names)) or any(not SEGMENT.fullmatch(n) for n in names)
                or any(s.startswith("#EXT-X-KEY:") for s in lines)):
            continue
        files = [index] + [index.parent / n for n in names]
        if any(not p.is_file() or p.is_symlink() or not p.resolve().is_relative_to(root) for p in files):
            continue
        relative = str(index.parent.parent.relative_to(root))
        groups.setdefault(relative, {})[index.parent.name] = files
    return groups


def make_archive(files, destination):
    # Stable timestamps and ordering keep the digest identical after a restart.
    with zipfile.ZipFile(destination, "w", compression=zipfile.ZIP_STORED, allowZip64=True) as archive:
        for path in files:
            info = zipfile.ZipInfo(path.name, date_time=(1980, 1, 1, 0, 0, 0))
            with path.open("rb") as src, archive.open(info, "w", force_zip64=True) as dst:
                for block in iter(lambda: src.read(1024**2), b""):
                    dst.write(block)
    size = destination.stat().st_size
    if size > MAX_BYTES:
        raise ValueError("حجم الجودة يتجاوز 8 GiB")
    h = hashlib.sha256()
    with destination.open("rb") as stream:
        for block in iter(lambda: stream.read(1024**2), b""):
            h.update(block)
    return size, h.hexdigest()


def finalize_restore(client, url, headers, cancel):
    """Recover a lost finalize acknowledgement without uploading the archive again."""
    for attempt in range(8):
        if cancel.is_set():
            return False
        try:
            result = client.post(url + "/finalize", headers=headers)
            if result.status_code == 200 and result.json().get("restored"):
                return True
            if result.status_code not in (408, 409, 429, 500, 502, 503, 504, 520, 522, 524):
                raise ValueError(f"تعذر اعتماد الجودة ({result.status_code})")
        except httpx.TransportError:
            pass
        try:
            status = client.get(url, headers=headers)
            if status.status_code == 200 and status.json().get("state") == "complete":
                return True
        except httpx.TransportError:
            pass
        if cancel.wait(min(15, 2 ** attempt)):
            return False
    raise ValueError("تعذر تأكيد الاعتماد. أعد المحاولة للتحقق من حالة الاستعادة.")


class RestoreRunner:
    def __init__(self):
        self.lock = threading.Lock()
        self.cancel = threading.Event()
        self.state = {"status": "idle", "completed": 0, "total": 0}
        try:
            saved = json.loads(CHECKPOINT.read_text(encoding="utf-8")) if CHECKPOINT.stat().st_size <= 64 * 1024 * 1024 else {}
            if (saved.get("state") in ("running", "paused", "failed")
                    and 0 <= saved.get("completed", 0) < len(saved.get("tasks", []))):
                self.state = {"status": "interrupted", "completed": saved.get("completed", 0),
                              "total": len(saved.get("tasks", [])), "can_resume": True}
        except (OSError, ValueError, TypeError, AttributeError):
            pass

    def snapshot(self):
        with self.lock:
            return dict(self.state)

    def update(self, **values):
        with self.lock:
            self.state.update(values)

    def start(self, tasks):
        with self.lock:
            if self.state["status"] == "running":
                raise ValueError("توجد استعادة جارية")
            base, headers = connection()
            self.saved = checkpoint.create(tasks, [base, headers.get("Host", "")])
            checkpoint.save(CHECKPOINT, self.saved)
            self.cancel.clear()
            self.state = {"status": "running", "completed": 0, "total": len(tasks), "stage": "prepare"}
        threading.Thread(target=self.run, args=(tasks,), daemon=True, name="QualityRestore").start()

    def resume(self):
        base, headers = connection()
        tasks = checkpoint.load_remaining(CHECKPOINT, [base, headers.get("Host", "")], QUALITIES)
        self.start(tasks)

    def run(self, tasks):
        import tempfile
        try:
            base, headers = connection()
            if self.saved["server"] != [base, headers.get("Host", "")]:
                raise ValueError("تغير خادم الاستعادة. أعد مراجعة إعدادات الاتصال.")
            started = time.monotonic()
            sent = 0
            total_bytes = sum(p.stat().st_size for _, _, files in tasks for p in files)
            accounted = 0
            with httpx.Client(timeout=httpx.Timeout(7200, connect=20)) as client:
                for number, (video_id, quality, files) in enumerate(tasks):
                    if self.cancel.is_set():
                        break
                    if [checkpoint.signature(p) for p in files] != self.saved["tasks"][number]["files"]:
                        raise ValueError("تغيرت ملفات الاستعادة المحلية. أعد مراجعة المجلد.")
                    self.update(stage="prepare", video_id=video_id, quality=quality, fraction=0)
                    with tempfile.TemporaryDirectory(prefix="quality-restore-", dir=TEMP_DIR) as tmp:
                        archive = Path(tmp) / "quality.zip"
                        size, sha = make_archive(files, archive)
                        response = client.post(base + "/init", headers=headers,
                            json={"video_id": video_id, "quality": quality, "size": size, "sha256": sha})
                        if response.status_code != 200:
                            raise ValueError(f"تعذر بدء الاستعادة ({response.status_code})")
                        session = response.json()
                        sid, offset = session["session_id"], int(session["offset"])
                        if not 0 <= offset <= size:
                            raise ValueError("موضع الاستئناف غير صالح")
                        if session["state"] != "complete":
                            accounted += offset
                            status_url = base + "/" + sid
                            with archive.open("rb") as stream:
                                stream.seek(offset)
                                while offset < size and not self.cancel.is_set():
                                    block = stream.read(min(CHUNK, size - offset))
                                    offset = _upload_archive_chunk(client, status_url + "/chunk?offset_bytes=" + str(offset),
                                        status_url, headers, offset, block, self.cancel)
                                    sent += len(block)
                                    speed = sent / max(0.1, time.monotonic() - started)
                                    accounted += len(block)
                                    self.update(stage="upload", fraction=offset / size, bytes_per_second=speed,
                                                remaining_seconds=max(0, total_bytes - accounted) / max(1, speed))
                            if self.cancel.is_set():
                                break
                            self.update(stage="verify", fraction=1)
                            if not finalize_restore(client, status_url, headers, self.cancel):
                                break
                        else:
                            accounted += size
                    self.update(completed=number + 1)
                    self.saved["completed"] = number + 1
                    checkpoint.save(CHECKPOINT, self.saved)
            self.saved["state"] = "paused" if self.cancel.is_set() else "complete"
            checkpoint.save(CHECKPOINT, self.saved)
            self.update(status="paused" if self.cancel.is_set() else "complete", stage="done",
                        can_resume=self.cancel.is_set() and self.saved["completed"] < len(self.saved["tasks"]))
        except Exception as exc:
            # Do not include URLs, credentials, or remote response bodies in the UI.
            if hasattr(self, "saved"):
                self.saved["state"] = "paused" if self.cancel.is_set() else "failed"
                try:
                    checkpoint.save(CHECKPOINT, self.saved)
                except OSError:
                    pass
            self.update(status="paused" if self.cancel.is_set() else "failed",
                        can_resume=bool(hasattr(self, "saved") and self.saved["completed"] < len(self.saved["tasks"])),
                        error=str(exc) if isinstance(exc, ValueError)
                        else "انقطع الاتصال أو تعذر تجهيز الملفات. أعد المحاولة لاستئناف الرفع.")


runner = RestoreRunner()
