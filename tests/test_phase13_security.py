"""Authenticator and viewer protection regression tests."""
import base64
import uuid
import time

import pytest
from httpx import AsyncClient, ASGITransport
from sqlalchemy import delete
from app.main import app
from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.models.user import User, UserRole
from app.security.hashing import hash_password
from app.security.totp import code_at, verify_counter, decrypt_secret
from app.security.viewer_protection import viewer_mark


def test_totp_vector_and_replay():
    secret = base64.b32encode(b"12345678901234567890").decode()
    assert code_at(secret, 1) == "287082"
    assert verify_counter(secret, "287082", now=59) == 1
    assert verify_counter(secret, "287082", previous=1, now=59) is None
    assert verify_counter(secret, "１２３４５６", now=59) is None


def test_viewer_watermark_is_stable_and_opaque():
    assert viewer_mark("user-one") == viewer_mark("user-one")
    assert viewer_mark("user-one") != viewer_mark("user-two")
    assert "user-one" not in viewer_mark("user-one")


@pytest.mark.asyncio
async def test_admin_enrollment_login_recovery_and_sessions():
    uid = uuid.uuid4()
    username = "phase13_" + uid.hex[:12]
    password = "A-secure-test-password-123!"
    async with AsyncSessionLocal() as db:
        db.add(User(id=uid, username=username, email=username + "@example.test",
                    hashed_password=hash_password(password), role=UserRole.ADMIN, is_active=True))
        await db.commit()
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://localhost") as client:
            login = await client.post("/api/v1/auth/login", json={"username_or_email": username, "password": password})
            assert login.status_code == 200 and login.json()["success"]
            csrf = {"X-CSRF-Token": client.cookies.get(settings.CSRF_COOKIE_NAME)}
            start = await client.post("/api/v1/auth/security/enroll", headers=csrf, json={"password": password})
            assert start.status_code == 200
            data = start.json()
            code = code_at(data["secret"], int(time.time() // 30))
            confirm = await client.post("/api/v1/auth/security/confirm", headers=csrf,
                                        json={"pending": data["pending"], "code": code})
            assert confirm.status_code == 200
            recovery = confirm.json()["recovery_codes"][0]
            async with AsyncSessionLocal() as db:
                user = await db.get(User, uid)
                assert user.totp_secret != data["secret"]
                assert decrypt_secret(user.totp_secret) == data["secret"]
                assert recovery not in user.totp_recovery_hashes
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://localhost", headers={"User-Agent": "phase13-second-device"}) as other:
                challenge = await other.post("/api/v1/auth/login", json={"username_or_email": username, "password": password})
                assert challenge.json()["success"] is False
                assert settings.SESSION_COOKIE_NAME not in other.cookies
                result = await other.post("/api/v1/auth/security/challenge",
                                          json={"challenge": challenge.json()["challenge"], "code": recovery})
                assert result.status_code == 200 and result.json()["success"]
                replay = await other.post("/api/v1/auth/security/challenge",
                                          json={"challenge": challenge.json()["challenge"], "code": recovery})
                assert replay.status_code == 401
            activity = await client.get("/api/v1/admin/viewer-protection/activity")
            assert activity.status_code == 200
            assert any(e["action"] == "ADMIN_NEW_DEVICE_LOGIN" and e["user_id"] == str(uid)
                       for e in activity.json()["events"])
            sessions = await client.get("/api/v1/auth/security/sessions")
            assert len(sessions.json()) == 2
            other_id = next(row["id"] for row in sessions.json() if not row["current"])
            denied = await client.delete("/api/v1/auth/security/sessions/" + other_id)
            assert denied.status_code == 403
            revoked = await client.delete("/api/v1/auth/security/sessions/" + other_id, headers=csrf)
            assert revoked.status_code == 200
            assert (await client.get("/api/v1/auth/security")).json()["recovery_remaining"] == 7
            disabled = await client.post("/api/v1/auth/security/disable", headers=csrf,
                                         json={"password": password, "code": confirm.json()["recovery_codes"][1]})
            assert disabled.status_code == 200
            assert not (await client.get("/api/v1/auth/security")).json()["enabled"]
    finally:
        async with AsyncSessionLocal() as db:
            await db.execute(delete(User).where(User.id == uid))
            await db.commit()


@pytest.mark.asyncio
async def test_sharing_alert_threshold_and_deduplication():
    import json
    from app.core.redis import get_cache_client
    from app.security.viewer_protection import observe_device
    redis = get_cache_client()
    uid = str(uuid.uuid4())
    key = "security:devices:" + uid
    try:
        for n in range(3):
            await observe_device(redis, uid, "192.0.2." + str(n), "browser", 3)
        await observe_device(redis, uid, "192.0.2.9", "browser", 3)
        rows = [json.loads(item) for item in await redis.lrange("security:sharing-alerts", 0, 499)]
        matching = [item for item in rows if item["user_id"] == uid]
        assert len(matching) == 1
        assert matching[0]["count"] == 3
    finally:
        await redis.delete(key, key + ":alert")
        for item in await redis.lrange("security:sharing-alerts", 0, 499):
            if json.loads(item)["user_id"] == uid:
                await redis.lrem("security:sharing-alerts", 0, item)
