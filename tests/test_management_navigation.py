from app.api.admin_routes import jinja_env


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
