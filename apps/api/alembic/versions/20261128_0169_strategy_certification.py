"""登记策略预注册和验证回执。"""

import sqlalchemy as sa

from alembic import op

revision = "20261128_0169"
down_revision = "20261128_0168"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "strategy_certifications",
        sa.Column(
            "strategy_version_id",
            sa.String(36),
            sa.ForeignKey("strategy_versions.id"),
            primary_key=True,
        ),
        sa.Column(
            "project_id", sa.String(36), sa.ForeignKey("research_projects.id"), nullable=False
        ),
        sa.Column("registration", sa.JSON(), nullable=False),
        sa.Column("windows", sa.JSON(), nullable=False),
        sa.Column("prior_holdout_access", sa.Boolean(), nullable=False),
        sa.Column("requested_by", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("recorded_at", sa.DateTime(timezone=True)),
        sa.Column("finding_hash", sa.String(71)),
        sa.Column("finding", sa.JSON()),
        sa.Column("packet", sa.JSON()),
    )


def downgrade() -> None:
    op.drop_table("strategy_certifications")
