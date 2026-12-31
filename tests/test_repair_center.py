import asyncio
import uuid
import json
import secrets
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from app.core.config import settings
from app.models.user import UserRole
from app.api.v1.admin_media_backup import owner_key
from app.services import media_backup, subtitle_repair, quality_comparison
from app.security.api_key import expand_scopes
from test_admin_actions_isolated import portal


def test_media_export_containment_and_manifest(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, 'STORAGE_BASE_PATH', str(tmp_path))
    monkeypatch.setattr(settings, 'STORAGE_VIDEOS_PATH', str(tmp_path/'videos'))
    monkeypatch.setattr(settings, 'STORAGE_UPLOADS_PATH', str(tmp_path/'uploads'))
    video = SimpleNamespace(id=uuid.uuid4(), active_generation_id=uuid.uuid4(), source_path=None, source_filename='source.mp4')
    root=tmp_path/'videos'/str(video.id)/'generations'/str(video.active_generation_id)
    (root/'720p').mkdir(parents=True)
    (root/'master.m3u8').write_text('#EXTM3U')
    (root/'720p/index.m3u8').write_text('#EXTM3U')
    (root/'720p/segment.ts').write_bytes(b'test')
    manifest=media_backup.inventory(video, [])
    assert {f['name'] for f in manifest['files']} == {'generation/master.m3u8','generation/720p/index.m3u8','generation/720p/segment.ts'}
    assert media_backup.resolve_file(video, 'generation/../../secret', []) is None
    assert media_backup.resolve_file(video, 'generation/720p/segment.ts', []).is_file()
    assert len(media_backup.checksum(root/'720p/segment.ts')) == 64


def test_media_key_is_dedicated_owner_only():
    def check(scopes, role):
        return asyncio.run(owner_key(SimpleNamespace(scopes=scopes, user=SimpleNamespace(role=role,is_active=True))))
    assert check(['media-backup:read'],UserRole.OWNER)
    assert 'media-backup:read' not in expand_scopes(['*'])
    for scopes,role in [(['*'],UserRole.OWNER),(['media-backup:read'],UserRole.ADMIN),(['media-backup:read','*'],UserRole.OWNER)]:
        with pytest.raises(HTTPException): check(scopes,role)


def test_restore_ass_is_validated_and_never_overwrites(tmp_path, monkeypatch):
    monkeypatch.setattr(settings,'STORAGE_BASE_PATH',str(tmp_path))
    monkeypatch.setattr(settings,'STORAGE_VIDEOS_PATH',str(tmp_path/'videos'))
    video=SimpleNamespace(id=uuid.uuid4())
    sub=SimpleNamespace(id=uuid.uuid4(),format='ass',source_path=None,webvtt_path=None)
    with pytest.raises(ValueError): subtitle_repair.restore_source(video,sub,b'not an ASS')
    data=b'[Script Info]\n[Events]\nDialogue: 0,0:00:01.00,0:00:02.00,Default,,0,0,0,,Hello\n'
    path,relative=subtitle_repair.restore_source(video,sub,data)
    assert path.read_bytes()==data and relative.endswith('.ass')
    sub.source_path=relative
    with pytest.raises(ValueError): subtitle_repair.restore_source(video,sub,data)
    assert path.read_bytes()==data


def test_comparison_identical_frames_and_png():
    frame=bytes([20,50,90])*(quality_comparison.W*quality_comparison.H)
    assert quality_comparison.similarity(frame,frame)==1
    assert quality_comparison.png(frame).startswith(b'\x89PNG\r\n\x1a\n')


def test_comparison_extracts_local_hls_frames(tmp_path, monkeypatch):
    import shutil
    import subprocess
    from pathlib import Path
    if not shutil.which('ffmpeg'):
        pytest.skip('ffmpeg is unavailable')
    monkeypatch.setattr(settings, 'STORAGE_VIDEOS_PATH', str(tmp_path))
    video=SimpleNamespace(id=uuid.uuid4(), active_generation_id=uuid.uuid4(), source_duration_seconds=3)
    root=Path(tmp_path)/str(video.id)/'generations'/str(video.active_generation_id)
    for q in ('360p','720p'):
        folder=root/q; folder.mkdir(parents=True)
        subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','color=c=blue:s=320x180:r=12',
            '-t','3','-c:v','libx264','-threads','1','-f','hls','-hls_time','1',
            '-hls_list_size','0',str(folder/'index.m3u8')],check=True,timeout=30)
    result=quality_comparison.compare(video,'360p','720p')
    assert len(result['samples'])==2
    assert all(s['ssim']==1 and len(s['images'])==2 for s in result['samples'])


def test_media_range_and_schedule_workflow(portal):
    import httpx
    from pathlib import Path
    from app.core.database import SyncSessionLocal
    from app.models import User, Video, VideoRendition, VideoStatus, ApiKey
    from app.models.video import PlaybackSession
    from app.security.api_key import hash_api_key
    from app.security.hashing import hash_password
    uid, vid, gen = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    token='ak_live_'+secrets.token_urlsafe(32); password=secrets.token_urlsafe(24); username='repair'+uid.hex[:10]
    root=Path(settings.STORAGE_VIDEOS_PATH)/str(vid)/'generations'/str(gen)
    for q in ['720p','1080p']:
        folder=root/q; folder.mkdir(parents=True)
        (folder/'index.m3u8').write_text('#EXTM3U\n')
        (folder/'segment.ts').write_bytes(b'0123456789')
    (root/'master.m3u8').write_text('#EXTM3U\n')
    with SyncSessionLocal() as db:
        db.add(User(id=uid,username=username,email=username+'@example.invalid',hashed_password=hash_password(password),role=UserRole.OWNER,is_active=True))
        db.flush()
        db.add(Video(id=vid,user_id=uid,title='Repair fixture',source_filename='test.mp4',status=VideoStatus.READY,active_generation_id=gen))
        db.add(ApiKey(user_id=uid,name='media fixture',prefix=token[:12],key_hash=hash_api_key(token),scopes=['media-backup:read'],is_active=True))
        db.flush()
        for q,h in [('720p',720),('1080p',1080)]:
            db.add(VideoRendition(video_id=vid,quality_label=q,resolution_width=h*16//9,resolution_height=h,
                playlist_path=f'generations/{gen}/{q}/index.m3u8',size_bytes=20,is_ready=True))
        now=datetime.now(timezone.utc)
        db.add(PlaybackSession(video_id=vid,session_id=secrets.token_hex(16),ip_hash=secrets.token_hex(32),
            country_code='ZZ',device_type='mobile',quality='4K',started_at=now,last_heartbeat_at=now,
            bytes_served=1234,is_completed=True))
        db.commit()
    with httpx.Client(base_url=portal) as client:
        auth={'Authorization':'Bearer '+token}; base='/api/v1/admin/media-backup'
        assert client.get(base+'/videos').status_code in (401,403)
        manifest=client.get(base+'/videos/'+str(vid),headers=auth)
        assert manifest.status_code==200, manifest.text[:200]
        item=next(f for f in manifest.json()['files'] if f['name']=='generation/720p/segment.ts')
        response=client.get(base+'/videos/'+str(vid)+'/file',params={'name':item['name'],'version':item['version']},headers={**auth,'Range':'bytes=4-'})
        assert response.status_code==206 and response.content==b'456789'
        assert len(response.headers['X-Content-SHA256'])==64
        login=client.post('/api/v1/auth/login',json={'username_or_email':username,'password':password})
        assert login.status_code==200
        csrf={'X-CSRF-Token':login.json()['csrf_token']}
        report=client.get('/api/v1/admin/analytics/dimensions',params={'country':'ZZ','device':'mobile','quality':'2160p'})
        assert report.status_code==200, report.text[:200]
        assert any(r['traffic']==1234 and r['quality']=='2160p' for r in report.json()['items'])
        assert client.get('/admin/repair').status_code==200
        selection={'video_ids':[str(vid)],'qualities':['720p']}
        p=client.post('/api/v1/admin/quality-schedules/preview',json=selection,headers=csrf)
        assert p.status_code==200, p.text[:200]
        result=p.json(); assert result['count']==1 and not result['skipped']
        body={**selection,'digest':result['digest'],'due':(datetime.now(timezone.utc)+timedelta(days=1)).isoformat(),'confirm':'DELETE'}
        s=client.post('/api/v1/admin/quality-schedules',json=body,headers=csrf)
        assert s.status_code==200, s.text[:200]
        assert client.post('/api/v1/admin/quality-schedules/'+s.json()['id']+'/cancel',json={},headers=csrf).status_code==200
        from app.models.setting import SystemSetting
        from app.core.database import get_db_context
        from app.services import quality_schedule
        def make_due(sid):
            with SyncSessionLocal() as db:
                row=db.get(SystemSetting,quality_schedule.PREFIX+sid)
                data=json.loads(row.value)
                data['due']=(datetime.now(timezone.utc)-timedelta(seconds=1)).isoformat()
                row.value=json.dumps(data); db.commit()
        async def run_due():
            async with get_db_context() as db:
                await quality_schedule.execute_due(db)
        def status(sid):
            with SyncSessionLocal() as db:
                return json.loads(db.get(SystemSetting,quality_schedule.PREFIX+sid).value)['status']
        with asyncio.Runner() as runner:
            scheduled=client.post('/api/v1/admin/quality-schedules',json=body,headers=csrf).json()['id']
            (root/'720p/segment.ts').write_bytes(b'changed')
            make_due(scheduled); runner.run(run_due())
            assert status(scheduled)=='needs_review' and (root/'720p').is_dir()
            p=client.post('/api/v1/admin/quality-schedules/preview',json=selection,headers=csrf).json()
            scheduled=client.post('/api/v1/admin/quality-schedules',json={**body,'digest':p['digest']},headers=csrf).json()['id']
            make_due(scheduled); runner.run(run_due())
            assert status(scheduled)=='completed' and not (root/'720p').exists() and (root/'1080p').is_dir()
            from app.core.database import async_engine
            runner.run(async_engine.dispose())
    from playwright.sync_api import sync_playwright, expect
    with sync_playwright() as pw:
        browser=pw.chromium.launch()
        for width in (1440,390):
            page=browser.new_page(viewport={'width':width,'height':860})
            page.route('**/*',lambda route:route.continue_() if route.request.url.startswith(portal+'/') else route.abort())
            page.goto(portal+'/admin/login'); page.locator('#username').fill(username); page.locator('#password').fill(password)
            page.locator('#login-submit').click(); page.wait_for_url('**/admin'); page.goto(portal+'/admin/repair')
            expect(page.get_by_role('heading',name='مركز الإصلاح')).to_be_visible()
            page.locator('#repair-scan').click()
            expect(page.locator('#repair-status')).to_contain_text('فُحصت',timeout=20000)
            page.goto(portal+'/admin/analytics')
            page.locator('#analytics-tab-audience').click()
            expect(page.locator('#dimensions-title')).to_be_visible()
            page.locator('#dimensions-country').fill('ZZ')
            page.locator('#dimensions-refresh').click()
            expect(page.locator('#dimensions-body')).to_contain_text('2160p',timeout=20000)
            page.close()
        browser.close()
