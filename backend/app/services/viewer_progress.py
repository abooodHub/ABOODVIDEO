"""Resume positions bound to verified playback identities."""
import hashlib
import hmac
import re
import time
import uuid
from datetime import datetime, timezone

from sqlalchemy import select, tuple_
from sqlalchemy.dialects.postgresql import insert

from app.core.config import settings
from app.models.viewing_insights import ViewerProgress


def viewer_key(session):
    """Anonymous and preview sessions never share progress across devices."""
    user_id = session.get("user_id", "")
    try:
        identity = "local:" + str(uuid.UUID(user_id))
    except (ValueError, TypeError, AttributeError):
        provider = session.get("external_identity_provider", "")
        subject = session.get("external_identity_subject", "")
        match = re.fullmatch(r"([0-9]+):([0-9]+):(360p|480p|720p|1080p|1440p|2160p)", subject)
        if provider != "ok-donghua:embed" or not match or int(match[2]) <= time.time():
            return None
        identity = "ok-donghua:" + match[1]
    return hmac.new(settings.SECRET_KEY.encode(), ("viewer-progress-v1:" + identity).encode(),
                    hashlib.sha256).hexdigest()


async def get_progress(db, session, video_id):
    key = viewer_key(session)
    if not key:
        return {"enabled": False, "progress": None}
    row = await db.get(ViewerProgress, (key, video_id))
    progress = None
    if row and 5 < row.position < row.duration - 15:
        progress = {"position": row.position, "duration": row.duration, "updated_at": row.updated_at.isoformat()}
    return {"enabled": True, "progress": progress}


async def save_progress(db, session, sid, video, position, duration, sequence):
    key = viewer_key(session)
    if not key:
        return {"enabled": False}
    source = float(video.source_duration_seconds or 0)
    if source > 0 and abs(source - duration) > max(10, source * .05):
        raise ValueError("Duration does not match video")
    if not 0 <= position <= duration or not 0 < duration <= 604800:
        raise ValueError("Invalid playback position")
    started = int(session.get("created_at") or 0)
    if started <= 0:
        return {"enabled": False}
    session_key = hashlib.sha256(sid.encode()).hexdigest()
    values = dict(viewer_key=key, video_id=video.id, position=position, duration=duration,
                  session_started_at=started, session_key=session_key, sequence=sequence,
                  updated_at=datetime.now(timezone.utc))
    stmt = insert(ViewerProgress).values(**values)
    excluded = stmt.excluded
    stmt = stmt.on_conflict_do_update(index_elements=["viewer_key", "video_id"],
        set_={k: getattr(excluded, k) for k in values if k not in ("viewer_key", "video_id")},
        where=tuple_(ViewerProgress.session_started_at, ViewerProgress.session_key, ViewerProgress.sequence) <
              tuple_(excluded.session_started_at, excluded.session_key, excluded.sequence))
    await db.execute(stmt)
    await db.commit()
    return {"enabled": True}
