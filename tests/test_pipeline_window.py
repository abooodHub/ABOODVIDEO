from types import SimpleNamespace

from studio.core.batch_runner import BatchRunner
from studio.core.batch_store import EpisodeState


def test_pipeline_window_counts_waiting_and_inflight_once():
    rows = [
        {"id": "1", "state": EpisodeState.READY_TO_UPLOAD.value},
        {"id": "2", "state": EpisodeState.UPLOADING.value},
    ]
    runner = object.__new__(BatchRunner)
    runner.store = SimpleNamespace(get_episodes=lambda _: rows)
    runner._active_batch_id = "batch"
    runner.pipeline_window = 2
    assert runner._pipeline_has_room()
    assert runner._pipeline_has_room([{"id": "1"}])
    assert not runner._pipeline_has_room([{"id": "3"}])
    rows[0]["state"] = EpisodeState.UPLOADING.value
    assert runner._pipeline_has_room([{"id": "3"}])


def test_resumed_backlog_drains_before_window_is_enforced():
    runner = object.__new__(BatchRunner)
    runner.pipeline_window = 1
    runner._resumed_backlog = True
    rows = [{"id": str(n), "state": EpisodeState.READY_TO_UPLOAD.value} for n in range(3)]
    assert runner._pipeline_has_room(episodes=rows)
    assert runner._pipeline_has_room(episodes=[])
    assert not runner._resumed_backlog
    assert not runner._pipeline_has_room(episodes=rows)
