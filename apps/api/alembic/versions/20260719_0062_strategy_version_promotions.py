"""增加用户策略归属与策略版本晋级证据

Revision ID: 20260719_0062
Revises: 20260719_0061
Create Date: 2026-07-19
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260719_0062"
down_revision: str | None = "20260719_0061"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_index(op.f("ix_strategies_code"), table_name="strategies")
    with op.batch_alter_table("strategies") as batch_op:
        batch_op.add_column(sa.Column("owner_user_id", sa.String(length=36)))
        batch_op.create_foreign_key(
            "fk_strategies_owner_user_id_users",
            "users",
            ["owner_user_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch_op.create_unique_constraint(
            "uq_strategies_owner_code",
            ["owner_user_id", "code"],
        )
    op.create_index(
        op.f("ix_strategies_owner_user_id"),
        "strategies",
        ["owner_user_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_strategies_code"),
        "strategies",
        ["code"],
        unique=False,
    )

    op.create_table(
        "strategy_version_promotions",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("owner_user_id", sa.String(length=36), nullable=False),
        sa.Column("strategy_version_id", sa.String(length=36), nullable=False),
        sa.Column("exploration_research_run_id", sa.String(length=36), nullable=False),
        sa.Column("validation_research_run_id", sa.String(length=36), nullable=False),
        sa.Column("validation_review_version", sa.Integer(), nullable=False),
        sa.Column(
            "status",
            sa.String(length=32),
            server_default="promoted",
            nullable=False,
        ),
        sa.Column("policy_version", sa.String(length=80), nullable=False),
        sa.Column("code_hash", sa.String(length=64), nullable=False),
        sa.Column("evidence", sa.JSON(), server_default="{}", nullable=False),
        sa.Column("promoted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("promoted_by_user_id", sa.String(length=36), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True)),
        sa.Column("revocation_reason", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["owner_user_id"],
            ["users.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["promoted_by_user_id"],
            ["users.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["strategy_version_id"],
            ["strategy_versions.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["exploration_research_run_id"],
            ["research_runs.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["validation_research_run_id"],
            ["research_runs.id"],
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "strategy_version_id",
            "validation_research_run_id",
            "validation_review_version",
            name="uq_strategy_promotions_evidence_generation",
        ),
    )
    for column in (
        "owner_user_id",
        "strategy_version_id",
        "exploration_research_run_id",
        "validation_research_run_id",
        "status",
    ):
        op.create_index(
            op.f(f"ix_strategy_version_promotions_{column}"),
            "strategy_version_promotions",
            [column],
            unique=False,
        )


def downgrade() -> None:
    op.drop_table("strategy_version_promotions")
    op.drop_index(op.f("ix_strategies_code"), table_name="strategies")
    op.drop_index(op.f("ix_strategies_owner_user_id"), table_name="strategies")
    with op.batch_alter_table("strategies") as batch_op:
        batch_op.drop_constraint("uq_strategies_owner_code", type_="unique")
        batch_op.drop_constraint(
            "fk_strategies_owner_user_id_users",
            type_="foreignkey",
        )
        batch_op.drop_column("owner_user_id")
    op.create_index(
        op.f("ix_strategies_code"),
        "strategies",
        ["code"],
        unique=True,
    )
