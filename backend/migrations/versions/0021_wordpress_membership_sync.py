"""Add durable external identity mapping and membership event ordering.

Revision ID: 0021_wordpress_membership_sync
Revises: 0020_subscription_playback_plans
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0021_wordpress_membership_sync"
down_revision = "0020_subscription_playback_plans"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("user_subscriptions", sa.Column("source", sa.String(24), nullable=False, server_default="local"))
    op.add_column("user_subscriptions", sa.Column("external_subject", sa.String(256), nullable=True))
    op.create_index("ix_user_subscriptions_user_source_created", "user_subscriptions", ["user_id", "source", "created_at"])
    op.create_index("ix_user_subscriptions_source_subject", "user_subscriptions", ["source", "external_subject"])
    op.create_table(
        "external_identity_links",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("provider", sa.String(128), nullable=False),
        sa.Column("external_subject", sa.String(256), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("last_event_sequence", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("last_event_id", sa.String(128), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("provider", "external_subject", name="uq_external_identity_provider_subject"),
        sa.UniqueConstraint("user_id", name="uq_external_identity_user_id"),
    )
    op.create_index("ix_external_identity_links_provider", "external_identity_links", ["provider"])
    op.create_index(
        "ix_audit_logs_playback_session_revoked",
        "audit_logs",
        ["action", "target_entity", "target_id"],
    )


def downgrade():
    op.drop_index("ix_audit_logs_playback_session_revoked", table_name="audit_logs")
    op.drop_index("ix_external_identity_links_provider", table_name="external_identity_links")
    op.drop_table("external_identity_links")
    op.drop_index("ix_user_subscriptions_source_subject", table_name="user_subscriptions")
    op.drop_index("ix_user_subscriptions_user_source_created", table_name="user_subscriptions")
    op.drop_column("user_subscriptions", "external_subject")
    op.drop_column("user_subscriptions", "source")
