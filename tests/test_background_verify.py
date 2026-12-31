def test_background_verification(tmp_path, monkeypatch):
    import threading
    from studio.core import batch_runner as br
    from studio.core.batch_store import BatchStore
    store = BatchStore(tmp_path / "jobs.db")
    runner = br.BatchRunner(store)
    bid = store.create_batch(str(tmp_path))["id"]
    store.update_batch(bid, status="PAUSED")
    (tmp_path / "manifest.json").write_text("{}")
    rows = store.add_episodes(bid, [{"source_path": str(tmp_path / f"{n}.mp4"), "order_index": n,
        "episode_number": n, "state":"READY_TO_UPLOAD"} for n in (1,2)])
    for row in rows:
        store.update_episode(row["id"], work_dir=str(tmp_path))
    monkeypatch.setattr(runner, "inspect_local_package", lambda *a, **k: {"compatible": True})
    monkeypatch.setattr(runner, "_report_local_processing", lambda *a: None)
    release = threading.Event()
    sent = []
    def send(**kw):
        assert kw["defer_verification"]
        sent.append(kw["destination"]["episode_number"])
        return dict(status="SERVER_VERIFYING", session_id=str(sent[-1]), video_id=str(sent[-1]))
    def poll(client, url, headers, session, *args):
        assert release.wait(10)
        if session == "1":
            raise RuntimeError("verification failed")
        return dict(status="READY")
    monkeypatch.setattr(br, "upload_and_verify_package", send)
    monkeypatch.setattr("studio.core.uploader.poll_verification", poll)
    try:
        runner.start_batch_upload(bid, "http://localhost/api/v1", "local-test")
        runner._upload_worker_thread.join(5)
        assert sent == [1,2]
        assert [e["state"] for e in store.get_episodes(bid)] == ["SERVER_VERIFYING"]*2
        workers = list(runner._verifying.values())
        release.set()
        for w in workers:
            w.join(5)
        assert [e["state"] for e in store.get_episodes(bid)] == ["FAILED","READY"]
    finally:
        release.set()
        runner.shutdown()
def test_clear_history_preserves_unuploaded(monkeypatch):
    import asyncio
    from types import SimpleNamespace
    from studio.web.routes import batch_api
    removed = []
    rows = [dict(id=s,state=s) for s in ("READY","PENDING","UPLOADING","SERVER_VERIFYING","READY_TO_UPLOAD","FAILED","SKIPPED")]
    store = SimpleNamespace(list_all_episodes=lambda: rows, delete_episodes=lambda ids,n: removed.extend(ids) or n)
    monkeypatch.setattr(batch_api,"batch_runner",SimpleNamespace(store=store))
    asyncio.run(batch_api.clear_completed_queue_records())
    assert removed == ["READY"]
