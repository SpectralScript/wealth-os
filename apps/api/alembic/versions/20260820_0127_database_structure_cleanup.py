"""清理数据库约束与索引漂移。

Revision ID: 20260820_0127
Revises: 20260819_0126
Create Date: 2026-08-20
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260820_0127"
down_revision: str | None = "20260819_0126"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


_REDUNDANT_INDEXES: tuple[tuple[str, str], ...] = (
    (
        "corporate_action_broker_settlements",
        "ix_corporate_action_broker_settlements_entitlement_id",
    ),
    (
        "corporate_action_broker_settlements",
        "ix_corporate_action_broker_settlements_statement_entry_id",
    ),
    ("fx_conversion_executions", "ix_fx_conversion_executions_plan_id"),
    ("fx_conversion_submissions", "ix_fx_conversion_submissions_plan_id"),
    (
        "instrument_lifecycle_event_applications",
        "ix_instrument_lifecycle_event_applications_corporate_action_id",
    ),
    ("portfolio_ledger_snapshots", "ix_portfolio_ledger_snapshots_latest"),
    (
        "rebalance_fx_requirements",
        "ix_rebalance_fx_requirements_fx_conversion_plan_id",
    ),
    (
        "source_control_connections",
        "ix_source_control_connections_connector_code",
    ),
    ("trade_reviews", "ix_trade_reviews_trade_id"),
)

_MISSING_INDEXES: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    (
        "instrument_trading_statuses",
        "ix_instrument_trading_statuses_ingested_at",
        ("ingested_at",),
    ),
    ("position_lots", "ix_position_lots_account_id", ("account_id",)),
    ("position_lots", "ix_position_lots_instrument_id", ("instrument_id",)),
    ("position_lots", "ix_position_lots_opened_at", ("opened_at",)),
    ("position_lots", "ix_position_lots_source_id", ("source_id",)),
    ("position_lots", "ix_position_lots_source_type", ("source_type",)),
    ("position_lots", "ix_position_lots_status", ("status",)),
    (
        "target_position_factor_exposures",
        "ix_target_position_factor_exposures_as_of",
        ("as_of",),
    ),
    (
        "trade_lot_allocations",
        "ix_trade_lot_allocations_allocation_type",
        ("allocation_type",),
    ),
    ("weekly_reviews", "ix_weekly_reviews_week_end", ("week_end",)),
)


def upgrade() -> None:
    _drop_index_if_present("orders", "ix_orders_broker_last_event_at")
    _drop_unique_constraint_if_present("orders", "uq_orders_broker_external_id")
    _drop_unique_constraint_if_present("workflow_runs", "workflow_runs_run_number_key")

    for table_name, index_name in _REDUNDANT_INDEXES:
        _drop_index_if_present(table_name, index_name)

    for table_name, index_name, columns in _MISSING_INDEXES:
        if not _has_index(table_name, index_name):
            op.create_index(index_name, table_name, list(columns), unique=False)


def downgrade() -> None:
    for table_name, index_name, _columns in reversed(_MISSING_INDEXES):
        _drop_index_if_present(table_name, index_name)

    redundant_index_columns = {
        "ix_corporate_action_broker_settlements_entitlement_id": ("entitlement_id",),
        "ix_corporate_action_broker_settlements_statement_entry_id": (
            "statement_entry_id",
        ),
        "ix_fx_conversion_executions_plan_id": ("plan_id",),
        "ix_fx_conversion_submissions_plan_id": ("plan_id",),
        "ix_instrument_lifecycle_event_applications_corporate_action_id": (
            "corporate_action_id",
        ),
        "ix_portfolio_ledger_snapshots_latest": (
            "portfolio_id",
            "snapshot_date",
            "generation",
        ),
        "ix_rebalance_fx_requirements_fx_conversion_plan_id": (
            "fx_conversion_plan_id",
        ),
        "ix_source_control_connections_connector_code": ("connector_code",),
        "ix_trade_reviews_trade_id": ("trade_id",),
    }
    for table_name, index_name in _REDUNDANT_INDEXES:
        if not _has_index(table_name, index_name):
            op.create_index(
                index_name,
                table_name,
                list(redundant_index_columns[index_name]),
                unique=False,
            )

    if not _has_unique_constraint("workflow_runs", "workflow_runs_run_number_key"):
        _create_unique_constraint(
            "workflow_runs",
            "workflow_runs_run_number_key",
            ("run_number",),
        )
    if not _has_unique_constraint("orders", "uq_orders_broker_external_id"):
        _create_unique_constraint(
            "orders",
            "uq_orders_broker_external_id",
            ("user_id", "broker_type", "environment", "broker_order_id"),
        )
    if not _has_index("orders", "ix_orders_broker_last_event_at"):
        op.create_index(
            "ix_orders_broker_last_event_at",
            "orders",
            ["broker_last_event_at"],
            unique=False,
        )


def _index_names(table_name: str) -> set[str]:
    inspector = sa.inspect(op.get_bind())
    return {str(row["name"]) for row in inspector.get_indexes(table_name) if row.get("name")}


def _unique_constraint_names(table_name: str) -> set[str]:
    inspector = sa.inspect(op.get_bind())
    return {
        str(row["name"])
        for row in inspector.get_unique_constraints(table_name)
        if row.get("name")
    }


def _has_index(table_name: str, index_name: str) -> bool:
    return index_name in _index_names(table_name)


def _has_unique_constraint(table_name: str, constraint_name: str) -> bool:
    return constraint_name in _unique_constraint_names(table_name)


def _drop_index_if_present(table_name: str, index_name: str) -> None:
    if _has_index(table_name, index_name):
        op.drop_index(index_name, table_name=table_name)


def _drop_unique_constraint_if_present(table_name: str, constraint_name: str) -> None:
    if not _has_unique_constraint(table_name, constraint_name):
        return
    if op.get_bind().dialect.name == "sqlite":
        with op.batch_alter_table(table_name) as batch_op:
            batch_op.drop_constraint(constraint_name, type_="unique")
        return
    op.drop_constraint(constraint_name, table_name, type_="unique")


def _create_unique_constraint(
    table_name: str,
    constraint_name: str,
    columns: tuple[str, ...],
) -> None:
    if op.get_bind().dialect.name == "sqlite":
        with op.batch_alter_table(table_name) as batch_op:
            batch_op.create_unique_constraint(constraint_name, list(columns))
        return
    op.create_unique_constraint(constraint_name, table_name, list(columns))
