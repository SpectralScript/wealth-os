"""建立版本化 SourceSelectionPolicy 与有序候选项

Revision ID: 20260729_0098
Revises: 20260729_0097
Create Date: 2026-07-29
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260729_0098"
down_revision: str | None = "20260729_0097"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "data_platform"


def upgrade() -> None:
    op.create_table(
        "source_selection_policies",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("data_asset_id", sa.String(36), nullable=False),
        sa.Column("data_contract_id", sa.String(36), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column(
            "status",
            sa.String(24),
            server_default=sa.text("'draft'"),
            nullable=False,
        ),
        sa.Column("selection_granularity", sa.String(24), nullable=False),
        sa.Column("fallback_policy", sa.JSON(), nullable=False),
        sa.Column("mixed_source_policy", sa.JSON(), nullable=False),
        sa.Column("quality_thresholds", sa.JSON(), nullable=False),
        sa.Column("quota_budget", sa.JSON(), nullable=False),
        sa.Column("manual_approval_rules", sa.JSON(), nullable=False),
        sa.Column("definition_hash", sa.String(71), nullable=False),
        sa.Column("created_by", sa.String(160), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("activated_at", sa.DateTime(timezone=True)),
        sa.Column("deprecated_at", sa.DateTime(timezone=True)),
        sa.Column("retired_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint(
            "version >= 1",
            name="ck_source_selection_policies_version_positive",
        ),
        sa.CheckConstraint(
            "status IN ('draft', 'validating', 'active', 'deprecated', 'retired')",
            name="ck_source_selection_policies_status",
        ),
        sa.CheckConstraint(
            "selection_granularity IN ('run', 'market', 'partition', 'instrument')",
            name="ck_source_selection_policies_granularity",
        ),
        sa.CheckConstraint(
            "(status IN ('active', 'deprecated', 'retired') "
            "AND activated_at IS NOT NULL) "
            "OR (status IN ('draft', 'validating') AND activated_at IS NULL)",
            name="ck_source_selection_policies_activated_status",
        ),
        sa.ForeignKeyConstraint(
            ["data_asset_id"],
            [f"{SCHEMA}.data_assets.id"],
            name="fk_source_selection_policies_asset",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["data_contract_id", "data_asset_id"],
            [
                f"{SCHEMA}.data_contracts.id",
                f"{SCHEMA}.data_contracts.data_asset_id",
            ],
            name="fk_source_selection_policies_contract_asset",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_source_selection_policies"),
        sa.UniqueConstraint(
            "id",
            "data_contract_id",
            name="uq_source_selection_policies_id_contract",
        ),
        sa.UniqueConstraint(
            "data_contract_id",
            "version",
            name="uq_source_selection_policies_contract_version",
        ),
        schema=SCHEMA,
    )
    op.create_index(
        "ix_source_selection_policies_asset",
        "source_selection_policies",
        ["data_asset_id"],
        schema=SCHEMA,
    )
    op.create_index(
        "ix_source_selection_policies_contract",
        "source_selection_policies",
        ["data_contract_id"],
        schema=SCHEMA,
    )
    op.create_index(
        "uq_source_selection_policies_active_contract",
        "source_selection_policies",
        ["data_contract_id"],
        unique=True,
        schema=SCHEMA,
        postgresql_where=sa.text("status = 'active'"),
        sqlite_where=sa.text("status = 'active'"),
    )

    op.create_table(
        "source_selection_policy_entries",
        sa.Column("source_selection_policy_id", sa.String(36), nullable=False),
        sa.Column("priority", sa.Integer(), nullable=False),
        sa.Column("data_contract_id", sa.String(36), nullable=False),
        sa.Column("role", sa.String(24), nullable=False),
        sa.Column("materialization_definition_id", sa.String(36), nullable=False),
        sa.Column("source_id", sa.String(36), nullable=False),
        sa.Column("source_stream_id", sa.String(36)),
        sa.Column("coverage_filter", sa.JSON(), nullable=False),
        sa.Column("enabled", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.CheckConstraint(
            "priority >= 1",
            name="ck_source_selection_policy_entries_priority",
        ),
        sa.CheckConstraint(
            "role IN ('primary', 'fallback', 'cross_check')",
            name="ck_source_selection_policy_entries_role",
        ),
        sa.ForeignKeyConstraint(
            ["source_selection_policy_id", "data_contract_id"],
            [
                f"{SCHEMA}.source_selection_policies.id",
                f"{SCHEMA}.source_selection_policies.data_contract_id",
            ],
            name="fk_source_selection_entries_policy_contract",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["materialization_definition_id", "data_contract_id"],
            [
                f"{SCHEMA}.materialization_definitions.id",
                f"{SCHEMA}.materialization_definitions.data_contract_id",
            ],
            name="fk_source_selection_entries_definition_contract",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["source_id"],
            [f"{SCHEMA}.data_sources.id"],
            name="fk_source_selection_entries_source",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["source_stream_id", "source_id"],
            [
                f"{SCHEMA}.source_streams.id",
                f"{SCHEMA}.source_streams.source_id",
            ],
            name="fk_source_selection_entries_source_stream",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint(
            "source_selection_policy_id",
            "priority",
            name="pk_source_selection_policy_entries",
        ),
        schema=SCHEMA,
    )
    op.create_index(
        "ix_source_selection_entries_definition",
        "source_selection_policy_entries",
        ["materialization_definition_id"],
        schema=SCHEMA,
    )
    op.create_index(
        "ix_source_selection_entries_source",
        "source_selection_policy_entries",
        ["source_id"],
        schema=SCHEMA,
    )
    op.create_index(
        "ix_source_selection_entries_source_stream",
        "source_selection_policy_entries",
        ["source_stream_id"],
        schema=SCHEMA,
    )
    _create_source_selection_guards()


def downgrade() -> None:
    _drop_source_selection_guards()
    op.drop_index(
        "ix_source_selection_entries_source_stream",
        table_name="source_selection_policy_entries",
        schema=SCHEMA,
    )
    op.drop_index(
        "ix_source_selection_entries_source",
        table_name="source_selection_policy_entries",
        schema=SCHEMA,
    )
    op.drop_index(
        "ix_source_selection_entries_definition",
        table_name="source_selection_policy_entries",
        schema=SCHEMA,
    )
    op.drop_table("source_selection_policy_entries", schema=SCHEMA)
    op.drop_index(
        "uq_source_selection_policies_active_contract",
        table_name="source_selection_policies",
        schema=SCHEMA,
    )
    op.drop_index(
        "ix_source_selection_policies_contract",
        table_name="source_selection_policies",
        schema=SCHEMA,
    )
    op.drop_index(
        "ix_source_selection_policies_asset",
        table_name="source_selection_policies",
        schema=SCHEMA,
    )
    op.drop_table("source_selection_policies", schema=SCHEMA)


def _create_source_selection_guards() -> None:
    dialect = op.get_bind().dialect.name
    if dialect == "postgresql":
        op.execute(
            f"""
            CREATE FUNCTION {SCHEMA}.protect_source_selection_policy()
            RETURNS trigger
            LANGUAGE plpgsql
            AS $$
            BEGIN
                IF TG_OP = 'DELETE' AND OLD.status <> 'draft' THEN
                    RAISE EXCEPTION
                        '已进入验证或发布生命周期的 SourceSelectionPolicy 不可删除';
                END IF;
                IF TG_OP = 'UPDATE' AND OLD.status = 'active' AND (
                    NEW.status <> 'deprecated'
                    OR (
                        to_jsonb(NEW) - ARRAY['status', 'deprecated_at']
                    ) IS DISTINCT FROM (
                        to_jsonb(OLD) - ARRAY['status', 'deprecated_at']
                    )
                ) THEN
                    RAISE EXCEPTION
                        'active SourceSelectionPolicy 不可改写；必须创建新 version';
                END IF;
                IF TG_OP = 'DELETE' THEN
                    RETURN OLD;
                END IF;
                RETURN NEW;
            END;
            $$
            """
        )
        op.execute(
            f"""
            CREATE TRIGGER trg_source_selection_policies_protect
            BEFORE UPDATE OR DELETE ON {SCHEMA}.source_selection_policies
            FOR EACH ROW
            EXECUTE FUNCTION {SCHEMA}.protect_source_selection_policy()
            """
        )
        op.execute(
            f"""
            CREATE FUNCTION {SCHEMA}.protect_source_selection_entry()
            RETURNS trigger
            LANGUAGE plpgsql
            AS $$
            DECLARE
                parent_id text;
                parent_status text;
            BEGIN
                parent_id := CASE
                    WHEN TG_OP = 'DELETE' THEN OLD.source_selection_policy_id
                    ELSE NEW.source_selection_policy_id
                END;
                SELECT status INTO parent_status
                FROM {SCHEMA}.source_selection_policies
                WHERE id = parent_id;
                IF parent_status IS NOT NULL AND parent_status <> 'draft' THEN
                    RAISE EXCEPTION
                        '只有 draft SourceSelectionPolicy 可以修改候选项';
                END IF;
                IF TG_OP = 'DELETE' THEN
                    RETURN OLD;
                END IF;
                RETURN NEW;
            END;
            $$
            """
        )
        op.execute(
            f"""
            CREATE TRIGGER trg_source_selection_entries_protect
            BEFORE INSERT OR UPDATE OR DELETE
            ON {SCHEMA}.source_selection_policy_entries
            FOR EACH ROW
            EXECUTE FUNCTION {SCHEMA}.protect_source_selection_entry()
            """
        )
    elif dialect == "sqlite":
        immutable_columns = (
            "id",
            "data_asset_id",
            "data_contract_id",
            "version",
            "selection_granularity",
            "fallback_policy",
            "mixed_source_policy",
            "quality_thresholds",
            "quota_budget",
            "manual_approval_rules",
            "definition_hash",
            "created_by",
            "created_at",
            "activated_at",
            "retired_at",
        )
        unchanged = "\n              AND ".join(
            f"NEW.{column} IS OLD.{column}" for column in immutable_columns
        )
        op.execute(
            f"""
            CREATE TRIGGER trg_source_selection_policies_active_immutable
            BEFORE UPDATE ON source_selection_policies
            WHEN OLD.status = 'active'
              AND NOT (
                  NEW.status = 'deprecated'
              AND {unchanged}
              )
            BEGIN
                SELECT RAISE(
                    ABORT,
                    'active SourceSelectionPolicy 不可改写；必须创建新 version'
                );
            END
            """
        )
        op.execute(
            """
            CREATE TRIGGER trg_source_selection_policies_no_published_delete
            BEFORE DELETE ON source_selection_policies
            WHEN OLD.status <> 'draft'
            BEGIN
                SELECT RAISE(
                    ABORT,
                    '已进入验证或发布生命周期的 SourceSelectionPolicy 不可删除'
                );
            END
            """
        )
        for operation in ("INSERT", "UPDATE", "DELETE"):
            row_alias = "OLD" if operation == "DELETE" else "NEW"
            op.execute(
                f"""
                CREATE TRIGGER trg_source_selection_entries_{operation.lower()}_draft
                BEFORE {operation} ON source_selection_policy_entries
                WHEN COALESCE(
                    (
                        SELECT status
                        FROM source_selection_policies
                        WHERE id = {row_alias}.source_selection_policy_id
                    ),
                    'draft'
                ) <> 'draft'
                BEGIN
                    SELECT RAISE(
                        ABORT,
                        '只有 draft SourceSelectionPolicy 可以修改候选项'
                    );
                END
                """
            )


def _drop_source_selection_guards() -> None:
    dialect = op.get_bind().dialect.name
    if dialect == "postgresql":
        op.execute(
            f"DROP TRIGGER IF EXISTS trg_source_selection_entries_protect "
            f"ON {SCHEMA}.source_selection_policy_entries"
        )
        op.execute(
            f"DROP FUNCTION IF EXISTS {SCHEMA}.protect_source_selection_entry()"
        )
        op.execute(
            f"DROP TRIGGER IF EXISTS trg_source_selection_policies_protect "
            f"ON {SCHEMA}.source_selection_policies"
        )
        op.execute(
            f"DROP FUNCTION IF EXISTS {SCHEMA}.protect_source_selection_policy()"
        )
    elif dialect == "sqlite":
        for operation in ("insert", "update", "delete"):
            op.execute(
                f"DROP TRIGGER IF EXISTS trg_source_selection_entries_{operation}_draft"
            )
        op.execute(
            "DROP TRIGGER IF EXISTS "
            "trg_source_selection_policies_no_published_delete"
        )
        op.execute(
            "DROP TRIGGER IF EXISTS "
            "trg_source_selection_policies_active_immutable"
        )
