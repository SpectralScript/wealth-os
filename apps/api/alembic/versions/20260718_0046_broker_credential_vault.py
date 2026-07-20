"""增加券商凭证信封加密与轮换元数据

Revision ID: 20260718_0046
Revises: 20260718_0045
Create Date: 2026-07-18
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260718_0046"
down_revision: str | None = "20260718_0045"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("broker_credentials") as batch_op:
        batch_op.alter_column(
            "encrypted_secret_ref",
            existing_type=sa.String(length=255),
            type_=sa.Text(),
            existing_nullable=False,
        )
        batch_op.add_column(
            sa.Column(
                "encryption_version",
                sa.String(length=40),
                nullable=False,
                server_default="external-ref-v0",
            )
        )
        batch_op.add_column(sa.Column("key_version", sa.String(length=80)))
        batch_op.add_column(
            sa.Column(
                "secret_version",
                sa.Integer(),
                nullable=False,
                server_default="1",
            )
        )
        batch_op.add_column(sa.Column("rotated_at", sa.DateTime(timezone=True)))
        batch_op.add_column(sa.Column("rewrapped_at", sa.DateTime(timezone=True)))
        batch_op.add_column(sa.Column("last_used_at", sa.DateTime(timezone=True)))


def downgrade() -> None:
    with op.batch_alter_table("broker_credentials") as batch_op:
        batch_op.drop_column("last_used_at")
        batch_op.drop_column("rewrapped_at")
        batch_op.drop_column("rotated_at")
        batch_op.drop_column("secret_version")
        batch_op.drop_column("key_version")
        batch_op.drop_column("encryption_version")
        batch_op.alter_column(
            "encrypted_secret_ref",
            existing_type=sa.Text(),
            type_=sa.String(length=255),
            existing_nullable=False,
        )
