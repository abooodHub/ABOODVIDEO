"""Exercise release failure handling without Docker or production files."""
import importlib.util
import json
from pathlib import Path

import pytest

path = Path(__file__).resolve().parents[1] / "scripts/activate_backend_release.py"
spec = importlib.util.spec_from_file_location("activate_backend_release", path)
release = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release)


def test_failed_activation_restores_and_checks_previous_image(tmp_path, monkeypatch):
    compose_file = tmp_path / "compose.yml"
    compose_file.write_text("old")
    calls = []
    monkeypatch.setattr(release, "atomic_write", lambda p, text: p.write_text(text))
    def compose(*args):
        calls.append((compose_file.read_text(), args))
        return "container" if args[0] == "ps" else ""
    def command(args):
        return "healthy" if compose_file.read_text() == "old" else "unhealthy"
    monkeypatch.setattr(release, "command", command)
    monkeypatch.setattr(release.time, "sleep", lambda _: None)
    with pytest.raises(RuntimeError, match="health check"):
        release.activate_with_rollback(compose_file, tmp_path, compose, "old", "new", "new", "old")
    assert compose_file.read_text() == "old"
    assert json.loads((tmp_path / "status.json").read_text())["state"] == "rolled_back"
    assert ("old", ("ps", "-q", "backend")) in calls


def test_failed_rollback_is_reported(tmp_path, monkeypatch):
    compose_file = tmp_path / "compose.yml"
    compose_file.write_text("old")
    monkeypatch.setattr(release, "atomic_write", lambda p, text: p.write_text(text))
    monkeypatch.setattr(release, "wait_healthy", lambda _: (_ for _ in ()).throw(RuntimeError("unhealthy")))
    with pytest.raises(RuntimeError):
        release.activate_with_rollback(compose_file, tmp_path, lambda *args: "", "old", "new", "new", "old")
    assert json.loads((tmp_path / "status.json").read_text())["state"] == "rollback_failed"
