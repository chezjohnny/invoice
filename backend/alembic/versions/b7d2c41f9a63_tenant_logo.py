"""tenant logo

The company logo printed on the invoices, a PNG kept in the database so that
the nightly backup of the .db files covers it.

Revision ID: b7d2c41f9a63
Revises: 4e4925a561e0
Create Date: 2026-12-23

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "b7d2c41f9a63"
down_revision: str | Sequence[str] | None = "4e4925a561e0"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("tenant_profiles") as batch_op:
        batch_op.add_column(sa.Column("logo", sa.LargeBinary(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("tenant_profiles") as batch_op:
        batch_op.drop_column("logo")
