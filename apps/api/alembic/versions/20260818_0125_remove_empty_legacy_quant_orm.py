"""归档账本来源证据并删除空的历史量化 ORM 表。

Revision ID: 20260818_0125
Revises: 20260809_0116
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260818_0125"
down_revision: str | None = "20260809_0116"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

LEGACY_LINEAGE_COLUMNS = (
    "strategy_id",
    "strategy_version_id",
    "strategy_run_id",
    "strategy_code",
    "strategy_version",
)

LEGACY_TABLES_IN_DROP_ORDER = (
    "target_strategy_contributions",
    "backtest_reports",
    "backtest_trades",
    "backtest_equity_points",
    "backtest_runs",
    "portfolio_optimization_runs",
    "risk_snapshots",
    "strategy_health_alert_deliveries",
    "strategy_health_checks",
    "strategy_version_promotions",
    "signals",
    "strategy_runs",
    "factor_model_releases",
    "run_artifacts",
    "research_runs",
    "strategy_health_scan_runs",
    "strategy_versions",
    "strategies",
    "factor_definitions",
)


def upgrade() -> None:
    _assert_legacy_tables_empty()
    _archive_table_lineage("position_lots")

    with op.batch_alter_table("position_lots") as batch_op:
        batch_op.drop_index("ix_position_lots_strategy_version_id")
        for column in LEGACY_LINEAGE_COLUMNS:
            batch_op.drop_column(column)

    for table_name in LEGACY_TABLES_IN_DROP_ORDER:
        op.drop_table(table_name)


def _assert_legacy_tables_empty() -> None:
    bind = op.get_bind()
    non_empty: list[str] = []
    for table_name in LEGACY_TABLES_IN_DROP_ORDER:
        count = bind.scalar(sa.text(f'SELECT count(*) FROM "{table_name}"'))
        if count:
            non_empty.append(f"{table_name}={count}")
    if non_empty:
        raise RuntimeError(
            "历史量化表仍有数据，已拒绝物理删除："
            f"{', '.join(non_empty)}。请先导出并显式清空开发数据。"
        )


def _archive_table_lineage(table_name: str) -> None:
    bind = op.get_bind()
    table = sa.table(
        table_name,
        sa.column("id", sa.String()),
        sa.column("provenance", sa.JSON()),
        *(sa.column(column, sa.String()) for column in LEGACY_LINEAGE_COLUMNS),
    )
    rows = bind.execute(
        sa.select(
            table.c.id,
            table.c.provenance,
            *(getattr(table.c, column) for column in LEGACY_LINEAGE_COLUMNS),
        )
    ).mappings()
    for row in rows:
        lineage = {
            column: row[column]
            for column in LEGACY_LINEAGE_COLUMNS
            if row[column] is not None
        }
        if not lineage:
            continue
        provenance = dict(row["provenance"] or {})
        existing = provenance.get("retired_quant_lineage")
        if existing is not None and existing != lineage:
            raise RuntimeError(
                f"{table_name}:{row['id']} 已有冲突的 retired_quant_lineage。"
            )
        provenance["retired_quant_lineage"] = lineage
        bind.execute(
            table.update().where(table.c.id == row["id"]).values(provenance=provenance)
        )


def downgrade() -> None:
    raise RuntimeError(
        "20260818_0125 已删除无数据的历史量化 ORM，不支持恢复旧体系。"
        "如需回滚，请使用迁移前数据库备份与匹配的旧应用制品。"
    )
