"""Add S3-compatible storage nodes and verified replication."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0023_storage_replicas"
down_revision = "0022_admin_totp"
branch_labels = None
depends_on = None

def upgrade():
    u = postgresql.UUID(as_uuid=True)
    ts = sa.DateTime(timezone=True)
    op.create_table("storage_nodes",
        sa.Column("id", u, primary_key=True), sa.Column("name", sa.String(100), nullable=False, unique=True),
        sa.Column("encrypted_config", sa.Text(), nullable=False), sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("capacity_bytes", sa.BigInteger()), sa.Column("storage_cost_gib_month", sa.Float(), nullable=False), sa.Column("origin_cost_gib", sa.Float(), nullable=False),
        sa.Column("cdn_cost_gib", sa.Float(), nullable=False), sa.Column("created_at", ts, nullable=False))
    op.create_table("storage_replicas",
        sa.Column("id", u, primary_key=True), sa.Column("video_id", u, sa.ForeignKey("videos.id", ondelete="CASCADE"), nullable=False),
        sa.Column("generation_id", u, nullable=False), sa.Column("node_id", u, sa.ForeignKey("storage_nodes.id"), nullable=False),
        sa.Column("meta_sha256", sa.String(64)), sa.Column("local_evicted", sa.Boolean(), nullable=False), sa.Column("key_sha256", sa.String(64)), sa.Column("total_bytes", sa.BigInteger(), nullable=False), sa.Column("preferred", sa.Boolean(), nullable=False),
        sa.Column("verified_at", ts, nullable=False), sa.UniqueConstraint("video_id", "generation_id", "node_id"))
    op.create_index("ix_storage_replicas_video_id", "storage_replicas", ["video_id"])
    op.create_table("storage_objects",
        sa.Column("id", u, primary_key=True), sa.Column("replica_id", u, sa.ForeignKey("storage_replicas.id", ondelete="CASCADE"), nullable=False),
        sa.Column("path", sa.String(768), nullable=False), sa.Column("size", sa.BigInteger(), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False), sa.UniqueConstraint("replica_id", "path"))
    op.create_index("ix_storage_objects_replica_id", "storage_objects", ["replica_id"])
    op.create_table("storage_jobs",
        sa.Column("id", u, primary_key=True), sa.Column("video_id", u, sa.ForeignKey("videos.id", ondelete="CASCADE"), nullable=False),
        sa.Column("generation_id", u, nullable=False), sa.Column("node_id", u, sa.ForeignKey("storage_nodes.id"), nullable=False),
        sa.Column("status", sa.String(20), nullable=False), sa.Column("evict_local", sa.Boolean(), nullable=False),
        sa.Column("prefer", sa.Boolean(), nullable=False), sa.Column("error", sa.String(200)),
        sa.Column("updated_at", ts, nullable=False), sa.Column("created_at", ts, nullable=False),
        sa.UniqueConstraint("video_id", "generation_id", "node_id"))
    op.create_index("ix_storage_jobs_video_id", "storage_jobs", ["video_id"])
    op.create_index("ix_storage_jobs_status", "storage_jobs", ["status"])
    op.create_table("storage_backups",
        sa.Column("id", u, primary_key=True), sa.Column("node_id", u, sa.ForeignKey("storage_nodes.id"), nullable=False),
        sa.Column("day", sa.Date(), nullable=False), sa.Column("object_key", sa.Text()),
        sa.Column("size", sa.BigInteger(), nullable=False), sa.Column("sha256", sa.String(64)),
        sa.Column("status", sa.String(20), nullable=False), sa.Column("error", sa.String(200)),
        sa.Column("updated_at", ts, nullable=False), sa.UniqueConstraint("node_id", "day"))
    op.create_table("storage_traffic",
        sa.Column("id", u, primary_key=True), sa.Column("node_id", u, sa.ForeignKey("storage_nodes.id"), nullable=False),
        sa.Column("day", sa.Date(), nullable=False), sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("bytes", sa.BigInteger(), nullable=False), sa.UniqueConstraint("node_id", "day", "kind"))

def downgrade():
    for table in ("storage_traffic", "storage_backups", "storage_jobs", "storage_objects", "storage_replicas", "storage_nodes"):
        op.drop_table(table)
