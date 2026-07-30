"""建立不可变 AutomationFiring 决策事实。

Revision ID: 20260729_0107
Revises: 20260729_0106
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260729_0107"
down_revision: str | None = "20260729_0106"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "data_platform"


def upgrade() -> None:
    op.create_table(
        "automation_firings",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("automation_policy_id", sa.String(36), nullable=False),
        sa.Column("automation_policy_revision", sa.Integer(), nullable=False),
        sa.Column("policy_key", sa.String(128), nullable=False),
        sa.Column("firing_key", sa.String(256), nullable=False),
        sa.Column("trigger_type", sa.String(24), nullable=False),
        sa.Column("scheduled_for", sa.DateTime(timezone=True), nullable=False),
        sa.Column("evaluated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("outcome", sa.String(24), nullable=False),
        sa.Column("reason_code", sa.String(96), nullable=False),
        sa.Column("run_id", sa.String(36)),
        sa.Column("trigger_reference", sa.JSON(), nullable=False),
        sa.Column("details", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "trigger_type IN ('once', 'cron', 'interval', "
            "'market_calendar', 'asset_release')",
            name="ck_automation_firings_trigger_type",
        ),
        sa.CheckConstraint(
            "outcome IN ('run_created', 'run_reused', 'skipped', "
            "'coalesced', 'blocked')",
            name="ck_automation_firings_outcome",
        ),
        sa.CheckConstraint(
            "(outcome IN ('run_created', 'run_reused', 'coalesced') "
            "AND run_id IS NOT NULL) "
            "OR (outcome IN ('skipped', 'blocked') AND run_id IS NULL)",
            name="ck_automation_firings_outcome_run",
        ),
        sa.CheckConstraint(
            "evaluated_at >= scheduled_for",
            name="ck_automation_firings_evaluation_time",
        ),
        sa.CheckConstraint(
            "created_at = evaluated_at",
            name="ck_automation_firings_created_time",
        ),
        sa.ForeignKeyConstraint(
            ["automation_policy_id", "automation_policy_revision"],
            [
                f"{SCHEMA}.data_automation_policies.id",
                f"{SCHEMA}.data_automation_policies.revision",
            ],
            name="fk_automation_firings_policy_revision",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["run_id"],
            [f"{SCHEMA}.data_runs.id"],
            name="fk_automation_firings_run",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_automation_firings"),
        sa.UniqueConstraint(
            "automation_policy_id",
            "automation_policy_revision",
            "firing_key",
            name="uq_automation_firings_policy_firing_key",
        ),
        schema=SCHEMA,
    )
    op.create_index(
        "ix_automation_firings_run_id",
        "automation_firings",
        ["run_id"],
        schema=SCHEMA,
    )
    op.create_index(
        "ix_automation_firings_policy_evaluated",
        "automation_firings",
        ["automation_policy_id", "automation_policy_revision", "evaluated_at"],
        schema=SCHEMA,
    )
    _create_guards()


def downgrade() -> None:
    _drop_guards()
    op.drop_index(
        "ix_automation_firings_policy_evaluated",
        table_name="automation_firings",
        schema=SCHEMA,
    )
    op.drop_index(
        "ix_automation_firings_run_id",
        table_name="automation_firings",
        schema=SCHEMA,
    )
    op.drop_table("automation_firings", schema=SCHEMA)


def _create_guards() -> None:
    dialect = op.get_bind().dialect.name
    if dialect == "postgresql":
        op.execute(
            f"""
            CREATE FUNCTION {SCHEMA}.reject_automation_firing_mutation()
            RETURNS trigger
            LANGUAGE plpgsql
            AS $$
            BEGIN
                RAISE EXCEPTION 'AutomationFiring 是不可变决策事实';
            END;
            $$
            """
        )
        op.execute(
            f"""
            CREATE TRIGGER trg_automation_firings_immutable
            BEFORE UPDATE OR DELETE
            ON {SCHEMA}.automation_firings
            FOR EACH ROW
            EXECUTE FUNCTION {SCHEMA}.reject_automation_firing_mutation()
            """
        )
    elif dialect == "sqlite":
        for operation in ("UPDATE", "DELETE"):
            op.execute(
                f"""
                CREATE TRIGGER trg_automation_firings_no_{operation.lower()}
                BEFORE {operation} ON automation_firings
                BEGIN
                    SELECT RAISE(ABORT, 'AutomationFiring 是不可变决策事实');
                END
                """
            )


def _drop_guards() -> None:
    dialect = op.get_bind().dialect.name
    if dialect == "postgresql":
        op.execute(
            "DROP TRIGGER IF EXISTS trg_automation_firings_immutable "
            f"ON {SCHEMA}.automation_firings"
        )
        op.execute(
            f"DROP FUNCTION IF EXISTS {SCHEMA}.reject_automation_firing_mutation()"
        )
    elif dialect == "sqlite":
        op.execute("DROP TRIGGER IF EXISTS trg_automation_firings_no_update")
        op.execute("DROP TRIGGER IF EXISTS trg_automation_firings_no_delete")
