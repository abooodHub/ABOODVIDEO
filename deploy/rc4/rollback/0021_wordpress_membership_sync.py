"""Forward-only, idempotent schema compatibility for the RC3 rollback image.

The rollback application remains the RC3 code. This revision only teaches its
Alembic graph about the additive RC4 membership-sync schema so it can start at
0021 without downgrading or removing subscription data.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0021_wordpress_membership_sync"
down_revision = "0020_subscription_playback_plans"
branch_labels = None
depends_on = None


def _columns(table_name: str) -> set[str]:
    return {column["name"] for column in sa.inspect(op.get_bind()).get_columns(table_name)}


def _indexes(table_name: str) -> set[str]:
    return {index["name"] for index in sa.inspect(op.get_bind()).get_indexes(table_name)}


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    tables = set(inspector.get_table_names())
    if "user_subscriptions" not in tables or "audit_logs" not in tables:
        raise RuntimeError("Rollback compatibility requires schema 0020 before 0021")

    columns = _columns("user_subscriptions")
    if "source" not in columns:
        op.add_column("user_subscriptions", sa.Column("source", sa.String(24), nullable=False, server_default="local"))
    if "external_subject" not in columns:
        op.add_column("user_subscriptions", sa.Column("external_subject", sa.String(256), nullable=True))

    indexes = _indexes("user_subscriptions")
    if "ix_user_subscriptions_user_source_created" not in indexes:
        op.create_index("ix_user_subscriptions_user_source_created", "user_subscriptions", ["user_id", "source", "created_at"])
    if "ix_user_subscriptions_source_subject" not in indexes:
        op.create_index("ix_user_subscriptions_source_subject", "user_subscriptions", ["source", "external_subject"])

    if "external_identity_links" not in tables:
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
    if "ix_external_identity_links_provider" not in _indexes("external_identity_links"):
        op.create_index("ix_external_identity_links_provider", "external_identity_links", ["provider"])
    if "ix_audit_logs_playback_session_revoked" not in _indexes("audit_logs"):
        op.create_index("ix_audit_logs_playback_session_revoked", "audit_logs", ["action", "target_entity", "target_id"])


def downgrade() -> None:
    raise RuntimeError("This rollback compatibility revision is forward-only; never remove subscription sync data")
