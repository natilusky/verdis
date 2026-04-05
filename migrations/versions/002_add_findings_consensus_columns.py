"""Add agents_found_by and consensus columns to findings.

Revision ID: 002
Revises: 001
Create Date: 2026-04-05
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "002"
down_revision = "001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("findings") as batch_op:
        batch_op.add_column(
            sa.Column("agents_found_by", sa.Text(), nullable=False, server_default="")
        )
        batch_op.add_column(
            sa.Column("consensus", sa.Boolean(), nullable=False, server_default="0")
        )


def downgrade() -> None:
    with op.batch_alter_table("findings") as batch_op:
        batch_op.drop_column("consensus")
        batch_op.drop_column("agents_found_by")
