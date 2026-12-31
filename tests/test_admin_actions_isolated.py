import secrets, threading, time, uuid, subprocess, pytest, uvicorn
from app.core.database import SyncSessionLocal
from app.models.user import User, UserRole
from app.security.hashing import hash_password

@pytest.fixture(scope="module")
def portal():
    import sys,socket
    with socket.socket() as reservation:
        reservation.bind(("127.0.0.1", 0))
        port = reservation.getsockname()[1]
    t=subprocess.Popen([sys.executable,"-m","uvicorn","app.main:app","--host","127.0.0.1","--port",str(port),"--log-level","error"])
    try:
        for _ in range(150):
            if t.poll() is not None: pytest.fail("server exited")
            with socket.socket() as sock:
                if sock.connect_ex(("127.0.0.1",port))==0: break
            time.sleep(.1)
        else: pytest.fail("Test server did not start")
        assert t.poll() is None
        yield f"http://127.0.0.1:{port}"
    finally:
        t.terminate()
        t.wait(8)

@pytest.mark.parametrize("width",[1440,390])
def test_admin_actions(portal,width,tmp_path):
    from playwright.sync_api import sync_playwright, expect
    name="qa"+uuid.uuid4().hex[:10]
    password=secrets.token_urlsafe(24)
    with SyncSessionLocal() as db:
        for suffix, role in [("",UserRole.OWNER),("target",UserRole.USER)]:
            db.add(User(id=uuid.uuid4(),username=name+suffix,email=name+suffix+"@example.invalid",hashed_password=hash_password(password),role=role,is_active=True))
        db.commit()
    with sync_playwright() as engine:
        browser=engine.chromium.launch()
        page=browser.new_page(viewport={"width":width,"height":860})
        page.set_default_timeout(5000)
        page.route("**/*",lambda r:r.continue_() if r.request.url.startswith(portal+"/") else r.abort())
        page.goto(portal+"/admin/login")
        page.locator("#username").fill(name)
        page.locator("#password").fill(password)
        page.locator("#login-submit").click()
        page.wait_for_url("**/admin")
        page.goto(portal+"/admin/users")
        row=page.locator("#users-rows tr").filter(has_text=name+"target")
        for role in ["ADMIN","USER"]:
            row.locator("select").select_option(role)
            with page.expect_response(lambda r:r.url.endswith("/role")) as response:
                row.get_by_text("حفظ الرتبة").click()
            assert response.value.ok
            page.reload()
            expect(row.locator("select")).to_have_value(role)
        for label in ["تعطيل","تفعيل"]:
            with page.expect_response(lambda r:r.url.endswith("/status")) as response:
                row.get_by_text(label,exact=True).click()
            assert response.value.ok
        clip=tmp_path/(name+".mp4")
        subprocess.run(["ffmpeg","-loglevel","error","-f","lavfi","-i","testsrc2=s=640x360:r=24","-t","3","-c:v","libx264",str(clip)],check=True)
        page.goto(portal+"/admin/upload")
        page.locator("#file-input-files").set_input_files(clip)
        with page.expect_response(lambda r:"/finalize" in r.url,timeout=18000) as result:
            page.locator("#btn-start-batch").click()
        assert result.value.ok
        page.goto(portal+"/admin/videos")
        folder=name+"folder"
        page.locator("#btnNewDropdown").click()
        page.locator("#menuItemNewFolder").click()
        page.locator("#folderModalInput").fill(folder)
        page.locator("#btnConfirmCreateFolder").click()
        item=page.get_by_label("تحديد "+folder,exact=True)
        def submit(button, endpoint):
            with page.expect_response(lambda r:r.url.endswith(endpoint) and r.request.method=="POST") as reply:
                page.locator(button).click()
            assert reply.value.ok
        for restore in (True,False):
            item.check()
            page.locator("#btnMultiTrash").click()
            submit("#btnConfirmDelete","/drive/trash")
            page.goto(portal+"/admin/videos?filter=trash")
            item.check()
            if restore:
                submit("#btnMultiRestore","/drive/restore")
                page.goto(portal+"/admin/videos")
        page.locator("#btnMultiPermanentDelete").click()
        expect(page.locator("#btnConfirmPermanentDelete")).to_be_disabled()
        page.locator("#permanentDeleteConfirmation").fill("حذف")
        submit("#btnConfirmPermanentDelete","/delete-permanent")
        expect(item).to_have_count(0)
        page.goto(portal+"/admin/videos")
        movie=page.locator('input.drive-checkbox[aria-label^="تحديد '+name+'"]:visible')
        expect(movie).to_have_count(1)
        movie.check()
        page.locator("#btnMultiTrash").click()
        submit("#btnConfirmDelete","/drive/trash")
        page.goto(portal+"/admin/videos?filter=trash")
        movie.check()
        page.locator("#btnMultiPermanentDelete").click()
        page.locator("#permanentDeleteConfirmation").fill("حذف")
        with page.expect_response(lambda r:r.url.endswith("/delete-permanent")) as blocked:
            page.locator("#btnConfirmPermanentDelete").click()
        assert blocked.value.status==400, blocked.value.text()[:100]
        assert "active transcode" in blocked.value.text(), blocked.value.text()[:150]
        expect(page.locator("#purge-feedback")).to_contain_text("مهمة تحويل")
        from app.models.video import TranscodeJob, TranscodeJobStatus, Video
        from sqlalchemy import select
        with SyncSessionLocal() as db:
            job=db.scalars(select(TranscodeJob).join(Video,Video.id==TranscodeJob.video_id).where(Video.title.contains(name))).one()
            assert job.status==TranscodeJobStatus.QUEUED
            from pathlib import Path
            from app.core.config import settings
            video = db.get(Video, job.video_id)
            source = Path(video.source_path)
            assert source.is_file()
            directory = Path(settings.STORAGE_VIDEOS_PATH) / str(video.id)
            for quality in ("360p", "1080p"):
                folder = directory / "generations" / str(uuid.uuid4()) / quality
                folder.mkdir(parents=True)
                (folder / "index.m3u8").write_text("#EXTM3U")
                (folder / "segment.ts").write_bytes(b"x" * 1024 * 1024)
            neighbor = Path(settings.STORAGE_VIDEOS_PATH) / str(uuid.uuid4()) / "keep.ts"
            neighbor.parent.mkdir()
            neighbor.write_bytes(b"keep")
            job.status=TranscodeJobStatus.CANCELLED
            db.commit()
        submit("#btnConfirmPermanentDelete","/delete-permanent")
        assert not source.exists()
        assert not directory.exists()
        assert neighbor.read_bytes() == b"keep"
        expect(movie).to_have_count(0)
        page.reload()
        expect(page.locator("#btnNewDropdown")).to_be_attached()
        expect(movie).to_have_count(0)
        browser.close()
