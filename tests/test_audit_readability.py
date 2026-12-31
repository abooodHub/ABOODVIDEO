import pytest

from app.api.v1.admin_audit import list_audit_events
from app.models.audit import AuditLog
from app.api.admin_routes import jinja_env


@pytest.mark.asyncio
async def test_audit_actor_and_login_result_filters(db_session, test_user):
    db_session.add_all([
        AuditLog(user_id=test_user.id, action="LOGIN_SUCCESS", target_entity="user"),
        AuditLog(user_id=test_user.id, action="LOGIN_FAILED", target_entity="user"),
    ])
    await db_session.flush()
    for result, action in (("success", "LOGIN_SUCCESS"), ("failure", "LOGIN_FAILED")):
        data = await list_audit_events(
            actor_id=test_user.id, action=None, target=None, result=result,
            category="accounts", since=None, until=None, limit=50, offset=0, db=db_session,
        )
        assert any(row["action"] == action and row["actor_name"] == test_user.username for row in data["items"])
        assert all(row["action"] != ("LOGIN_FAILED" if result == "success" else "LOGIN_SUCCESS") for row in data["items"])


def test_audit_page_exposes_readable_controls():
    html = jinja_env.get_template("admin_audit.html").render(page_id="audit")
    assert "audit-labels.js" in html
    assert 'id="audit-code"' in html
    assert 'value="accounts"' in html
    assert 'value="subscriptions"' in html
