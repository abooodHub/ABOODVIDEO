"""Administrator authenticator enrollment and account session management."""
import json
from datetime import datetime, timezone
from uuid import UUID

from cryptography.fernet import InvalidToken
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from redis.exceptions import RedisError
from sqlalchemy import select, delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.auth import issue_login_session
from app.core.config import settings
from app.core.database import get_db
from app.core.network import get_real_client_ip
from app.core.redis import get_cache_client
from app.models.session import UserSession
from app.models.user import User, UserRole
from app.security.auth import get_current_user, record_audit_log, check_login_rate_limit, record_failed_login_attempt
from app.security.csrf import check_csrf_protection
from app.security.hashing import verify_password
from app.security.tokens import hash_token
from app.security.totp import cipher, new_secret, encrypt_secret, decrypt_secret, verify_counter, recovery_codes, recovery_hash, provisioning_uri

router = APIRouter(prefix="/auth/security", tags=["Account Security"])


class PasswordProof(BaseModel):
    password: str = Field(min_length=1, max_length=256)


class EnrollmentProof(BaseModel):
    pending: str = Field(min_length=1, max_length=2048)
    code: str = Field(min_length=6, max_length=6)


class FactorProof(BaseModel):
    code: str = Field(min_length=6, max_length=32)


class DisableProof(PasswordProof):
    code: str = Field(min_length=6, max_length=32)


class ChallengeProof(FactorProof):
    challenge: str = Field(min_length=20, max_length=128)


def admin_only(user):
    if user.role not in (UserRole.ADMIN, UserRole.OWNER):
        raise HTTPException(403, "Administrator access required")


async def locked_user(db, user_id):
    return await db.scalar(select(User).where(User.id == user_id).with_for_update().execution_options(populate_existing=True))


def consume_factor(user, code):
    if not user.totp_secret:
        return False
    counter = verify_counter(decrypt_secret(user.totp_secret), code, user.totp_counter)
    if counter is not None:
        user.totp_counter = counter
        return True
    digest = recovery_hash(code)
    hashes = list(user.totp_recovery_hashes or [])
    if digest in hashes:
        hashes.remove(digest)
        user.totp_recovery_hashes = hashes
        return True
    return False


async def audit(db, request, user, action):
    await record_audit_log(db=db, action=action, user_id=user.id, request=request,
                           target_entity="user", target_id=str(user.id), commit=True)


async def revoke_others(db, request, user):
    token = request.cookies.get(settings.SESSION_COOKIE_NAME, "")
    await db.execute(delete(UserSession).where(UserSession.user_id == user.id, UserSession.token_hash != hash_token(token)))


@router.get("")
async def security_status(response: Response, user: User = Depends(get_current_user)):
    admin_only(user)
    response.headers["Cache-Control"] = "no-store"
    return {"enabled": bool(user.totp_secret), "recovery_remaining": len(user.totp_recovery_hashes or [])}


@router.post("/enroll", dependencies=[Depends(check_csrf_protection)])
async def enroll(payload: PasswordProof, request: Request, response: Response, user: User = Depends(get_current_user)):
    admin_only(user)
    await check_login_rate_limit(request, username=user.username)
    if not verify_password(payload.password, user.hashed_password):
        await record_failed_login_attempt(request, username=user.username)
        raise HTTPException(401, "Invalid password")
    if user.totp_secret:
        raise HTTPException(409, "Authenticator already enabled")
    secret = new_secret()
    pending = cipher().encrypt(json.dumps({"user": str(user.id), "secret": secret}).encode()).decode()
    response.headers["Cache-Control"] = "no-store"
    return {"secret": secret, "uri": provisioning_uri(secret, user.username), "pending": pending}


@router.post("/confirm", dependencies=[Depends(check_csrf_protection)])
async def confirm(payload: EnrollmentProof, request: Request, response: Response,
                  user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    admin_only(user)
    await check_login_rate_limit(request, username=user.username)
    user = await locked_user(db, user.id)
    if user.totp_secret:
        raise HTTPException(409, "Authenticator already enabled")
    try:
        data = json.loads(cipher().decrypt(payload.pending.encode(), ttl=600))
        if data["user"] != str(user.id):
            raise ValueError()
        counter = verify_counter(data["secret"], payload.code)
        if counter is None:
            raise ValueError()
    except (InvalidToken, ValueError, KeyError, TypeError):
        await record_failed_login_attempt(request, username=user.username)
        raise HTTPException(400, "Invalid or expired enrollment code")
    codes = recovery_codes()
    user.totp_secret = encrypt_secret(data["secret"])
    user.totp_counter = counter
    user.totp_recovery_hashes = [recovery_hash(code) for code in codes]
    await revoke_others(db, request, user)
    await audit(db, request, user, "ADMIN_2FA_ENABLED")
    response.headers["Cache-Control"] = "no-store"
    return {"recovery_codes": codes}


@router.post("/disable", dependencies=[Depends(check_csrf_protection)])
async def disable(payload: DisableProof, request: Request, user: User = Depends(get_current_user),
                  db: AsyncSession = Depends(get_db)):
    admin_only(user)
    await check_login_rate_limit(request, username=user.username)
    user = await locked_user(db, user.id)
    if not verify_password(payload.password, user.hashed_password) or not consume_factor(user, payload.code):
        await record_failed_login_attempt(request, username=user.username)
        raise HTTPException(401, "Invalid credentials")
    user.totp_secret = None
    user.totp_counter = None
    user.totp_recovery_hashes = None
    await revoke_others(db, request, user)
    await audit(db, request, user, "ADMIN_2FA_DISABLED")
    return {"success": True}


@router.post("/challenge")
async def challenge(payload: ChallengeProof, request: Request, response: Response, db: AsyncSession = Depends(get_db)):
    await check_login_rate_limit(request)
    try:
        uid = await get_cache_client().getdel("admin:totp:challenge:" + hash_token(payload.challenge))
    except RedisError:
        raise HTTPException(503, "Authentication service unavailable")
    if not uid:
        raise HTTPException(401, "Challenge expired. Sign in again.")
    user = await locked_user(db, UUID(uid))
    if not user or not user.is_active or user.role == UserRole.BANNED or not consume_factor(user, payload.code):
        await record_failed_login_attempt(request, username=user.username if user else None)
        await record_audit_log(db=db, action="ADMIN_2FA_FAILED", request=request,
                               user_id=user.id if user else None, commit=True)
        raise HTTPException(401, "Invalid authenticator code")
    await record_audit_log(db=db, action="ADMIN_2FA_VERIFIED", request=request, user_id=user.id)
    return await issue_login_session(user, request, response, db)


@router.get("/sessions")
async def list_sessions(request: Request, response: Response, user: User = Depends(get_current_user),
                        db: AsyncSession = Depends(get_db)):
    current = hash_token(request.cookies.get(settings.SESSION_COOKIE_NAME, ""))
    sessions = (await db.scalars(select(UserSession).where(
        UserSession.user_id == user.id, UserSession.expires_at > datetime.now(timezone.utc)
    ).order_by(UserSession.created_at.desc()))).all()
    response.headers["Cache-Control"] = "no-store"
    return [{"id": str(s.id), "device": s.user_agent or "", "ip": s.ip_address,
             "created_at": s.created_at, "expires_at": s.expires_at, "current": s.token_hash == current}
            for s in sessions]


@router.delete("/sessions/{session_id}", dependencies=[Depends(check_csrf_protection)])
async def revoke_session(session_id: UUID, request: Request, user: User = Depends(get_current_user),
                         db: AsyncSession = Depends(get_db)):
    session = await db.scalar(select(UserSession).where(UserSession.id == session_id, UserSession.user_id == user.id))
    if not session:
        raise HTTPException(404, "Session not found")
    if session.token_hash == hash_token(request.cookies.get(settings.SESSION_COOKIE_NAME, "")):
        raise HTTPException(400, "Use logout for the current session")
    await db.delete(session)
    await audit(db, request, user, "ACCOUNT_SESSION_REVOKED")
    return {"success": True}
