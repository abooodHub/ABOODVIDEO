"""Local maintenance regression tests; all files live in pytest temporary storage."""
import json
import os
import time
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from app.core.config import settings
from app.services import local_backup, restore_recovery, quality_integrity
from app.services.database_backup import decrypt_file


def test_local_snapshot_encrypted_and_pruned(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "STORAGE_BASE_PATH", str(tmp_path))
    monkeypatch.setattr(settings, "STORAGE_MIN_FREE_BYTES", 0)
    monkeypatch.setattr(settings, "LOCAL_BACKUP_KEEP_DAYS", 7)
    monkeypatch.setattr(local_backup, "dump_database", lambda path: path.write_bytes(b"test snapshot"))
    now = datetime.now(timezone.utc)
    old = local_backup.create_snapshot(now - timedelta(days=8))
    unrelated = local_backup.directory() / "keep.dump.enc"
    unrelated.write_bytes(b"keep")
    result = local_backup.create_snapshot(now)
    assert not (local_backup.directory() / old["name"]).exists()
    assert unrelated.exists()
    target = local_backup.directory() / result["name"]
    assert b"test snapshot" not in target.read_bytes()
    output = tmp_path / "decrypted"
    decrypt_file(target, output)
    assert output.read_bytes() == b"test snapshot"


def test_legacy_subtitles_are_checked(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "STORAGE_BASE_PATH", str(tmp_path))
    monkeypatch.setattr(settings, "STORAGE_VIDEOS_PATH", str(tmp_path / "videos"))
    legacy = tmp_path / "subtitles"
    legacy.mkdir()
    source = legacy / "sample.srt"
    source.write_text("subtitle")
    vtt = legacy / "sample.vtt"
    vtt.write_text("WEBVTT\n")
    result = quality_integrity.inspect_subtitle(uuid4(), "subtitles/sample.srt", "subtitles/sample.vtt", "srt", True)
    assert result["status"] == "ok"
    vtt.unlink()
    result = quality_integrity.inspect_subtitle(uuid4(), "subtitles/sample.srt", "subtitles/sample.vtt", "srt", True)
    assert result["status"] == "missing"


def test_expired_restore_sessions_only(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "STORAGE_TEMP_PATH", str(tmp_path))
    root = tmp_path / "quality-restore-sessions"
    root.mkdir()
    old, recent = root / str(uuid4()), root / str(uuid4())
    for folder in (old, recent):
        folder.mkdir()
        (folder / "session.json").write_text(json.dumps({"state": "uploading"}))
        (folder / "archive.zip").write_bytes(b"test")
    stamp = time.time() - 8 * 86400
    for file in old.iterdir():
        os.utime(file, (stamp, stamp))
    restore_recovery.clean_restore_sessions()
    assert not (old / "archive.zip").exists()
    assert (recent / "archive.zip").exists()

def test_browser_zip64_round_trip(tmp_path):
    import subprocess
    import zipfile
    from pathlib import Path
    project = Path(__file__).resolve().parents[1]
    source = (project / "backend/app/static/js/bulk_quality_restore.js").read_text(encoding="utf-8")
    fragment = source[source.index("  function header(size)"):source.index("  const chunkSize=")]
    harness = """
    const fs=require('node:fs');
    async function crc(file) {
      let c=0xffffffff;
      for(const b of new Uint8Array(await file.arrayBuffer())) {
        c^=b; for(let k=0;k<8;k++) c=(c>>>1)^((c&1)?0xedb88320:0);
      }
      return (c^0xffffffff)>>>0;
    }
    """ + fragment + """
    (async()=>{
      const a=new File(['#EXTM3U'], 'index.m3u8'), b=new File(['segment'], 'part.ts');
      fs.writeFileSync(process.argv[1],Buffer.from(await (await zip([a,b],true)).arrayBuffer()));
    })().catch(e=>{console.error(e);process.exit(1)});
    """
    output = tmp_path / "sample.zip"
    subprocess.run(["node", "-e", harness, str(output)], check=True)
    with zipfile.ZipFile(output) as archive:
        assert archive.read("index.m3u8") == b"#EXTM3U"
        assert archive.read("part.ts") == b"segment"
