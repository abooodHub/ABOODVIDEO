from app.api.admin_routes import jinja_env
from html.parser import HTMLParser
from collections import Counter


def test_management_pages_share_navigation():
    template = jinja_env.get_template("admin_base.html")
    for page in ("settings", "users", "api-keys", "security", "audit"):
        html = template.render(page_id=page)
        assert 'href="/admin/settings"' in html
        # Management links live in the shared sidebar on full pages.
        assert 'id="adminSidebar"' in html
        for path in ("settings", "users", "api-keys", "security", "audit"):
            assert f'href="/admin/{path}"' in html


def test_settings_index_covers_available_sections():
    html = jinja_env.get_template("admin_settings.html").render(page_id="settings")
    for key in ("overview", "branding", "playback", "player", "banner", "protection", "network"):
        assert f'id="settings-tab-{key}"' in html
        assert f'id="tab-{key}"' in html
    assert 'id="settings-tab-encoder"' not in html
    assert 'id="settings-tab-storage"' not in html
    assert 'href="/admin/processing/encoder"' in html
    assert 'href="/admin/storage"' in html


def test_system_workspace_has_one_current_link_and_unique_settings_panels():
    for page in ("settings", "users", "api-keys", "security", "audit"):
        html = jinja_env.get_template("admin_base.html").render(page_id=page)
        assert html.count('class="management-nav system-nav"') == 1
        nav = html.split('class="management-nav system-nav"', 1)[1].split("</nav>", 1)[0]
        assert nav.count('aria-current="page"') == 1
        for path in ("settings", "users", "api-keys", "security", "audit"):
            assert f'href="/admin/{path}"' in nav

    class IdCollector(HTMLParser):
        def __init__(self):
            super().__init__()
            self.ids = []

        def handle_starttag(self, tag, attrs):
            self.ids.extend(value for key, value in attrs if key == "id")

    parser = IdCollector()
    parser.feed(jinja_env.get_template("admin_settings.html").render(page_id="settings"))
    assert not [key for key, count in Counter(parser.ids).items() if count > 1]
