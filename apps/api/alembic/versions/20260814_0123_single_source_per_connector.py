"""限制每类连接器只能配置一个活动数据源实例。

Revision ID: 20260814_0123
Revises: 20260814_0122
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260814_0123"
down_revision: str | None = "20260814_0122"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "data_platform"


def _schema() -> str | None:
    return None if op.get_bind().dialect.name == "sqlite" else SCHEMA


def upgrade() -> None:
    schema = _schema()
    sources = sa.table(
        "data_sources",
        sa.column("source_connector_id", sa.String()),
        sa.column("connector_code", sa.String()),
        sa.column("enabled", sa.Boolean()),
        schema=schema,
    )
    connectors = sa.table(
        "source_connectors",
        sa.column("id", sa.String()),
        sa.column("code", sa.String()),
        schema=schema,
    )
    duplicate_codes = tuple(
        str(row[0])
        for row in op.get_bind().execute(
            sa.select(connectors.c.code)
            .select_from(
                sources.join(
                    connectors,
                    sources.c.source_connector_id == connectors.c.id,
                )
            )
            .where(sources.c.enabled.is_(True))
            .group_by(connectors.c.code)
            .having(sa.func.count() > 1)
        )
    )
    if duplicate_codes:
        raise RuntimeError(
            "无法启用单实例约束；以下连接器存在多个活动数据源："
            f"{', '.join(sorted(duplicate_codes))}。请先人工保留正确实例并退役其余实例。"
        )

    with op.batch_alter_table("source_connectors", schema=schema) as batch_op:
        batch_op.create_unique_constraint(
            "uq_source_connectors_id_code",
            ["id", "code"],
        )

    op.add_column(
        "data_sources",
        sa.Column("connector_code", sa.String(96), nullable=True),
        schema=schema,
    )
    op.execute(
        sources.update().values(
            connector_code=sa.select(connectors.c.code)
            .where(connectors.c.id == sources.c.source_connector_id)
            .scalar_subquery()
        )
    )
    missing_code_count = op.get_bind().scalar(
        sa.select(sa.func.count()).select_from(sources).where(sources.c.connector_code.is_(None))
    )
    if missing_code_count:
        raise RuntimeError("存在无法解析连接器代码的数据源，不能建立单实例约束。")

    with op.batch_alter_table("data_sources", schema=schema) as batch_op:
        batch_op.alter_column(
            "connector_code",
            existing_type=sa.String(96),
            nullable=False,
        )
        batch_op.create_foreign_key(
            "fk_data_sources_connector_identity",
            "source_connectors",
            ["source_connector_id", "connector_code"],
            ["id", "code"],
            ondelete="RESTRICT",
            referent_schema=schema,
        )
    op.create_index(
        "uq_data_sources_active_connector_code",
        "data_sources",
        ["connector_code"],
        unique=True,
        schema=schema,
        postgresql_where=sa.text("enabled"),
        sqlite_where=sa.text("enabled = 1"),
    )


def downgrade() -> None:
    raise RuntimeError(
        "20260814_0123 已确立每类连接器单实例规则，不允许原地恢复多实例结构。"
        "如需回滚，请恢复迁移前的完整数据库备份与匹配的应用制品。"
    )
