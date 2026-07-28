"""增加 canonical 分区到 raw object 的输入血缘

Revision ID: 20260724_0086
Revises: 20260724_0085
Create Date: 2026-07-24
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260724_0086"
down_revision: str | None = "20260724_0085"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "canonical_partition_inputs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "partition_id",
            sa.String(36),
            sa.ForeignKey("canonical_partitions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "raw_object_id",
            sa.String(36),
            sa.ForeignKey("data_raw_objects.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.UniqueConstraint(
            "partition_id",
            "raw_object_id",
            name="uq_canonical_partition_inputs_pair",
        ),
    )
    op.create_index(
        "ix_canonical_partition_inputs_partition_id",
        "canonical_partition_inputs",
        ["partition_id"],
    )
    op.create_index(
        "ix_canonical_partition_inputs_raw_object_id",
        "canonical_partition_inputs",
        ["raw_object_id"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_canonical_partition_inputs_raw_object_id",
        table_name="canonical_partition_inputs",
    )
    op.drop_index(
        "ix_canonical_partition_inputs_partition_id",
        table_name="canonical_partition_inputs",
    )
    op.drop_table("canonical_partition_inputs")
