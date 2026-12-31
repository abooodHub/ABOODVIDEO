"""Local checkpoint for an explicitly confirmed quality-restore batch."""
import json
import os
from pathlib import Path
import tempfile


def signature(path):
    path = Path(path)
    if path.is_symlink() or not path.is_file() or not path.is_absolute():
        raise ValueError("ملف استعادة محلي غير متاح")
    stat = path.stat()
    return [str(path), stat.st_size, stat.st_mtime_ns]


def create(tasks, server):
    return {"version": 1, "server": server, "state": "running", "completed": 0,
            "tasks": [{"video": str(video), "quality": quality,
                       "files": [signature(p) for p in files]} for video, quality, files in tasks]}


def save(path, data):
    path = Path(path)
    fd, tmp = tempfile.mkstemp(prefix=".restore-checkpoint-", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(data, stream, ensure_ascii=False)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def load_remaining(path, server, qualities):
    path = Path(path)
    if not path.is_file() or path.stat().st_size > 64 * 1024 * 1024:
        raise ValueError("لا توجد دفعة استعادة محفوظة")
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("version") != 1 or data.get("server") != server or data.get("state") == "complete":
        raise ValueError("دفعة الاستعادة لا تطابق الخادم الحالي أو انتهت بالفعل")
    tasks, completed = data.get("tasks"), data.get("completed")
    if not isinstance(tasks, list) or not isinstance(completed, int) or not 0 <= completed < len(tasks):
        raise ValueError("بيانات دفعة الاستعادة غير صالحة")
    result = []
    for task in tasks[completed:]:
        if task["quality"] not in qualities or not task["files"]:
            raise ValueError("بيانات الجودة غير صالحة")
        files = []
        for saved in task["files"]:
            file = Path(saved[0])
            if signature(file) != saved:
                raise ValueError("تغيرت ملفات الاستعادة المحلية. أعد اختيار المجلد ومراجعة المطابقة.")
            files.append(file)
        result.append((task["video"], task["quality"], files))
    return result
