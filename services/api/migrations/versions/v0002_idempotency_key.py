"""rename content_hash to idempotency_key"""

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"


def upgrade() -> None:
    op.alter_column(
        "invoices",
        "content_hash",
        new_column_name="idempotency_key",
        type_=sa.String(200),
        existing_type=sa.String(64),
        existing_nullable=False,
    )


def downgrade() -> None:
    op.alter_column(
        "invoices",
        "idempotency_key",
        new_column_name="content_hash",
        type_=sa.String(64),
        existing_type=sa.String(200),
        existing_nullable=False,
    )
