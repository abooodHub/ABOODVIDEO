"""Exercise simultaneous conversion and upload with isolated storage and fake workers."""
import threading
import time

import pytest

from studio.core.batch_runner import BatchRunner
from studio.core.batch_store import BatchStore


@pytest.mark.parametrize("concurrency", [1, 2])
def test_promote_running_conversion_with_manual_upload(tmp_path, monkeypatch, concurrency):
    monkeypatch.setenv("ENVIRONMENT", "test")
    store = BatchStore(tmp_path / "jobs.db")
    runner = BatchRunner(store)
    batch = store.create_batch(str(tmp_path))
    bid = batch["id"]
    episodes = store.add_episodes(bid, [
        {"source_path": str(tmp_path / "1.mkv"), "order_index": 1, "state": "READY_TO_UPLOAD"},
        {"source_path": str(tmp_path / "2.mkv"), "order_index": 2, "state": "PENDING"},
    ])
    store.update_batch(bid, status="PAUSED")
    runner._active_batch_id = bid
    monkeypatch.setattr(runner, "_configure_execution", lambda: None)
    runner._execution_config["cpu_concurrent_jobs"] = concurrency
    monkeypatch.setattr(runner, "_resource_kind", lambda ep: "cpu")
    encoding, uploading = threading.Event(), threading.Event()
    release_encode, release_upload = threading.Event(), threading.Event()
    uploads = []

    def encode(ep):
        store.update_episode(ep["id"], state="ENCODING")
        encoding.set()
        assert release_encode.wait(10)
        store.update_episode(ep["id"], state="READY_TO_UPLOAD")
        return True

    def upload(ep_id, **kwargs):
        uploads.append(ep_id)
        store.update_episode(ep_id, state="UPLOADING")
        if ep_id == episodes[0]["id"]:
            uploading.set()
            assert release_upload.wait(10)
        store.update_episode(ep_id, state="READY")
        store.clear_upload_intent(ep_id)

    monkeypatch.setattr(runner, "_process_single_episode", encode)
    monkeypatch.setattr(runner, "upload_episode_with_retry", upload)
    try:
        assert runner.start_batch_upload(batch_id=bid)["status"] == "STARTED"
        assert uploading.wait(5)
        runner.start_batch(bid)
        assert encoding.wait(5)
        assert runner.start_automatic_pipeline(bid)["status"] == "STARTED"
        assert runner.start_automatic_pipeline(bid)["status"] == "ALREADY_RUNNING"
        assert runner.is_running and runner.is_uploading
        release_encode.set()
        release_upload.set()
        deadline = time.monotonic() + 10
        while (runner.is_running or runner.is_uploading) and time.monotonic() < deadline:
            time.sleep(.05)
        assert not runner.is_running and not runner.is_uploading
        assert uploads == [ep["id"] for ep in episodes]
        assert [ep["state"] for ep in store.get_episodes(bid)] == ["READY", "READY"]
        assert store.get_batch(bid)["status"] == "COMPLETED"
    finally:
        release_encode.set()
        release_upload.set()
        runner.shutdown()

@pytest.mark.parametrize("slots", [1, 2])
def test_backlog_does_not_block_conversion(tmp_path, monkeypatch, slots):
    store = BatchStore(tmp_path / "jobs.db")
    runner = BatchRunner(store)
    bid = store.create_batch(str(tmp_path))["id"]
    rows = store.add_episodes(bid, [
        dict(source_path=str(tmp_path / f"{n}.mp4"), order_index=n, episode_number=n,
             state="READY_TO_UPLOAD" if n <= 90 else "PENDING") for n in range(1,94)])
    store.update_batch(bid, status="PAUSED")
    runner._active_batch_id = bid
    monkeypatch.setattr(runner, "_configure_execution", lambda: None)
    runner._execution_config["gpu_concurrent_jobs"] = slots
    monkeypatch.setattr(runner, "_resource_kind", lambda ep: "gpu")
    monkeypatch.setattr(runner, "check_disk_space_guard", lambda ep: (True, ""))
    release = threading.Event()
    sent = []
    def upload(eid, **kw):
        sent.append(eid)
        release.wait(15)
        store.update_episode(eid, state="READY")
    def encode(ep):
        store.update_episode(ep["id"], state="READY_TO_UPLOAD")
        return True
    monkeypatch.setattr(runner, "upload_episode_with_retry", upload)
    monkeypatch.setattr(runner, "_process_single_episode", encode)
    try:
        runner.start_automatic_pipeline(bid)
        runner._worker_thread.join(8)
        assert not runner.is_running
        assert sent == [rows[0]["id"]]
        assert all(e["state"]=="READY_TO_UPLOAD" for e in store.get_episodes(bid)[90:])
    finally:
        release.set()
        runner.shutdown()
