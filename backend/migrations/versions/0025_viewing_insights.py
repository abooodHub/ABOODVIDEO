"""Persist viewer progress and visual review evidence."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0025_viewing_insights"
down_revision = "0024_video_fingerprints"
branch_labels = None
depends_on = None


def upgrade():
    uid = postgresql.UUID(as_uuid=True)
    op.create_table("viewer_progress",
        sa.Column("viewer_key", sa.String(64), primary_key=True),
        sa.Column("video_id", uid, sa.ForeignKey("videos.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("position", sa.Float(), nullable=False),
        sa.Column("duration", sa.Float(), nullable=False),
        sa.Column("session_started_at", sa.BigInteger(), nullable=False),
        sa.Column("session_key", sa.String(64), nullable=False),
        sa.Column("sequence", sa.BigInteger(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False))
    op.create_table("visual_fingerprint_records",
        sa.Column("video_id", uid, sa.ForeignKey("videos.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("generation_id", uid, nullable=False), sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("fingerprint", postgresql.JSONB(), nullable=False),
        sa.Column("indexed_at", sa.DateTime(timezone=True), nullable=False))
    op.create_table("visual_review_matches",
        sa.Column("scan_id", uid, primary_key=True),
        sa.Column("left_id", uid, sa.ForeignKey("videos.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("right_id", uid, sa.ForeignKey("videos.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("left_generation_id", uid, nullable=False), sa.Column("right_generation_id", uid, nullable=False),
        sa.Column("similarity", sa.Float(), nullable=False),
        sa.Column("matched", sa.Integer(), nullable=False), sa.Column("compared", sa.Integer(), nullable=False))
    op.create_index("ix_visual_review_scan_score", "visual_review_matches", ["scan_id", "similarity"])


def downgrade():
    op.drop_index("ix_visual_review_scan_score", table_name="visual_review_matches")
    op.drop_table("visual_review_matches")
    op.drop_table("visual_fingerprint_records")
    op.drop_table("viewer_progress")
