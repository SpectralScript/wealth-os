"""保存前向模拟持有的追加观察时点。"""

import sqlalchemy as sa

from alembic import op

revision = "20261128_0171"
down_revision = "20261128_0170"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "holding_observations",
        sa.Column(
            "holding_id", sa.String(36), sa.ForeignKey("holding_studies.id"), primary_key=True
        ),
        sa.Column("revision", sa.Integer(), primary_key=True),
        sa.Column(
            "evidence_id", sa.String(36), sa.ForeignKey("research_evidence.id"), nullable=False
        ),
        sa.Column("fingerprint", sa.String(64), nullable=False),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("packet", sa.JSON(), nullable=False),
        sa.Column("report", sa.JSON(), nullable=False),
        sa.UniqueConstraint("holding_id", "fingerprint", name="uq_holding_observation_fingerprint"),
    )


def downgrade() -> None:
    op.drop_table("holding_observations")
