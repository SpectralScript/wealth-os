"""支持带有基准、风控和执行版本的完整策略编号。"""

import sqlalchemy as sa

from alembic import op

revision = "20261217_0192"
down_revision = "20261213_0191"
branch_labels = None
depends_on = None


def resize(old: int, new: int, key_old: int, key_new: int) -> None:
    # SQLite 不执行 varchar 长度约束，也不支持直接修改字段类型。
    if op.get_bind().dialect.name == "sqlite":
        return
    op.alter_column(
        "resonance_runs",
        "strategy",
        existing_type=sa.String(old),
        type_=sa.String(new),
        existing_nullable=False,
    )
    op.alter_column(
        "resonance_runs",
        "active_key",
        existing_type=sa.String(key_old),
        type_=sa.String(key_new),
        existing_nullable=True,
    )


def upgrade() -> None:
    resize(12, 48, 60, 100)


def downgrade() -> None:
    if (
        op.get_bind()
        .execute(
            sa.text(
                "SELECT 1 FROM resonance_runs WHERE length(strategy)>12 "
                "OR length(active_key)>60 LIMIT 1"
            )
        )
        .first()
    ):
        raise RuntimeError("存在长策略编号，回退会截断记录，已停止")
    resize(48, 12, 100, 60)
