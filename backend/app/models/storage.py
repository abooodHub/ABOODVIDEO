"""Storage nodes, verified replicas, transfer jobs and metered origin traffic."""
import uuid
from datetime import datetime, timezone
from sqlalchemy import String, Text, Boolean, BigInteger, Float, Integer, DateTime, ForeignKey, UniqueConstraint, Date
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column
from app.models.base import Base


def utcnow():
    return datetime.now(timezone.utc)


class StorageNode(Base):
    __tablename__ = "storage_nodes"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    encrypted_config: Mapped[str] = mapped_column(Text)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    capacity_bytes: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    storage_cost_gib_month: Mapped[float] = mapped_column(Float, default=0)
    origin_cost_gib: Mapped[float] = mapped_column(Float, default=0)
    cdn_cost_gib: Mapped[float] = mapped_column(Float, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class StorageReplica(Base):
    __tablename__ = "storage_replicas"
    __table_args__ = (UniqueConstraint("video_id", "generation_id", "node_id"),)
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    video_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("videos.id", ondelete="CASCADE"), index=True)
    generation_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    node_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("storage_nodes.id"))
    meta_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    key_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    total_bytes: Mapped[int] = mapped_column(BigInteger, default=0)
    local_evicted: Mapped[bool] = mapped_column(Boolean, default=False)
    preferred: Mapped[bool] = mapped_column(Boolean, default=False)
    verified_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class StorageObject(Base):
    __tablename__ = "storage_objects"
    __table_args__ = (UniqueConstraint("replica_id", "path"),)
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    replica_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("storage_replicas.id", ondelete="CASCADE"), index=True)
    path: Mapped[str] = mapped_column(String(768))
    size: Mapped[int] = mapped_column(BigInteger)
    sha256: Mapped[str] = mapped_column(String(64))


class StorageJob(Base):
    __tablename__ = "storage_jobs"
    __table_args__ = (UniqueConstraint("video_id", "generation_id", "node_id"),)
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    video_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("videos.id", ondelete="CASCADE"), index=True)
    generation_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    node_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("storage_nodes.id"))
    status: Mapped[str] = mapped_column(String(20), default="PENDING", index=True)
    evict_local: Mapped[bool] = mapped_column(Boolean, default=False)
    prefer: Mapped[bool] = mapped_column(Boolean, default=True)
    error: Mapped[str | None] = mapped_column(String(200), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class StorageTraffic(Base):
    __tablename__ = "storage_traffic"
    __table_args__ = (UniqueConstraint("node_id", "day", "kind"),)
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    node_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("storage_nodes.id"))
    day: Mapped[object] = mapped_column(Date)
    kind: Mapped[str] = mapped_column(String(20))
    bytes: Mapped[int] = mapped_column(BigInteger, default=0)

class StorageBackup(Base):
    __tablename__ = "storage_backups"
    __table_args__ = (UniqueConstraint("node_id", "day"),)
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    node_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("storage_nodes.id"))
    day: Mapped[object] = mapped_column(Date)
    object_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    size: Mapped[int] = mapped_column(BigInteger, default=0)
    sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="RUNNING")
    error: Mapped[str | None] = mapped_column(String(200), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
