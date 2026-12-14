"""Add editable playback plans and subscription history.

This is additive: existing users and media remain untouched. The downgrade
removes only the newly introduced plan/subscription tables.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0020_subscription_playback_plans"
down_revision = "0019_explicit_test_content"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "subscription_plans",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("code", sa.String(32), nullable=False),
        sa.Column("name", sa.String(80), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("allowed_qualities", postgresql.JSONB(), nullable=False),
        sa.Column("allowed_codecs", postgresql.JSONB(), nullable=False),
        sa.Column("allow_hdr", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("allow_dolby_vision", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("max_concurrent_streams", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("duration_days", sa.Integer(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("policy_version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_subscription_plans_code", "subscription_plans", ["code"], unique=True)
    op.create_table(
        "user_subscriptions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("plan_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("subscription_plans.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="active"),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("assigned_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    for column in ("user_id", "plan_id", "status", "expires_at"):
        op.create_index(f"ix_user_subscriptions_{column}", "user_subscriptions", [column])

    # Plain static SQL keeps offline Alembic --sql generation reliable for JSONB.
    op.execute(sa.text("""
        INSERT INTO subscription_plans
          (id, code, name, description, allowed_qualities, allowed_codecs, allow_hdr,
           allow_dolby_vision, max_concurrent_streams, duration_days, is_active, policy_version)
        VALUES
          ('00000000-0000-4000-8000-000000000020'::uuid, 'FREE', 'Free', 'Default viewer plan',
           '["360p","480p","720p","1080p"]'::jsonb, '["h264","h265"]'::jsonb, FALSE, FALSE, 1, NULL, TRUE, 1),
          ('00000000-0000-4000-8000-000000000021'::uuid, 'VIP', 'VIP', 'Premium viewer plan',
           '["360p","480p","720p","1080p","1440p","2160p"]'::jsonb, '["h264","h265"]'::jsonb, TRUE, TRUE, 3, 30, TRUE, 1)
    """))


def downgrade():
    op.drop_table("user_subscriptions")
    op.drop_index("ix_subscription_plans_code", table_name="subscription_plans")
    op.drop_table("subscription_plans")
