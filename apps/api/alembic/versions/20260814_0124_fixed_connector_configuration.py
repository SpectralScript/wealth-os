"""将数据来源固化为每个连接器唯一的一份配置。

Revision ID: 20260814_0124
Revises: 20260814_0123
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260814_0124"
down_revision: str | None = "20260814_0123"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "data_platform"


def _schema() -> str | None:
    return None if op.get_bind().dialect.name == "sqlite" else SCHEMA


def upgrade() -> None:
    schema = _schema()
    sources = sa.table(
        "data_sources",
        sa.column("connector_code", sa.String()),
        schema=schema,
    )
    duplicate_codes = tuple(
        str(row[0])
        for row in op.get_bind().execute(
            sa.select(sources.c.connector_code)
            .group_by(sources.c.connector_code)
            .having(sa.func.count() > 1)
        )
    )
    if duplicate_codes:
        raise RuntimeError(
            "无法固化连接器配置；以下连接器仍存在多份历史配置："
            f"{', '.join(sorted(duplicate_codes))}。请先人工合并为一份配置。"
        )

    op.drop_index(
        "uq_data_sources_active_connector_code",
        table_name="data_sources",
        schema=schema,
    )
    with op.batch_alter_table("data_sources", schema=schema) as batch_op:
        batch_op.create_unique_constraint(
            "uq_data_sources_connector_code",
            ["connector_code"],
        )


def downgrade() -> None:
    raise RuntimeError(
        "20260814_0124 已确立连接器固定配置语义，不允许恢复为可重复创建的数据源。"
        "如需回滚，请恢复迁移前的完整数据库备份与匹配的应用制品。"
    )
