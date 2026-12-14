"""WordPress membership projections must be signed, durable and ordered in PostgreSQL."""
import base64
import hashlib
import hmac
import json
import time
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.core.config import settings
from app.models.subscription import ExternalIdentityLink, SubscriptionPlan, UserSubscription
from app.models.audit import AuditLog
from app.models.user import User
from app.services.entitlements import playback_entitlement_for_user_db


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


def _assertion(secret: str, subject: str, sequence: int, plan: str, *, event_id: str | None = None,
               membership_exp: int | None = None) -> str:
    now = int(time.time())
    header = _b64(b'{"alg":"HS256","typ":"JWT"}')
    claims = {
        "iss": "https://wp.local.test", "aud": "abv-local-test", "sub": subject,
        "iat": now, "exp": now + 120, "jti": event_id or uuid.uuid4().hex,
        "seq": sequence, "plan": plan, "membership_exp": membership_exp,
        "name": "WP Fixture User",
    }
    payload = _b64(json.dumps(claims, separators=(",", ":")).encode())
    signing_input = f"{header}.{payload}"
    signature = _b64(hmac.new(secret.encode(), signing_input.encode(), hashlib.sha256).digest())
    return f"{signing_input}.{signature}"


@pytest.mark.asyncio
async def test_external_membership_sync_is_monotonic_idempotent_and_audited(test_app, db_session, monkeypatch):
    secret = "wordpress-sync-test-secret-that-is-longer-than-32-bytes"
    monkeypatch.setattr(settings, "EXTERNAL_IDENTITY_SECRET", secret)
    monkeypatch.setattr(settings, "EXTERNAL_IDENTITY_ISSUER", "https://wp.local.test")
    monkeypatch.setattr(settings, "EXTERNAL_IDENTITY_AUDIENCE", "abv-local-test")
    subject = f"user-{uuid.uuid4()}"
    expiry = int((datetime.now(timezone.utc) + timedelta(days=10)).timestamp())
    vip = _assertion(secret, subject, 1, "VIP", event_id=uuid.uuid4().hex, membership_exp=expiry)

    async with AsyncClient(transport=ASGITransport(app=test_app), base_url="http://localhost") as client:
        first = await client.post("/api/v1/identity/external/sync", json={"assertion": vip})
        assert first.status_code == 200, first.text
        first_body = first.json()
        assert first_body["plan"] == "VIP" and first_body["applied"] is True

        retry = await client.post("/api/v1/identity/external/sync", json={"assertion": vip})
        assert retry.status_code == 200 and retry.json()["applied"] is False

        free = await client.post("/api/v1/identity/external/sync", json={
            "assertion": _assertion(secret, subject, 2, "FREE"),
        })
        assert free.status_code == 200 and free.json()["plan"] == "FREE"

        stale = await client.post("/api/v1/identity/external/sync", json={"assertion": vip})
        assert stale.status_code == 409

    link = await db_session.scalar(select(ExternalIdentityLink).where(
        ExternalIdentityLink.provider == "https://wp.local.test",
        ExternalIdentityLink.external_subject == subject,
    ))
    assert link and link.last_event_sequence == 2
    user = await db_session.get(User, link.user_id)
    row = await db_session.scalar(select(UserSubscription).where(
        UserSubscription.user_id == link.user_id,
        UserSubscription.source == "wordpress",
    ))
    assert row
    assert await db_session.scalar(select(SubscriptionPlan.code).where(SubscriptionPlan.id == row.plan_id)) == "FREE"
    assert user.email.endswith("@external.invalid")
    assert (await db_session.execute(
        select(UserSubscription.id).where(UserSubscription.user_id == link.user_id)
    )).scalar_one()
    assert await db_session.scalar(select(AuditLog.id).where(
        AuditLog.user_id == link.user_id, AuditLog.action == "subscription.external_sync",
    ))


@pytest.mark.asyncio
async def test_platform_local_subscription_remains_independent_of_wordpress(test_app, db_session, monkeypatch):
    secret = "wordpress-sync-test-secret-that-is-longer-than-32-bytes"
    monkeypatch.setattr(settings, "EXTERNAL_IDENTITY_SECRET", secret)
    monkeypatch.setattr(settings, "EXTERNAL_IDENTITY_ISSUER", "https://wp.local.test")
    monkeypatch.setattr(settings, "EXTERNAL_IDENTITY_AUDIENCE", "abv-local-test")
    subject = f"user-{uuid.uuid4()}"

    async with AsyncClient(transport=ASGITransport(app=test_app), base_url="http://localhost") as client:
        response = await client.post("/api/v1/identity/external/sync", json={
            "assertion": _assertion(secret, subject, 1, "VIP",
                                     membership_exp=int((datetime.now(timezone.utc) + timedelta(days=5)).timestamp())),
        })
        assert response.status_code == 200, response.text
        link_id = uuid.UUID(response.json()["user_id"])

        vip_plan = await db_session.scalar(select(SubscriptionPlan).where(SubscriptionPlan.code == "VIP"))
        db_session.add(UserSubscription(
            user_id=link_id, plan_id=vip_plan.id, source="local", starts_at=datetime.now(timezone.utc),
        ))
        await db_session.commit()

        downgrade = await client.post("/api/v1/identity/external/sync", json={
            "assertion": _assertion(secret, subject, 2, "FREE"),
        })
        assert downgrade.status_code == 200 and downgrade.json()["plan"] == "FREE"

    user = await db_session.get(User, link_id)
    entitlement = await playback_entitlement_for_user_db(db_session, user)
    assert entitlement.plan == "VIP"
