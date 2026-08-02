"""增加外部数据源定期健康检查间隔。

Revision ID: 20260731_0113
Revises: 20260730_0112
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260731_0113"
down_revision: str | None = "20260730_0112"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "data_platform"


def upgrade() -> None:
    schema = None if op.get_bind().dialect.name == "sqlite" else SCHEMA
    with op.batch_alter_table("data_sources", schema=schema) as batch_op:
        batch_op.add_column(
            sa.Column(
                "health_check_interval_seconds",
                sa.Integer(),
                server_default=sa.text("3600"),
                nullable=False,
            )
        )
        batch_op.create_check_constraint(
            "ck_data_sources_health_check_interval_seconds_range",
            "health_check_interval_seconds BETWEEN 300 AND 604800",
        )


def downgrade() -> None:
    schema = None if op.get_bind().dialect.name == "sqlite" else SCHEMA
    with op.batch_alter_table("data_sources", schema=schema) as batch_op:
        batch_op.drop_constraint(
            "ck_data_sources_health_check_interval_seconds_range",
            type_="check",
        )
        batch_op.drop_column("health_check_interval_seconds")
