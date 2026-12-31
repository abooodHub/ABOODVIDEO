import asyncio
import json
import uuid
import pytest

from app.ops import deploy_preflight


def test_busy_work_blocks_preflight():
    assert deploy_preflight.result_code({"uploads": 0, "processing": 0}) == 0
    assert deploy_preflight.result_code({"uploads": 1, "processing": 0}) == 3
    assert deploy_preflight.result_code({"studio_packages": 1}) == 3


def test_preflight_errors_do_not_report_idle(monkeypatch, capsys):
    async def unavailable():
        raise RuntimeError("private connection details")
    monkeypatch.setattr(deploy_preflight, "active_work", unavailable)
    assert asyncio.run(deploy_preflight.main()) == 2
    output = capsys.readouterr().out
    assert '"unknown"' in output and "private connection details" not in output


def test_restore_sessions_are_included_conservatively(tmp_path):
    for state in ("uploading", "finalizing", "complete"):
        folder = tmp_path / str(uuid.uuid4())
        folder.mkdir()
        (folder / "session.json").write_text(json.dumps({"state": state}))
    assert deploy_preflight.restore_sessions(tmp_path) == 2
    folder = tmp_path / str(uuid.uuid4())
    folder.mkdir()
    (folder / "session.json").write_text("invalid")
    import pytest
    with pytest.raises(ValueError):
        deploy_preflight.restore_sessions(tmp_path)


@pytest.mark.asyncio
async def test_preflight_queries_isolated_database():
    counts = await deploy_preflight.active_work()
    assert set(counts) == {"uploads", "studio_packages", "processing", "quality_restores"}
    assert all(isinstance(value, int) and value >= 0 for value in counts.values())
