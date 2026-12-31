"""Manage private S3/R2 nodes, replication, backups and estimated costs."""
import asyncio
import json
import uuid
from datetime import datetime, timezone
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field, SecretStr, field_validator
from sqlalchemy import select, func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.models.setting import SystemSetting
from app.models.storage import StorageNode, StorageReplica, StorageJob, StorageTraffic, StorageBackup, utcnow
from app.models.user import User
from app.models.video import Video, VideoStatus
from app.security.auth import Permission, require_permission, record_audit_log
from app.security.csrf import check_csrf_protection
from app.services.object_storage import seal_config, open_config, s3_client

router = APIRouter(prefix="/admin/object-storage", tags=["Object storage"],
    dependencies=[Depends(require_permission(Permission.SYSTEM_READ)), Depends(check_csrf_protection)])
write_access = require_permission(Permission.SETTINGS_WRITE)
POLICY_KEY = "storage_replication_policy"
GIB = 1024**3


def https_url(value, origin_only=False):
    p = urlsplit(value)
    if p.scheme != "https" or not p.hostname or p.username or p.password or p.query or p.fragment:
        raise ValueError("An HTTPS URL without credentials, query or fragment is required")
    if origin_only and p.path not in ("", "/"):
        raise ValueError("Endpoint must be an HTTPS origin")
    return value.rstrip("/")


class NodeInput(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    endpoint: str
    bucket: str = Field(min_length=3, max_length=63, pattern=r"^[a-z0-9][a-z0-9.-]+[a-z0-9]$")
    region: str = Field(default="auto", min_length=1, max_length=64)
    access_key: SecretStr
    secret_key: SecretStr
    enabled: bool = True
    capacity_gib: float | None = Field(default=None, gt=0, le=100000000)
    storage_cost_gib_month: float = Field(default=0, ge=0, le=100000)
    origin_cost_gib: float = Field(default=0, ge=0, le=100000)
    cdn_cost_gib: float = Field(default=0, ge=0, le=100000)
    cdn_base: str | None = None
    cdn_key_id: str | None = Field(default=None, max_length=128)
    cdn_private_key: SecretStr | None = None

    @field_validator("endpoint")
    @classmethod
    def endpoint_url(cls, v):
        return https_url(v, True)

    @field_validator("cdn_base")
    @classmethod
    def cdn_url(cls, v):
        return https_url(v) if v else None

    def config(self):
        cfg = {"endpoint": self.endpoint, "bucket": self.bucket, "region": self.region,
               "access_key": self.access_key.get_secret_value(), "secret_key": self.secret_key.get_secret_value(),
               "cdn_base": self.cdn_base, "cdn_key_id": self.cdn_key_id,
               "cdn_private_key": self.cdn_private_key.get_secret_value() if self.cdn_private_key else None}
        if not cfg["access_key"] or not cfg["secret_key"]:
            raise ValueError("Storage credentials are required")
        if any(cfg.get(k) for k in ("cdn_base", "cdn_key_id", "cdn_private_key")):
            if not all(cfg.get(k) for k in ("cdn_base", "cdn_key_id", "cdn_private_key")):
                raise ValueError("All CDN signing settings are required")
            from cryptography.hazmat.primitives import serialization
            from cryptography.hazmat.primitives.asymmetric import rsa
            key = serialization.load_pem_private_key(cfg["cdn_private_key"].encode(), password=None)
            if not isinstance(key, rsa.RSAPrivateKey) or key.key_size < 2048:
                raise ValueError("A 2048-bit or stronger RSA signing key is required")
        return cfg


class ReplicationPolicy(BaseModel):
    auto_primary: bool = False
    database_backup: bool = False
    backup_node_id: uuid.UUID | None = None


class CopyRequest(BaseModel):
    video_id: uuid.UUID
    node_id: uuid.UUID
    prefer: bool = True
    evict_local: bool = False


def public_node(node, used=0):
    cfg = open_config(node.encrypted_config)
    return {"id": str(node.id), "name": node.name, "enabled": node.enabled,
            "endpoint": cfg["endpoint"], "bucket": cfg["bucket"], "region": cfg.get("region"),
            "cdn_base": cfg.get("cdn_base"), "cdn_key_id": cfg.get("cdn_key_id"), "capacity_bytes": node.capacity_bytes, "used_bytes": used,
            "storage_cost_gib_month": node.storage_cost_gib_month, "origin_cost_gib": node.origin_cost_gib,
            "cdn_cost_gib": node.cdn_cost_gib}


async def audit(db, actor, action, target):
    await record_audit_log(db=db, user_id=actor.id, action=action, target_entity="object_storage",
                           target_id=str(target), commit=True)


@router.get("")
async def summary(response: Response, db: AsyncSession = Depends(get_db)):
    response.headers["Cache-Control"] = "no-store"
    nodes = (await db.scalars(select(StorageNode).order_by(StorageNode.name))).all()
    replicas = (await db.scalars(select(StorageReplica))).all()
    today = datetime.now(timezone.utc).date()
    traffic_rows = (await db.scalars(select(StorageTraffic).where(
        StorageTraffic.day >= today.replace(day=1)))).all()
    backups = (await db.scalars(select(StorageBackup).order_by(StorageBackup.day.desc()))).all()
    result = []
    for node in nodes:
        used = sum(r.total_bytes for r in replicas if r.node_id == node.id) + sum(b.size for b in backups if b.node_id == node.id and b.status == "COMPLETE")
        origin = sum(t.bytes for t in traffic_rows if t.node_id == node.id and t.kind == "origin_read")
        cdn = sum(t.bytes for t in traffic_rows if t.node_id == node.id and t.kind == "cdn_estimate")
        item = public_node(node, used)
        item.update({"month_origin_read_bytes": origin, "month_cdn_estimate_bytes": cdn,
            "estimated_usd": round(used/GIB*node.storage_cost_gib_month + origin/GIB*node.origin_cost_gib
                                   + cdn/GIB*node.cdn_cost_gib, 4)})
        result.append(item)
    jobs = (await db.scalars(select(StorageJob).order_by(StorageJob.created_at.desc()).limit(100))).all()
    row = await db.get(SystemSetting, POLICY_KEY)
    policy = json.loads(row.value) if row else {"auto_primary": False, "backup_node_id": None, "database_backup": False}
    return {"nodes": result, "policy": policy, "backups": [
        {"day": b.day, "node_id": str(b.node_id), "status": b.status, "size": b.size,
         "object_key": b.object_key, "sha256": b.sha256, "error": b.error} for b in backups[:30]], "jobs": [
        {"id": str(j.id), "video_id": str(j.video_id), "node_id": str(j.node_id), "status": j.status,
         "error": j.error, "evict_local": j.evict_local, "updated_at": j.updated_at} for j in jobs]}


@router.post("/nodes")
async def create_node(payload: NodeInput, actor: User = Depends(write_access), db: AsyncSession = Depends(get_db)):
    try:
        cfg = payload.config()
    except (ValueError, TypeError):
        raise HTTPException(400, "Invalid storage or CDN credentials")
    node = StorageNode(name=payload.name, encrypted_config=seal_config(cfg), enabled=payload.enabled,
        capacity_bytes=int(payload.capacity_gib * GIB) if payload.capacity_gib else None,
        storage_cost_gib_month=payload.storage_cost_gib_month, origin_cost_gib=payload.origin_cost_gib,
        cdn_cost_gib=payload.cdn_cost_gib)
    db.add(node)
    try:
        await db.flush()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(409, "Node name already exists")
    await audit(db, actor, "STORAGE_NODE_CREATED", node.id)
    return public_node(node)


@router.post("/nodes/{node_id}/test")
async def test_node(node_id: uuid.UUID, actor: User = Depends(write_access), db: AsyncSession = Depends(get_db)):
    node = await db.get(StorageNode, node_id)
    if not node:
        raise HTTPException(404, "Node not found")
    cfg = open_config(node.encrypted_config)
    def probe():
        client = s3_client(cfg)
        try:
            client.head_bucket(Bucket=cfg["bucket"])
        finally:
            client.close()
    try:
        await asyncio.to_thread(probe)
    except Exception:
        raise HTTPException(502, "Storage connection failed")
    await audit(db, actor, "STORAGE_NODE_TESTED", node.id)
    return {"ok": True}


@router.patch("/nodes/{node_id}")
async def set_node_enabled(node_id: uuid.UUID, enabled: bool, actor: User = Depends(write_access),
                           db: AsyncSession = Depends(get_db)):
    node = await db.get(StorageNode, node_id)
    if not node:
        raise HTTPException(404, "Node not found")
    if not enabled and await db.scalar(select(func.count()).select_from(StorageBackup).where(StorageBackup.node_id == node_id)):
        raise HTTPException(409, "A node with backups cannot be disabled")
    if not enabled and await db.scalar(select(func.count()).select_from(StorageReplica).where(StorageReplica.node_id == node_id)):
        raise HTTPException(409, "A node with verified replicas cannot be disabled")
    if not enabled and await db.scalar(select(func.count()).select_from(StorageJob).where(
            StorageJob.node_id == node_id, StorageJob.status.in_(["PENDING", "RUNNING"]))):
        raise HTTPException(409, "Node has active transfers")
    node.enabled = enabled
    await audit(db, actor, "STORAGE_NODE_UPDATED", node_id)
    return {"enabled": enabled}


@router.put("/policy")
async def update_policy(payload: ReplicationPolicy, actor: User = Depends(write_access), db: AsyncSession = Depends(get_db)):
    if payload.database_backup and not payload.backup_node_id:
        raise HTTPException(400, "A backup node is required for database backups")
    if payload.backup_node_id:
        node = await db.get(StorageNode, payload.backup_node_id)
        if not node or not node.enabled:
            raise HTTPException(400, "An enabled backup node is required")
    row = await db.get(SystemSetting, POLICY_KEY)
    value = payload.model_dump_json()
    if row:
        row.value = value
    else:
        db.add(SystemSetting(key=POLICY_KEY, value=value, description="Automatic storage replication policy"))
    await audit(db, actor, "STORAGE_POLICY_UPDATED", POLICY_KEY)
    return json.loads(value)


@router.post("/copies")
async def copy_video(payload: CopyRequest, actor: User = Depends(write_access), db: AsyncSession = Depends(get_db)):
    video = await db.get(Video, payload.video_id)
    node = await db.get(StorageNode, payload.node_id)
    if not video or video.trashed_at or video.status != VideoStatus.READY or not video.active_generation_id:
        raise HTTPException(400, "A published video generation is required")
    if not node or not node.enabled:
        raise HTTPException(400, "An enabled storage node is required")
    job = await db.scalar(select(StorageJob).where(StorageJob.video_id == video.id,
        StorageJob.generation_id == video.active_generation_id, StorageJob.node_id == node.id).with_for_update())
    if job and job.status in ("PENDING", "RUNNING"):
        raise HTTPException(409, "Transfer already active")
    if not job:
        job = StorageJob(video_id=video.id, generation_id=video.active_generation_id, node_id=node.id)
        db.add(job)
    job.status, job.error, job.prefer, job.evict_local = "PENDING", None, payload.prefer, payload.evict_local
    job.updated_at = utcnow()
    try:
        await db.flush()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(409, "Transfer already exists")
    await audit(db, actor, "STORAGE_COPY_QUEUED", job.id)
    return {"id": str(job.id), "status": job.status}


@router.get("/videos")
async def available_videos(db: AsyncSession = Depends(get_db)):
    rows = (await db.execute(select(Video.id, Video.title).where(Video.status == VideoStatus.READY,
        Video.trashed_at.is_(None), Video.active_generation_id.is_not(None)).order_by(Video.title).limit(500))).all()
    return [{"id": str(i), "title": title} for i, title in rows]


class NodePatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    access_key: SecretStr | None = None
    secret_key: SecretStr | None = None
    capacity_gib: float | None = Field(default=None, gt=0, le=100000000)
    storage_cost_gib_month: float | None = Field(default=None, ge=0, le=100000)
    origin_cost_gib: float | None = Field(default=None, ge=0, le=100000)
    cdn_cost_gib: float | None = Field(default=None, ge=0, le=100000)
    cdn_base: str | None = None
    cdn_key_id: str | None = None
    cdn_private_key: SecretStr | None = None

    @field_validator("cdn_base")
    @classmethod
    def cdn_url(cls, v):
        return https_url(v) if v else None


@router.put("/nodes/{node_id}")
async def update_node(node_id: uuid.UUID, payload: NodePatch, actor: User = Depends(write_access),
                      db: AsyncSession = Depends(get_db)):
    node = await db.get(StorageNode, node_id)
    if not node:
        raise HTTPException(404, "Node not found")
    cfg = open_config(node.encrypted_config)
    changes = payload.model_dump(exclude_unset=True)
    for key in ("access_key", "secret_key", "cdn_private_key"):
        if key in changes and changes[key] is not None:
            changes[key] = getattr(payload, key).get_secret_value()
    merged = {**cfg, **{k: v for k, v in changes.items() if k in
              ("access_key", "secret_key", "cdn_base", "cdn_key_id", "cdn_private_key")}}
    try:
        validated = NodeInput(name=node.name, **merged).config()
    except (ValueError, TypeError):
        raise HTTPException(400, "Invalid storage or CDN credentials")
    if any(merged.get(k) != cfg.get(k) for k in ("access_key", "secret_key")):
        def probe():
            client = s3_client(validated)
            try:
                client.head_bucket(Bucket=validated["bucket"])
            finally:
                client.close()
        try:
            await asyncio.to_thread(probe)
        except Exception:
            raise HTTPException(502, "New credentials could not access the bucket")
    if changes.get("name"):
        node.name = changes["name"]
    if "capacity_gib" in changes:
        node.capacity_bytes = int(changes["capacity_gib"] * GIB) if changes["capacity_gib"] else None
    for key in ("storage_cost_gib_month", "origin_cost_gib", "cdn_cost_gib"):
        if changes.get(key) is not None:
            setattr(node, key, changes[key])
    node.encrypted_config = seal_config(validated)
    try:
        await db.flush()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(409, "Node name already exists")
    await audit(db, actor, "STORAGE_NODE_UPDATED", node_id)
    return public_node(node)


@router.post("/jobs/{job_id}/retry")
async def retry_job(job_id: uuid.UUID, actor: User = Depends(write_access), db: AsyncSession = Depends(get_db)):
    job = await db.scalar(select(StorageJob).where(StorageJob.id == job_id).with_for_update())
    if not job or job.status != "FAILED":
        raise HTTPException(409, "Only failed transfers can be retried")
    job.status, job.error, job.updated_at = "PENDING", None, utcnow()
    await audit(db, actor, "STORAGE_COPY_RETRIED", job_id)
    return {"status": "PENDING"}
