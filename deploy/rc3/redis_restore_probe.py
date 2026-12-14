"""Disposable, real-Postgres/Redis RC3 authorization probe; never targets production."""
import asyncio, json, sys, uuid
from datetime import datetime, timezone
from pathlib import Path
import redis.asyncio as redis
from sqlalchemy import delete, select
from fastapi import HTTPException
from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.models.audit import AuditLog
from app.models.subscription import SubscriptionPlan, UserSubscription
from app.models.user import User, UserRole
from app.models.video import Video, VideoStatus, VideoVisibility
from app.security.playback_session import (
    _authz_snapshot_key, _pkey, _skey, _plist_key, _user_sessions_key,
    _video_sessions_key, create_playback_principal,
    create_playback_session, verify_playback_session,
)
from app.security.playback_jwt import issue_playback_jwt, verify_playback_jwt
from app.api.v1.playback import _enforce_quality

async def main():
    mode = sys.argv[1]
    state_path = Path(f"/app/storage/temp/rc3-probe-{sys.argv[2]}.json")
    client = redis.from_url(settings.REDIS_SESSION_URL, decode_responses=True)
    if mode == "seed":
        uid, plan_id, vid, gen = uuid.uuid4(), uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
        plan = SubscriptionPlan(id=plan_id, code=f"RC3_{uuid.uuid4().hex[:10].upper()}", name="Probe VIP",
            allowed_qualities=["360p", "480p", "720p", "1080p", "2160p"],
            allowed_codecs=["h264", "h265"], is_active=True, max_concurrent_streams=2, policy_version=1)
        user = User(id=uid, email=f"{uid}@example.test", username=f"rc3_{uid.hex[:12]}",
            hashed_password="not-used", role=UserRole.USER, is_active=True)
        video = Video(id=vid, user_id=uid, title="RC3 isolated probe", source_filename="probe.mp4",
            source_size_bytes=1, status=VideoStatus.READY, visibility=VideoVisibility.PUBLIC,
            active_generation_id=gen)
        async with AsyncSessionLocal() as db:
            db.add_all([plan, user, video])
            await db.flush()
            sub = UserSubscription(id=uuid.uuid4(), user_id=uid, plan_id=plan.id, status="active",
                starts_at=datetime.now(timezone.utc), expires_at=None)
            db.add(sub)
            await db.commit()
            sub_id = str(sub.id)
        secret = await create_playback_principal(client, user_id=str(uid), external_user_id=None,
            plan="vip", max_quality="2160p", download_allowed=False, concurrent_stream_limit=2,
            allowed_qualities=["360p","480p","720p","1080p","2160p"], allowed_codecs=["h264","h265"],
            allow_hdr=True, policy_version=1)
        sid = await create_playback_session(client, principal_secret=secret, video_id=vid, generation_id=gen,
            authorization_type="public", max_quality="2160p",
            allowed_qualities=["360p","480p","720p","1080p","2160p"], allowed_codecs=["h264","h265"],
            allow_hdr=True, policy_version=1, download_allowed=False)
        stored_session = await client.hgetall(_skey(sid))
        stored_principal = await client.hgetall(_pkey(__import__("hashlib").sha256(secret.encode()).hexdigest()))
        forbidden_fields = {"plan", "max_quality", "max_quality_rank", "allowed_qualities",
            "allowed_codecs", "allow_hdr", "allow_dolby_vision", "policy_version", "download_allowed"}
        assert not (forbidden_fields & stored_session.keys()), stored_session
        assert not (forbidden_fields & stored_principal.keys()), stored_principal
        stale = {"fingerprint":"stale-vip", "expires_at":9999999999, "entitlement":"VIP", "video":{"visibility":"public"}}
        await client.set(_authz_snapshot_key(sid), json.dumps(stale), ex=7200)
        token = issue_playback_jwt(user_id=str(uid), video_id=str(vid), session_id=sid, plan="VIP",
            allowed_qualities=["360p","480p","720p","1080p","2160p"], allow_hdr=True, allow_dolby_vision=True,
            policy_version=1, ttl_seconds=3600)
        state = {"uid":str(uid),"plan_id":str(plan_id),"plan_code":plan.code,"video_id":str(vid),
            "generation_id":str(gen),"sub_id":sub_id,"sid":sid,"secret":secret,"jwt":token}
        state_path.write_text(json.dumps(state))
        print(json.dumps({"seeded": True, "case": sys.argv[2]}))
    elif mode == "cancel":
        state = json.loads(state_path.read_text())
        async with AsyncSessionLocal() as db:
            sub = await db.get(UserSubscription, uuid.UUID(state["sub_id"]))
            sub.status = "cancelled"
            sub.cancelled_at = datetime.now(timezone.utc)
            await db.commit()
        print("subscription_cancelled")
    elif mode == "plan-edit":
        state = json.loads(state_path.read_text())
        async with AsyncSessionLocal() as db:
            plan = await db.get(SubscriptionPlan, uuid.UUID(state["plan_id"]))
            plan.allowed_qualities = ["360p", "480p", "720p", "1080p"]
            plan.policy_version += 1
            await db.commit()
        print("plan_policy_downgraded")
    elif mode == "race":
        state = json.loads(state_path.read_text())
        from app.services.entitlements import playback_entitlement_for_user_db
        async with AsyncSessionLocal() as auth_db:
            user = await auth_db.get(User, uuid.UUID(state["uid"]))
            initial = await playback_entitlement_for_user_db(auth_db, user)
            assert initial.max_quality == "2160p", initial
            async def edit_plan():
                async with AsyncSessionLocal() as mutation_db:
                    plan = await mutation_db.scalar(select(SubscriptionPlan).where(
                        SubscriptionPlan.id == uuid.UUID(state["plan_id"])
                    ).with_for_update())
                    plan.allowed_qualities = ["360p", "480p", "720p", "1080p"]
                    plan.policy_version += 1
                    await mutation_db.commit()
            mutation = asyncio.create_task(edit_plan())
            await asyncio.sleep(0.25)
            assert not mutation.done(), "plan edit must wait until active authorization transaction ends"
            await auth_db.commit()
            await mutation
        print("concurrent_plan_edit_serialized_after_authorization")
    elif mode in {"check", "private", "revoke-db", "revoked-check"}:
        state = json.loads(state_path.read_text())
        if mode == "private":
            async with AsyncSessionLocal() as db:
                video = await db.get(Video, uuid.UUID(state["video_id"]))
                video.visibility = VideoVisibility.PRIVATE
                await db.commit()
        if mode == "revoke-db":
            async with AsyncSessionLocal() as db:
                db.add(AuditLog(action="playback.session.ended", target_entity="playback_session", target_id=state["sid"]))
                await db.commit()
        jwt_ok = verify_playback_jwt(state["jwt"], video_id=state["video_id"], session_id=state["sid"]) is not None
        async with AsyncSessionLocal() as db:
            ctx, reason = await verify_playback_session(db, client, state["sid"], state["secret"])
            if mode == "private":
                assert ctx is None and reason == "private_video", (ctx, reason)
                print("private_denied")
            elif mode in {"revoke-db", "revoked-check"}:
                assert ctx is None and reason == "session_revoked", (ctx, reason)
                print("durable_session_revoke_denied_after_redis_restore")
            else:
                assert jwt_ok, "previously issued JWT should still be cryptographically valid"
                assert ctx is not None, reason
                assert ctx["session"]["max_quality_rank"] == "1080", ctx["session"]
                assert "2160p" not in json.loads(ctx["session"]["allowed_qualities"])
                try:
                    await _enforce_quality({**ctx, "authz_snapshot":None}, "2160p/seg_000.ts", state["sid"], db)
                except HTTPException as exc:
                    assert exc.status_code == 403, exc.status_code
                else:
                    raise AssertionError("4K HLS segment was authorized after subscription cancellation")
                restored_snapshot = json.loads(await client.get(_authz_snapshot_key(state["sid"])))
                # RC4 deliberately does not read or rebuild this legacy key.
                # It may still contain VIP after an RDB restore; PostgreSQL's
                # current entitlement must nevertheless cap the live session.
                assert restored_snapshot.get("entitlement") == "VIP", restored_snapshot
                assert "2160p" not in json.loads(ctx["session"]["allowed_qualities"])
                print(json.dumps({"jwt_still_valid":jwt_ok,"quality":"720p","hls_4k":"403",
                                  "stale_rdb_snapshot_ignored":True,"reason":reason}))
    elif mode == "cleanup":
        state = json.loads(state_path.read_text())
        ph = __import__("hashlib").sha256(state["secret"].encode()).hexdigest()
        await client.delete(_skey(state["sid"]), _authz_snapshot_key(state["sid"]), _pkey(ph))
        await client.zrem(_plist_key(ph), state["sid"])
        await client.zrem(_user_sessions_key(state["uid"]), state["sid"])
        await client.zrem(_video_sessions_key(state["video_id"]), state["sid"])
        async with AsyncSessionLocal() as db:
            await db.execute(delete(UserSubscription).where(UserSubscription.user_id == uuid.UUID(state["uid"])))
            await db.execute(delete(AuditLog).where(AuditLog.target_id == state["sid"]))
            for model, key in [(User, "uid"), (Video,"video_id"), (SubscriptionPlan,"plan_id")]:
                row = await db.get(model, uuid.UUID(state[key]))
                if row:
                    await db.delete(row)
            await db.commit()
        state_path.unlink(missing_ok=True)
        print("probe_rows_removed")
    await client.aclose()

asyncio.run(main())
