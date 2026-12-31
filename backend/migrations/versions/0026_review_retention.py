"""Age visual matches from migration time for existing rows."""
from alembic import op
import sqlalchemy as sa

revision = "0026_review_retention"
down_revision = "0025_viewing_insights"
branch_labels = depends_on = None

def upgrade():
    op.add_column("visual_review_matches", sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()))
    op.create_index("ix_review_created", "visual_review_matches", ["created_at"])

def downgrade():
    op.drop_index("ix_review_created", table_name="visual_review_matches")
    op.drop_column("visual_review_matches", "created_at")
