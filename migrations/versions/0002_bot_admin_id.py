"""bots.admin_id"""
from alembic import op
import sqlalchemy as sa

revision = '0002'
down_revision = '0001'
branch_labels = None
depends_on = None


def upgrade() -> None:
    if "admin_id" not in {c["name"] for c in sa.inspect(op.get_bind()).get_columns("bots")}:
        op.add_column("bots", sa.Column("admin_id", sa.BigInteger(), nullable=True))


def downgrade() -> None:
    op.drop_column("bots", "admin_id")
