import secrets
import uuid

import pytest
from app.core.database import SyncSessionLocal
from app.models import User, Video
from app.models.user import UserRole
from app.models.video import VideoStatus, VideoVisibility
from app.security.hashing import hash_password
from test_admin_actions_isolated import portal


@pytest.mark.parametrize('width', [1440, 390])
def test_series_detail_layout(portal, width):
    from playwright.sync_api import sync_playwright, expect
    uid = uuid.uuid4()
    username, password = 'qa'+uid.hex[:12], secrets.token_urlsafe(24)
    name = 'Series '+uid.hex[:8]
    with SyncSessionLocal() as db:
        db.add(User(id=uid, username=username, email=username+'@example.invalid',
                    hashed_password=hash_password(password), role=UserRole.OWNER, is_active=True))
        db.flush()
        for n in range(1, 32):
            db.add(Video(user_id=uid, title=f'Episode {n}', source_filename='test.mp4',
                         status=VideoStatus.READY, visibility=VideoVisibility.UNLISTED,
                         series_name=name, season_number=1, episode_number=n))
        db.commit()
    with sync_playwright() as p:
        browser = p.chromium.launch()
        context = browser.new_context(viewport={'width':width, 'height':900})
        context.route('**/*', lambda route: route.continue_() if route.request.url.startswith(portal+'/') else route.abort())
        login = context.request.post(portal+'/api/v1/auth/login', data={'username_or_email':username, 'password':password})
        assert login.ok
        page = context.new_page()
        page.goto(portal+'/admin/series/detail?s='+name)
        expect(page.locator('#sd-title')).to_have_text(name)
        expect(page.locator('.season-block')).to_have_count(1)
        header = page.locator('#sd-detail .page-header').bounding_box()
        season = page.locator('.season-block').bounding_box()
        assert header and season and abs(header['width']-season['width']) < 5
        assert header['width'] > (600 if width == 1440 else 240)
        assert page.locator('#sd-quality-section').get_attribute('open') is None
        page.locator('#sd-open-quality').click()
        assert page.locator('#sd-quality-section').get_attribute('open') is not None
        page.locator('#work-select-all').check()
        expect(page.locator('.work-episode-check:checked')).to_have_count(31)
        page.locator('.series-pager button').last.click()
        expect(page.locator('.work-episode-check:checked:visible')).to_have_count(6)
        page.locator('.work-episode-check:visible').first.uncheck()
        assert page.locator('#work-select-all').evaluate('x=>x.indeterminate')
        page.locator('#work-clear').click()
        expect(page.locator('#episode-edit')).to_be_hidden()
        page.locator('#sd-episode-search').fill('Episode 29')
        page.locator('.season-select').check()
        expect(page.locator('.work-episode-check:checked')).to_have_count(1)
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1')
        expect(page.locator('.season-block tbody tr')).to_have_count(1)
        expect(page.locator('#adminSidebar a[href="/admin/videos"]')).to_have_count(1)
        expect(page.locator('#adminSidebar a[href="/admin/series"]')).to_have_count(0)
        expect(page.locator('.abv-library-tabs a[href="/admin/series"]')).to_have_count(0)
        page.goto(portal+'/admin/videos')
        page.locator('#btnQuickTrash').click()
        expect(page.locator('#btnQuickTrash')).to_have_attribute('aria-current','page')
        browser.close()
