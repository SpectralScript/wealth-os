"""登记因子研究范围、证据与生命周期事件。"""

import sqlalchemy as sa

from alembic import op

revision = "20261204_0183"
down_revision = "20261202_0182"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "factor_study_evidence",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("owner_subject", sa.String(100), nullable=False),
        sa.Column("definition_id", sa.String(120), nullable=False),
        sa.Column("evaluation_id", sa.String(71), nullable=False),
        sa.Column("workspace_key", sa.String(64), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "owner_subject", "evaluation_id", name="uq_factor_study_owner_evaluation"
        ),
    )
    op.create_index(
        "ix_factor_study_owner_factor",
        "factor_study_evidence",
        ["owner_subject", "definition_id", "created_at"],
    )
    op.create_table(
        "factor_lifecycles",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("owner_subject", sa.String(100), nullable=False),
        sa.Column("definition_id", sa.String(120), nullable=False),
        sa.Column("scope_hash", sa.String(64), nullable=False),
        sa.Column(
            "study_id", sa.String(36), sa.ForeignKey("factor_study_evidence.id"), nullable=False
        ),
        sa.Column("stage", sa.String(16), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("owner_subject", "scope_hash", name="uq_factor_lifecycle_owner_scope"),
        sa.CheckConstraint("revision >= 1", name="ck_factor_lifecycle_revision"),
        sa.CheckConstraint(
            "stage IN ('candidate','implemented','validated','approved',"
            "'monitoring','paused','deprecated')",
            name="ck_factor_lifecycle_stage",
        ),
    )
    op.create_index(
        "ix_factor_lifecycle_owner_factor",
        "factor_lifecycles",
        ["owner_subject", "definition_id", "updated_at"],
    )
    op.create_table(
        "factor_lifecycle_events",
        sa.Column(
            "lifecycle_id",
            sa.String(36),
            sa.ForeignKey("factor_lifecycles.id"),
            primary_key=True,
        ),
        sa.Column("revision", sa.Integer(), primary_key=True),
        sa.Column("actor_subject", sa.String(100), nullable=False),
        sa.Column("action", sa.String(16), nullable=False),
        sa.Column("previous_stage", sa.String(16), nullable=True),
        sa.Column("stage", sa.String(16), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("context", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("factor_lifecycle_events")
    op.drop_index("ix_factor_lifecycle_owner_factor", table_name="factor_lifecycles")
    op.drop_table("factor_lifecycles")
    op.drop_index("ix_factor_study_owner_factor", table_name="factor_study_evidence")
    op.drop_table("factor_study_evidence")
