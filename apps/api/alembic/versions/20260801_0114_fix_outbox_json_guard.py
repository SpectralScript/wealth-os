"""修复 PostgreSQL outbox JSON 载荷不可变触发器。

Revision ID: 20260801_0114
Revises: 20260731_0113
"""

from collections.abc import Sequence

from alembic import op

revision: str = "20260801_0114"
down_revision: str | None = "20260731_0113"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "data_platform"


def _replace_function() -> None:
    op.execute(
        f"""
        CREATE OR REPLACE FUNCTION {SCHEMA}.protect_outbox_event_identity()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        BEGIN
            IF TG_OP = 'DELETE' THEN
                RAISE EXCEPTION 'outbox 事件不可删除';
            END IF;
            IF NEW.id IS DISTINCT FROM OLD.id
               OR NEW.aggregate_type IS DISTINCT FROM OLD.aggregate_type
               OR NEW.aggregate_id IS DISTINCT FROM OLD.aggregate_id
               OR NEW.event_type IS DISTINCT FROM OLD.event_type
               OR NEW.event_version IS DISTINCT FROM OLD.event_version
               OR NEW.payload::jsonb IS DISTINCT FROM OLD.payload::jsonb
               OR NEW.payload_hash IS DISTINCT FROM OLD.payload_hash
               OR NEW.created_at IS DISTINCT FROM OLD.created_at THEN
                RAISE EXCEPTION 'outbox 的业务身份、载荷和创建证据不可修改';
            END IF;
            IF NEW.status IS DISTINCT FROM OLD.status
               AND NOT (
                   (OLD.status = 'pending' AND NEW.status = 'publishing')
                   OR (
                       OLD.status = 'publishing'
                       AND NEW.status IN ('pending', 'published', 'dead_letter')
                   )
               ) THEN
                RAISE EXCEPTION 'outbox 投递状态转移非法';
            END IF;
            RETURN NEW;
        END;
        $$
        """
    )


def upgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        _replace_function()


def downgrade() -> None:
    # 降级 schema revision 时仍保留可执行的等价保护，避免重新引入 JSON 比较故障。
    if op.get_bind().dialect.name == "postgresql":
        _replace_function()
