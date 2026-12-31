import asyncio
import importlib.util
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.api.v1.admin_storage import backup_export_key
from app.models.user import UserRole
from app.security.api_key import expand_scopes
from app.services.playback_insights import record_insight, insight_totals


def test_backup_export_requires_explicit_active_owner_key():
    def check(scopes, role=UserRole.OWNER, active=True):
        key = SimpleNamespace(scopes=scopes, user=SimpleNamespace(role=role, is_active=active))
        return asyncio.run(backup_export_key(key))
    assert check(["backups:read"]).scopes == ["backups:read"]
    assert "backups:read" not in expand_scopes(["*", "studio:write"])
    for scopes, role, active in ((["*"], UserRole.OWNER, True),
                                 (["backups:read"], UserRole.ADMIN, True),
                                 (["backups:read"], UserRole.OWNER, False)):
        with pytest.raises(HTTPException) as error:
            check(scopes, role, active)
        assert error.value.status_code == 403


def test_release_replaces_only_expected_image():
    path = Path(__file__).resolve().parents[1] / "scripts" / "activate_backend_release.py"
    spec = importlib.util.spec_from_file_location("release_activation", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    source = "services:\n  backend:\n    image: old:1\n  worker:\n    image: worker:1\n"
    assert module.replace_image(source, "old:1", "new:2") == source.replace("old:1", "new:2")
    with pytest.raises(ValueError):
        module.replace_image(source + "    image: old:1\n", "old:1", "new:2")


def test_video_playback_diagnostics_are_scoped():
    class Cache:
        def __init__(self): self.data = {}
        def pipeline(self, **kwargs): return Pipe(self)
    class Pipe:
        def __init__(self, cache): self.cache, self.ops = cache, []
        def hincrby(self, key, field, value): self.ops.append(("inc", key, field, value))
        def expire(self, *args): pass
        def hgetall(self, key): self.ops.append(("get", key))
        async def execute(self):
            result = []
            for op in self.ops:
                if op[0] == "inc":
                    row = self.cache.data.setdefault(op[1], {})
                    row[op[2]] = row.get(op[2], 0) + op[3]
                else:
                    result.append(self.cache.data.get(op[1], {}))
            return result
    async def run():
        cache = Cache()
        await record_insight(cache, "owner", "switch_failed", 500, video_id="one", reason="timeout", quality="720p")
        await record_insight(cache, "owner", "hls_error", video_id="two", reason="fragment")
        one = await insight_totals(cache, "video:one", 1)
        assert one["switch_failures"] == 1 and one["hls_errors"] == 0
        assert one["reasons"]["timeout"] == 1 and one["quality_events"]["720p"]["switch_failed"] == 1
        assert (await insight_totals(cache, "all", 1))["hls_errors"] == 1
    asyncio.run(run())
