import uuid
import secrets
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from app.api.v1.integration_catalog import legacy_title, series_key, catalog_owner
from app.models.user import UserRole
from app.security.api_key import expand_scopes
from test_admin_actions_isolated import portal


def test_legacy_titles_require_matching_episode():
    assert legacy_title('01 - Swallowed Star - 001 [2160p]', 1) == 'Swallowed Star'
    assert legacy_title('Swallowed Star - 025 [1080p]', 25) == 'Swallowed Star'
    assert legacy_title('Swallowed Star - 025 [1080p]', 26) is None
    assert legacy_title('Unnumbered title', 1) is None
    assert series_key(None, ' Swallowed Star ') == series_key(None, 'swallowed star')
    assert series_key(uuid.uuid4(), 'name').startswith('id:')


def test_catalog_scope_is_dedicated():
    import asyncio
    assert 'catalog:link' not in expand_scopes(['*'])
    def check(scopes, role):
        return asyncio.run(catalog_owner(SimpleNamespace(scopes=scopes, user=SimpleNamespace(role=role, is_active=True))))
    assert check(['catalog:link'], UserRole.OWNER)
    for scopes, role in [(['*'], UserRole.OWNER), (['catalog:link'], UserRole.ADMIN),
                         (['catalog:link', '*'], UserRole.OWNER)]:
        with pytest.raises(HTTPException): check(scopes, role)


def test_catalog_reads_only_ready_shared_owner_videos(portal):
    import httpx
    from app.core.database import SyncSessionLocal
    from app.models import User, Video, ApiKey
    from app.models.folder import Folder
    from app.models.video import VideoStatus, VideoVisibility
    from app.security.api_key import hash_api_key
    from app.security.hashing import hash_password
    uid=uuid.uuid4(); token='ak_live_'+secrets.token_urlsafe(32)
    with SyncSessionLocal() as db:
        db.add(User(id=uid,username='catalog'+uid.hex[:10],email=uid.hex+'@example.invalid',
                    hashed_password=hash_password(secrets.token_urlsafe(24)),role=UserRole.OWNER,is_active=True))
        db.flush()
        folder_id=uuid.uuid4()
        db.add(Folder(id=folder_id,user_id=uid,name='Test folder'))
        db.flush()
        db.add(ApiKey(user_id=uid,name='catalog fixture',prefix=token[:12],key_hash=hash_api_key(token),
                      scopes=['catalog:link'],is_active=True))
        for n, visibility in [(1,VideoVisibility.UNLISTED),(2,VideoVisibility.PRIVATE),(3,VideoVisibility.PUBLIC)]:
            db.add(Video(user_id=uid,title=f'{n:02d} - Swallowed Star - {n:03d} [2160p]',
                source_filename='source.mp4',status=VideoStatus.READY,visibility=visibility,
                share_id='share'+str(n),episode_number=n,folder_id=folder_id))
        db.commit()
    with httpx.Client(base_url=portal) as client:
        headers={'Authorization':'Bearer '+token}
        a=client.get('/api/v1/integrations/catalog',params={'limit':1},headers=headers)
        assert a.status_code==200, a.text[:200]
        first=a.json(); assert first['next'] and len(first['items'])==1
        b=client.get('/api/v1/integrations/catalog',params={'limit':1,'after':first['next']},headers=headers)
        assert b.status_code==200
        items=first['items']+b.json()['items']
        assert {x['episode'] for x in items}=={1,3}
        assert all(x['series_title']=='Swallowed Star' and x['inferred_series'] for x in items)
        assert all(x['folder_key']=='folder:'+str(folder_id) and x['folder_title']=='Test folder' for x in items)
        assert client.get('/api/v1/integrations/catalog').status_code in (401,403)
        selected=items[0]['video_id']
        assert client.post('/api/v1/integrations/protect',headers=headers,
            json={'video_ids':[selected],'confirm':'PROTECT'}).status_code==200
        from app.models.setting import SystemSetting
        from app.services.site_protection import protection_key
        with SyncSessionLocal() as db:
            assert db.get(SystemSetting,protection_key(selected)).value=='true'
