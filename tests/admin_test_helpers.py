def assert_admin_login_page(response):
    """Anonymous and non-admin requests receive only the login form."""
    assert response.status_code == 200
    assert "no-store" in response.headers.get("cache-control", "")
    assert 'id="login-form"' in response.text
    assert 'id="username"' in response.text
    assert 'id="password"' in response.text
    assert 'id="adminSidebar"' not in response.text
    assert "location" not in response.headers
