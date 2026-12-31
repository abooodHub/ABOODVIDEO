"""Add optional administrator authenticator credentials."""
from alembic import op
import sqlalchemy as sa

revision = "0022_admin_totp"
down_revision = "0021_wordpress_membership_sync"
branch_labels = None
depends_on = None

def upgrade():
    op.add_column("users", sa.Column("totp_secret", sa.Text(), nullable=True))
    op.add_column("users", sa.Column("totp_counter", sa.BigInteger(), nullable=True))
    op.add_column("users", sa.Column("totp_recovery_hashes", sa.JSON(), nullable=True))

def downgrade():
    op.drop_column("users", "totp_recovery_hashes")
    op.drop_column("users", "totp_counter")
    op.drop_column("users", "totp_secret")
