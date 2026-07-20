"""增加策略版本生命周期与健康状态

Revision ID: 20260719_0064
Revises: 20260719_0063
Create Date: 2026-07-19
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260719_0064"
down_revision: str | None = "20260719_0063"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("strategy_versions") as batch_op:
        batch_op.add_column(
            sa.Column(
                "lifecycle_status",
                sa.String(length=32),
                server_default="active",
                nullable=False,
            )
        )
        batch_op.add_column(
            sa.Column(
                "lifecycle_version",
                sa.Integer(),
                server_default="0",
                nullable=False,
            )
        )
        batch_op.add_column(sa.Column("lifecycle_reason", sa.Text()))
        batch_op.add_column(
            sa.Column("lifecycle_updated_at", sa.DateTime(timezone=True))
        )
        batch_op.add_column(
            sa.Column("lifecycle_updated_by_user_id", sa.String(length=36))
        )
        batch_op.add_column(
            sa.Column(
                "health_status",
                sa.String(length=32),
                server_default="unknown",
                nullable=False,
            )
        )
        batch_op.add_column(
            sa.Column(
                "health_policy_version",
                sa.String(length=80),
                server_default="personal-strategy-health-v1",
                nullable=False,
            )
        )
        batch_op.add_column(
            sa.Column(
                "health_findings",
                sa.JSON(),
                server_default="[]",
                nullable=False,
            )
        )
        batch_op.add_column(
            sa.Column("health_checked_at", sa.DateTime(timezone=True))
        )
        batch_op.create_foreign_key(
            "fk_strategy_versions_lifecycle_updated_by_users",
            "users",
            ["lifecycle_updated_by_user_id"],
            ["id"],
            ondelete="SET NULL",
        )

    op.execute(
        sa.text(
            """
            UPDATE strategy_versions
            SET lifecycle_status = CASE
                WHEN is_active THEN 'active'
                ELSE 'paused'
            END,
            health_status = CASE
                WHEN language = 'builtin' AND is_active THEN 'healthy'
                ELSE 'unknown'
            END
            """
        )
    )
    for column in (
        "lifecycle_status",
        "lifecycle_updated_by_user_id",
        "health_status",
    ):
        op.create_index(
            op.f(f"ix_strategy_versions_{column}"),
            "strategy_versions",
            [column],
            unique=False,
        )


def downgrade() -> None:
    for column in (
        "health_status",
        "lifecycle_updated_by_user_id",
        "lifecycle_status",
    ):
        op.drop_index(
            op.f(f"ix_strategy_versions_{column}"),
            table_name="strategy_versions",
        )
    with op.batch_alter_table("strategy_versions") as batch_op:
        batch_op.drop_constraint(
            "fk_strategy_versions_lifecycle_updated_by_users",
            type_="foreignkey",
        )
        batch_op.drop_column("health_checked_at")
        batch_op.drop_column("health_findings")
        batch_op.drop_column("health_policy_version")
        batch_op.drop_column("health_status")
        batch_op.drop_column("lifecycle_updated_by_user_id")
        batch_op.drop_column("lifecycle_updated_at")
        batch_op.drop_column("lifecycle_reason")
        batch_op.drop_column("lifecycle_version")
        batch_op.drop_column("lifecycle_status")
