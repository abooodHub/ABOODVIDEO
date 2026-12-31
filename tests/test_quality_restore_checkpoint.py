from studio.core import quality_restore_checkpoint as checkpoint
import pytest


def test_checkpoint_resumes_only_remaining_unchanged_files(tmp_path):
    first, second = tmp_path / "first.ts", tmp_path / "second.ts"
    first.write_bytes(b"one")
    second.write_bytes(b"two")
    data = checkpoint.create([("v1", "720p", [first]), ("v2", "1080p", [second])], ["server", ""])
    data["completed"] = 1
    path = tmp_path / "checkpoint.json"
    checkpoint.save(path, data)
    assert checkpoint.load_remaining(path, ["server", ""], {"1080p"}) == [("v2", "1080p", [second])]
    with pytest.raises(ValueError):
        checkpoint.load_remaining(path, ["other", ""], {"1080p"})
    second.write_bytes(b"changed")
    with pytest.raises(ValueError, match="تغيرت"):
        checkpoint.load_remaining(path, ["server", ""], {"1080p"})
