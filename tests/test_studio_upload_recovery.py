"""Offline coverage for upload recovery and preflight."""
from pathlib import Path
import threading
import pytest

from studio.core.batch_store import BatchStore
from studio.core.batch_runner import BatchRunner
from studio.core.import_discovery import discover_import
from studio.core.subtitle_validation import validate_subtitles
from studio.core.time_estimates import estimate_batch


def test_exact_duplicate_requires_review(tmp_path):
    root = tmp_path / "Series" / "Season 01"
    root.mkdir(parents=True)
    (root / "S01E01.mp4").write_bytes(b"identical")
    (root / "S01E02.mp4").write_bytes(b"identical")
    (root / "S01E03.mp4").write_bytes(b"different")
    result = discover_import(root.parent, "series")
    assert result["duplicate_count"] == 2
    assert [bool(e["issues"]) for e in result["episodes"]] == [True, True, False]


def test_subtitle_validation(tmp_path):
    path = tmp_path / "ar.ass"
    path.write_text("[Events]\nDialogue: 0,0:00:01.00,0:00:02.00,Default,,0,0,0,,مرحبا", encoding="utf8")
    validate_subtitles(tmp_path, [{"path": "ar.ass", "format": "ass"}])
    path.write_text("[Events]\n", encoding="utf8")
    with pytest.raises(ValueError):
        validate_subtitles(tmp_path, [{"path": "ar.ass", "format": "ass"}])
    with pytest.raises(ValueError):
        validate_subtitles(tmp_path, [{"path": "../ar.ass", "format": "ass"}])


def test_estimates_do_not_invent_missing_measurements():
    result = estimate_batch([{"id": "a", "state": "ENCODING", "eta": "00:02:30"},
                             {"id": "b", "state": "PENDING"}])
    assert result["episodes"]["a"] == 150
    assert result["total_seconds"] is None
    assert result["unknown_count"] == 1
    assert estimate_batch([{"id": "a", "state": "READY"}])["total_seconds"] == 0


def test_only_authorized_uploads_resume(tmp_path, monkeypatch):
    store = BatchStore(tmp_path / "jobs.db")
    batch = store.create_batch(str(tmp_path))
    episodes = store.add_episodes(batch["id"], [
        {"source_path": str(tmp_path / "1.mp4"), "order_index": 1, "state": "READY_TO_UPLOAD"},
        {"source_path": str(tmp_path / "2.mp4"), "order_index": 2, "state": "READY_TO_UPLOAD"}])
    store.mark_upload_intent(episodes[0]["id"])
    runner = BatchRunner(store)
    calls = []
    def upload(episode_id):
        calls.append(episode_id)
        store.update_episode(episode_id, state="READY")
        store.clear_upload_intent(episode_id)
    monkeypatch.setattr(runner, "upload_episode", upload)
    runner.resume_interrupted_uploads()
    runner._recovery_thread.join(timeout=5)
    assert calls == [episodes[0]["id"]]
    assert store.upload_intents() == []
    assert store.get_episode(episodes[1]["id"])["state"] == "READY_TO_UPLOAD"
    runner.shutdown()
