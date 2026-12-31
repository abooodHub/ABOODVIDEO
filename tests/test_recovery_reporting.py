"""Recovery records preserve the prior state without starting work."""
from studio.core.batch_runner import BatchRunner
from studio.core.batch_store import BatchStore, EpisodeState


def test_recovered_encode_records_previous_progress(tmp_path):
    store = BatchStore(tmp_path / "recovery.db")
    batch = store.create_batch(str(tmp_path / "Season"))
    episode = store.add_episodes(batch["id"], [{
        "source_path": str(tmp_path / "source.mkv"), "filename": "source.mkv",
        "order_index": 1, "state": EpisodeState.ENCODING.value,
        "progress": 42, "current_quality": "1080p",
        "settings_json": {"series_name": "Example"},
    }])[0]
    store.update_batch(batch["id"], status="PAUSED")
    runner = BatchRunner(store=store)
    recovered = store.get_episode(episode["id"])
    assert recovered["state"] == EpisodeState.PENDING.value
    assert recovered["settings"]["series_name"] == "Example"
    assert recovered["settings"]["last_recovery"]["action"] == "restart_encode"
    assert recovered["settings"]["last_recovery"]["previous_progress"] == 42
    assert not runner._work_authorized
