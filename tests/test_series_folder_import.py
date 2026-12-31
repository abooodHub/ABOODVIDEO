import secrets
import uuid

import httpx
from sqlalchemy import select
from app.core.database import SyncSessionLocal
from app.models import User, Video
from app.models.folder import Folder
from app.models.series import Series, Season
from app.models.user import UserRole
from app.models.video import VideoStatus, VideoVisibility
from app.security.hashing import hash_password
from test_admin_actions_isolated import portal


def test_folder_preview_and_create_series(portal):
    uid, fid = uuid.uuid4(), uuid.uuid4()
    username, password = 'qa' + uid.hex[:12], secrets.token_urlsafe(24)
    with SyncSessionLocal() as db:
        db.add(User(id=uid, username=username, email=username+'@example.invalid',
                    hashed_password=hash_password(password), role=UserRole.OWNER, is_active=True))
        db.flush()
        db.add(Folder(id=fid, user_id=uid, name='Folder example'))
        db.flush()
        for n in (1, 2, 3, 3):
            db.add(Video(user_id=uid, folder_id=fid, title=f'Episode {n}', source_filename='test.mp4',
                         status=VideoStatus.READY, visibility=VideoVisibility.UNLISTED, episode_number=n,
                         share_id=secrets.token_urlsafe(16)))
        db.commit()
    with httpx.Client(base_url=portal) as client:
        login = client.post('/api/v1/auth/login', json={'username_or_email': username, 'password': password})
        assert login.status_code == 200
        headers = {'X-CSRF-Token': login.json()['csrf_token']}
        base = '/api/v1/admin/series-folders'
        assert client.get(base).json()[0]['id'] == str(fid)
        body = {'folder_id': str(fid), 'title': 'Folder example'}
        assert client.post(base+'/preview', json=body).status_code == 403
        response = client.post(base+'/preview', json=body, headers=headers)
        assert response.status_code == 200
        plan = response.json()
        assert sum(not r['reason'] for r in plan['rows']) == 2
        assert client.post(base+'/apply', json={**body, 'digest':'0'*64, 'confirm':True}, headers=headers).status_code == 409
        result = client.post(base+'/apply', json={**body, 'digest':plan['digest'], 'confirm':True}, headers=headers)
        assert result.status_code == 200, result.text
        assert result.json()['linked'] == 2
        assert client.get('/api/v1/admin/videos/series').json()[0]['name'] == 'Folder example'
        target = client.get(base+'/share-target', params={'name':'Folder example'}).json()
        assert len(target['episodes']) == 2 and target['series_id']
        share = client.post(base+'/share-create/'+target['series_id'], headers=headers)
        assert share.status_code == 200, share.text
        assert share.json()['share_url'].startswith('/preview/share/')
        selected = client.post(base+'/selection-share', json={'ids':[target['episodes'][0]['id']]}, headers=headers)
        assert selected.status_code == 200, selected.text
        page = client.get(selected.json()['share_url'])
        assert page.status_code == 200 and 'Episode' in page.text
        assert client.get(selected.json()['share_url']+'bad').status_code == 404
        records = client.get(base+'/selection-shares').json()
        assert len(records) == 1
        revoke = client.post(base+'/selection-shares/'+records[0]['id']+'/revoke', headers=headers)
        assert revoke.status_code == 200
        assert client.get(selected.json()['share_url']).status_code == 404
        assert target['seasons']
        season_share = client.post(base+'/season-share/'+target['seasons'][0]['id'], headers=headers)
        assert season_share.status_code == 200, season_share.text
        organize = {'name':'Folder example', 'ids':[e['id'] for e in target['episodes']], 'season':2, 'start':5}
        assert client.post(base+'/organize', json=organize).status_code == 403
        result = client.post(base+'/organize', json=organize, headers=headers)
        assert result.status_code == 200, result.text
        assert result.json()['updated'] == 2
        again = client.post(base+'/share-create/'+target['series_id'], headers=headers)
        assert again.json() == share.json()
    with SyncSessionLocal() as db:
        series = db.scalar(select(Series).where(Series.owner_id == uid))
        assert series and series.parent_folder_id == fid
        assert len(db.scalars(select(Season).where(Season.series_id == series.id)).all()) == 2
        videos = db.scalars(select(Video).where(Video.folder_id == fid)).all()
        assert len(videos) == 4 and sum(v.series_id == series.id for v in videos) == 2
