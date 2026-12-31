import hashlib
import uuid
import zipfile
import json

from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.core.config import settings
from app.models.video import VideoRendition
from app.services.direct_import import inspect_hls, hls_video_codec


def make_hls_files():
    return {
        "master.m3u8": (
            '#EXTM3U\n'
            '#EXT-X-STREAM-INF:BANDWIDTH=2000000,RESOLUTION=3840x2160,CODECS="hvc1.2.4.L150.B0,mp4a.40.2"\n'
            'high.m3u8\n'
            '#EXT-X-STREAM-INF:BANDWIDTH=1000000,RESOLUTION=1920x1080,CODECS="avc1.640028,mp4a.40.2"\n'
            'low.m3u8\n'
        ).encode(),
        "high.m3u8": b'#EXTM3U\n#EXTINF:3,\nhigh.ts\n#EXTINF:3,\nshared.ts\n#EXT-X-ENDLIST\n',
        "low.m3u8": b'#EXTM3U\n#EXTINF:3,\nlow.ts\n#EXTINF:3,\nshared.ts\n#EXT-X-ENDLIST\n',
        "high.ts": b"high video fixture",
        "low.ts": b"low video fixture",
        "shared.ts": b"shared fixture",
    }


def test_hls_import_counts_shared_assets_once(tmp_path):
    files = make_hls_files()
    for name, data in files.items():
        (tmp_path / name).write_bytes(data)
    records = {name: {"size": len(data), "sha256": hashlib.sha256(data).hexdigest()}
               for name, data in files.items()}
    result = inspect_hls(tmp_path, {"entrypoint": "master.m3u8", "title": "Fixture"}, records)
    assert result.video_codec == "hevc"
    assert hls_video_codec("hev1.1.6.L120.B0,mp4a.40.2") == "hevc"
    assert hls_video_codec("avc3.640028") == "h264"
    assert hls_video_codec("") == "unknown"
    assert result.variants[1]["size_bytes"] == len(files["low.m3u8"]) + len(files["low.ts"])
    assert sum(v["size_bytes"] for v in result.variants) == result.size_bytes == sum(map(len, files.values()))


async def test_direct_import_persists_per_variant_sizes_and_codecs(tmp_path, test_app, test_user, db_session, monkeypatch):
    monkeypatch.setattr(settings, "ENABLE_DIRECT_IMPORT", True)
    files = make_hls_files()
    archive = tmp_path / "fixture.zip"
    manifest = {
        "format": "abv-direct-import-v1", "media_type": "hls",
        "title": "Fixture " + uuid.uuid4().hex, "entrypoint": "master.m3u8",
        "files": [{"path": n, "size": len(b), "sha256": hashlib.sha256(b).hexdigest()}
                  for n, b in files.items()],
    }
    with zipfile.ZipFile(archive, "w") as output:
        output.writestr("manifest.json", json.dumps(manifest))
        for name, data in files.items():
            output.writestr(name, data)
    async with AsyncClient(transport=ASGITransport(app=test_app), base_url="http://localhost") as client:
        login = await client.post("/api/v1/auth/login", json={
            "username_or_email": test_user.username, "password": "DriveFixturePassword2026!"})
        assert login.status_code == 200
        with archive.open("rb") as stream:
            response = await client.post("/api/v1/admin/videos/direct-import",
                headers={"X-CSRF-Token": login.json()["csrf_token"]},
                files={"package": (archive.name, stream, "application/zip")})
        assert response.status_code == 201, response.text
    rows = (await db_session.scalars(select(VideoRendition).where(
        VideoRendition.video_id == uuid.UUID(response.json()["id"])))).all()
    assert {r.quality_label: r.video_codec for r in rows} == {"2160p": "hevc", "1080p": "h264"}
    assert sum(r.size_bytes for r in rows) == sum(map(len, files.values()))
