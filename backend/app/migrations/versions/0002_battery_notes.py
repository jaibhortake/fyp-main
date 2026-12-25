"""batteries: add notes column for the battery management UI

Revision ID: 0002_battery_notes
Revises: 0001_baseline
Create Date: 2026-11-26
"""
from alembic import op
import sqlalchemy as sa

revision = "0002_battery_notes"
down_revision = "0001_baseline"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("batteries") as batch:
        batch.add_column(sa.Column("notes", sa.Text(), nullable=True, server_default=""))


def downgrade() -> None:
    with op.batch_alter_table("batteries") as batch:
        batch.drop_column("notes")
