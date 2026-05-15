"""策略和信号存储模型

Revision ID: 20260515_0006
Revises: 20260515_0005
Create Date: 2026-05-15
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260515_0006"
down_revision: str | None = "20260515_0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "strategies",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("code", sa.String(length=80), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_strategies_code"), "strategies", ["code"], unique=True)

    op.create_table(
        "factor_definitions",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("code", sa.String(length=80), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("formula", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_factor_definitions_code"),
        "factor_definitions",
        ["code"],
        unique=True,
    )

    op.create_table(
        "strategy_versions",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("strategy_id", sa.String(length=36), nullable=False),
        sa.Column("version", sa.String(length=40), nullable=False),
        sa.Column("parameters", sa.JSON(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["strategy_id"], ["strategies.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("strategy_id", "version", name="uq_strategy_versions_identity"),
    )
    op.create_index(
        op.f("ix_strategy_versions_strategy_id"),
        "strategy_versions",
        ["strategy_id"],
    )

    op.create_table(
        "strategy_runs",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("strategy_version_id", sa.String(length=36), nullable=False),
        sa.Column("run_type", sa.String(length=40), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("universe", sa.JSON(), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=True),
        sa.Column("end_date", sa.Date(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["strategy_version_id"], ["strategy_versions.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_strategy_runs_run_type"), "strategy_runs", ["run_type"])
    op.create_index(op.f("ix_strategy_runs_status"), "strategy_runs", ["status"])
    op.create_index(
        op.f("ix_strategy_runs_strategy_version_id"),
        "strategy_runs",
        ["strategy_version_id"],
    )

    op.create_table(
        "signals",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("strategy_version_id", sa.String(length=36), nullable=False),
        sa.Column("strategy_run_id", sa.String(length=36), nullable=False),
        sa.Column("market", sa.String(length=16), nullable=False),
        sa.Column("symbol", sa.String(length=40), nullable=False),
        sa.Column("signal_date", sa.Date(), nullable=False),
        sa.Column("signal_type", sa.String(length=40), nullable=False),
        sa.Column("direction", sa.String(length=20), nullable=False),
        sa.Column("confidence", sa.Numeric(8, 4), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("details", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["strategy_run_id"], ["strategy_runs.id"]),
        sa.ForeignKeyConstraint(["strategy_version_id"], ["strategy_versions.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "strategy_version_id",
            "market",
            "symbol",
            "signal_date",
            "signal_type",
            name="uq_signals_identity",
        ),
    )
    op.create_index(op.f("ix_signals_direction"), "signals", ["direction"])
    op.create_index(op.f("ix_signals_expires_at"), "signals", ["expires_at"])
    op.create_index(op.f("ix_signals_market"), "signals", ["market"])
    op.create_index(op.f("ix_signals_signal_date"), "signals", ["signal_date"])
    op.create_index(op.f("ix_signals_signal_type"), "signals", ["signal_type"])
    op.create_index(op.f("ix_signals_status"), "signals", ["status"])
    op.create_index(op.f("ix_signals_strategy_run_id"), "signals", ["strategy_run_id"])
    op.create_index(op.f("ix_signals_strategy_version_id"), "signals", ["strategy_version_id"])
    op.create_index(op.f("ix_signals_symbol"), "signals", ["symbol"])


def downgrade() -> None:
    op.drop_index(op.f("ix_signals_symbol"), table_name="signals")
    op.drop_index(op.f("ix_signals_strategy_version_id"), table_name="signals")
    op.drop_index(op.f("ix_signals_strategy_run_id"), table_name="signals")
    op.drop_index(op.f("ix_signals_status"), table_name="signals")
    op.drop_index(op.f("ix_signals_signal_type"), table_name="signals")
    op.drop_index(op.f("ix_signals_signal_date"), table_name="signals")
    op.drop_index(op.f("ix_signals_market"), table_name="signals")
    op.drop_index(op.f("ix_signals_expires_at"), table_name="signals")
    op.drop_index(op.f("ix_signals_direction"), table_name="signals")
    op.drop_table("signals")
    op.drop_index(op.f("ix_strategy_runs_strategy_version_id"), table_name="strategy_runs")
    op.drop_index(op.f("ix_strategy_runs_status"), table_name="strategy_runs")
    op.drop_index(op.f("ix_strategy_runs_run_type"), table_name="strategy_runs")
    op.drop_table("strategy_runs")
    op.drop_index(op.f("ix_strategy_versions_strategy_id"), table_name="strategy_versions")
    op.drop_table("strategy_versions")
    op.drop_index(op.f("ix_factor_definitions_code"), table_name="factor_definitions")
    op.drop_table("factor_definitions")
    op.drop_index(op.f("ix_strategies_code"), table_name="strategies")
    op.drop_table("strategies")
