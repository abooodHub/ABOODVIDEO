"""Real HLS playback with delayed local segments, using synthetic media only."""
import mimetypes
import os
import subprocess
import time
from pathlib import Path
from urllib.parse import urlsplit

import pytest

from app.api.watch_routes import render_watch_template


@pytest.mark.skipif(os.getenv("ABOODVIDEO_RUN_BROWSER_TEST") != "1", reason="Chromium opt-in")
def test_real_hls_quality_switch_with_delayed_segments(tmp_path):
    playwright = pytest.importorskip("playwright.sync_api")
    for height, width in ((360, 640), (480, 854)):
        folder = tmp_path / f"{height}p"
        folder.mkdir()
        subprocess.run([
            "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
            "-f", "lavfi", "-i", f"color=c=blue:s={width}x{height}:r=24",
            "-t", "24", "-c:v", "libx264", "-preset", "ultrafast",
            "-pix_fmt", "yuv420p", "-g", "24", "-sc_threshold", "0",
            "-f", "hls", "-hls_time", "1", "-hls_playlist_type", "vod",
            "-hls_segment_filename", str(folder / "seg_%03d.ts"),
            str(folder / "index.m3u8"),
        ], capture_output=True, check=True, timeout=60)
    master = ("#EXTM3U\n#EXT-X-STREAM-INF:BANDWIDTH=700000,RESOLUTION=640x360\n360p/index.m3u8\n"
              "#EXT-X-STREAM-INF:BANDWIDTH=1100000,RESOLUTION=854x480\n480p/index.m3u8\n")
    html = render_watch_template(title="Local HLS test", share_id="test", playback_token="test",
                                 subtitles=[]).body.decode("utf-8")
    static = Path(__file__).resolve().parents[1] / "backend/app/static"
    with playwright.sync_playwright() as runner:
        browser = runner.chromium.launch(headless=True)
        page = browser.new_page()
        def serve(route):
            path = urlsplit(route.request.url).path
            if path == "/watch":
                route.fulfill(content_type="text/html", body=html)
            elif path.endswith("/master.m3u8"):
                route.fulfill(content_type="application/vnd.apple.mpegurl", body=master)
            elif path.startswith("/static/"):
                file = (static / path.removeprefix("/static/")).resolve()
                if not file.is_relative_to(static.resolve()) or not file.is_file():
                    route.fulfill(status=404)
                    return
                route.fulfill(content_type=mimetypes.guess_type(file)[0] or "application/octet-stream",
                              body=file.read_bytes())
            elif path.endswith((".m3u8", ".ts")):
                file = tmp_path / Path(path).parent.name / Path(path).name
                if not file.is_file():
                    route.fulfill(status=404)
                    return
                if path.endswith(".ts"):
                    time.sleep(0.2)
                route.fulfill(content_type="video/mp2t" if path.endswith(".ts") else
                              "application/vnd.apple.mpegurl", body=file.read_bytes())
            else:
                route.fulfill(content_type="application/json", body="{}")
        page.route("**/*", serve)
        page.goto("http://local-hls.test/watch")
        page.wait_for_function("() => window.hls?.levels?.length === 2")
        page.locator("#big-play-btn").click()
        page.wait_for_function("() => document.querySelector('#video-element').currentTime > 0.2")
        timings = []
        for level in (1, 0):
            page.locator("#btn-settings").click()
            page.locator('[data-open-screen="quality"]').first.click()
            started = time.perf_counter()
            page.locator(f"#qual-opt-{level}").click()
            page.wait_for_function("(level) => window.hls.currentLevel === level", arg=level, timeout=20000)
            timings.append(round(time.perf_counter() - started, 3))
            page.keyboard.press("Escape")
        print("HLS_SWITCH_SECONDS", timings)
        browser.close()
