"""建立 MaterializationDefinition 与多输入关系

Revision ID: 20260729_0097
Revises: 20260729_0096
Create Date: 2026-07-29
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260729_0097"
down_revision: str | None = "20260729_0096"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "data_platform"


def upgrade() -> None:
    op.create_table(
        "materialization_definitions",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("data_contract_id", sa.String(36), nullable=False),
        sa.Column("code", sa.String(128), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column(
            "status",
            sa.String(24),
            server_default=sa.text("'draft'"),
            nullable=False,
        ),
        sa.Column("materialization_kind", sa.String(24), nullable=False),
        sa.Column("transform_ref", sa.String(128), nullable=False),
        sa.Column("transform_version", sa.Integer(), nullable=False),
        sa.Column("code_hash", sa.String(71), nullable=False),
        sa.Column("parameter_schema", sa.JSON(), nullable=False),
        sa.Column("default_parameters", sa.JSON(), nullable=False),
        sa.Column("output_schema_hash", sa.String(71), nullable=False),
        sa.Column("resource_policy", sa.JSON(), nullable=False),
        sa.Column("partition_planner_ref", sa.String(128), nullable=False),
        sa.Column("asset_check_codes", sa.JSON(), nullable=False),
        sa.Column("deterministic", sa.Boolean(), nullable=False),
        sa.Column("definition_hash", sa.String(71), nullable=False),
        sa.Column("created_by", sa.String(160), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("activated_at", sa.DateTime(timezone=True)),
        sa.Column("deprecated_at", sa.DateTime(timezone=True)),
        sa.Column("retired_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint(
            "version >= 1",
            name="ck_materialization_definitions_version_positive",
        ),
        sa.CheckConstraint(
            "transform_version >= 1",
            name="ck_materialization_definitions_transform_version_positive",
        ),
        sa.CheckConstraint(
            "status IN ('draft', 'testing', 'active', 'deprecated', 'retired')",
            name="ck_materialization_definitions_status",
        ),
        sa.CheckConstraint(
            "materialization_kind "
            "IN ('ingestion', 'transformation', 'import', 'document')",
            name="ck_materialization_definitions_kind",
        ),
        sa.CheckConstraint(
            "transform_ref NOT LIKE '%:%' AND transform_ref NOT LIKE '%.%'",
            name="ck_materialization_definitions_transform_registry",
        ),
        sa.CheckConstraint(
            "partition_planner_ref NOT LIKE '%:%' "
            "AND partition_planner_ref NOT LIKE '%.%'",
            name="ck_materialization_definitions_planner_registry",
        ),
        sa.CheckConstraint(
            "(status IN ('active', 'deprecated', 'retired') "
            "AND activated_at IS NOT NULL) "
            "OR (status IN ('draft', 'testing') AND activated_at IS NULL)",
            name="ck_materialization_definitions_activated_status",
        ),
        sa.ForeignKeyConstraint(
            ["data_contract_id"],
            [f"{SCHEMA}.data_contracts.id"],
            name="fk_materialization_definitions_contract",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_materialization_definitions"),
        sa.UniqueConstraint(
            "id",
            "data_contract_id",
            name="uq_materialization_definitions_id_contract",
        ),
        sa.UniqueConstraint(
            "code",
            "version",
            name="uq_materialization_definitions_code_version",
        ),
        schema=SCHEMA,
    )
    op.create_index(
        "ix_materialization_definitions_contract",
        "materialization_definitions",
        ["data_contract_id"],
        schema=SCHEMA,
    )
    op.create_index(
        "uq_materialization_definitions_active_code",
        "materialization_definitions",
        ["code"],
        unique=True,
        schema=SCHEMA,
        postgresql_where=sa.text("status = 'active'"),
        sqlite_where=sa.text("status = 'active'"),
    )

    op.create_table(
        "materialization_inputs",
        sa.Column("materialization_definition_id", sa.String(36), nullable=False),
        sa.Column("input_name", sa.String(96), nullable=False),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("input_kind", sa.String(24), nullable=False),
        sa.Column("stream_capability_code", sa.String(96)),
        sa.Column("upstream_asset_key", sa.String(128)),
        sa.Column("required", sa.Boolean(), nullable=False),
        sa.Column("join_role", sa.String(24), nullable=False),
        sa.Column("request_mapping", sa.JSON(), nullable=False),
        sa.Column("selection_policy", sa.JSON(), nullable=False),
        sa.Column("required_schema_hash", sa.String(71), nullable=False),
        sa.Column("allow_empty", sa.Boolean(), nullable=False),
        sa.Column("completeness_rule", sa.JSON(), nullable=False),
        sa.CheckConstraint(
            "sequence >= 1",
            name="ck_materialization_inputs_sequence_positive",
        ),
        sa.CheckConstraint(
            "input_kind IN ('source_stream', 'asset_snapshot')",
            name="ck_materialization_inputs_input_kind",
        ),
        sa.CheckConstraint(
            "join_role IN ('primary', 'lookup', 'enrichment', 'cross_check')",
            name="ck_materialization_inputs_join_role",
        ),
        sa.CheckConstraint(
            "(input_kind = 'source_stream' "
            "AND stream_capability_code IS NOT NULL AND upstream_asset_key IS NULL) "
            "OR (input_kind = 'asset_snapshot' "
            "AND stream_capability_code IS NULL AND upstream_asset_key IS NOT NULL)",
            name="ck_materialization_inputs_target",
        ),
        sa.ForeignKeyConstraint(
            ["materialization_definition_id"],
            [f"{SCHEMA}.materialization_definitions.id"],
            name="fk_materialization_inputs_definition",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["upstream_asset_key"],
            [f"{SCHEMA}.data_assets.asset_key"],
            name="fk_materialization_inputs_upstream_asset",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint(
            "materialization_definition_id",
            "input_name",
            name="pk_materialization_inputs",
        ),
        sa.UniqueConstraint(
            "materialization_definition_id",
            "sequence",
            name="uq_materialization_inputs_definition_sequence",
        ),
        schema=SCHEMA,
    )
    op.create_index(
        "ix_materialization_inputs_upstream_asset",
        "materialization_inputs",
        ["upstream_asset_key"],
        schema=SCHEMA,
    )
    _create_materialization_guards()


def downgrade() -> None:
    _drop_materialization_guards()
    op.drop_index(
        "ix_materialization_inputs_upstream_asset",
        table_name="materialization_inputs",
        schema=SCHEMA,
    )
    op.drop_table("materialization_inputs", schema=SCHEMA)
    op.drop_index(
        "uq_materialization_definitions_active_code",
        table_name="materialization_definitions",
        schema=SCHEMA,
    )
    op.drop_index(
        "ix_materialization_definitions_contract",
        table_name="materialization_definitions",
        schema=SCHEMA,
    )
    op.drop_table("materialization_definitions", schema=SCHEMA)


def _create_materialization_guards() -> None:
    dialect = op.get_bind().dialect.name
    if dialect == "postgresql":
        op.execute(
            f"""
            CREATE FUNCTION {SCHEMA}.protect_materialization_revision()
            RETURNS trigger
            LANGUAGE plpgsql
            AS $$
            BEGIN
                IF TG_OP = 'DELETE' AND OLD.status <> 'draft' THEN
                    RAISE EXCEPTION
                        '已进入测试或发布生命周期的 MaterializationDefinition 不可删除';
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
                        'active MaterializationDefinition 不可改写；必须创建新 version';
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
            CREATE TRIGGER trg_materialization_definitions_protect
            BEFORE UPDATE OR DELETE ON {SCHEMA}.materialization_definitions
            FOR EACH ROW
            EXECUTE FUNCTION {SCHEMA}.protect_materialization_revision()
            """
        )
        op.execute(
            f"""
            CREATE FUNCTION {SCHEMA}.protect_materialization_input()
            RETURNS trigger
            LANGUAGE plpgsql
            AS $$
            DECLARE
                parent_id text;
                parent_status text;
            BEGIN
                parent_id := CASE
                    WHEN TG_OP = 'DELETE' THEN OLD.materialization_definition_id
                    ELSE NEW.materialization_definition_id
                END;
                SELECT status INTO parent_status
                FROM {SCHEMA}.materialization_definitions
                WHERE id = parent_id;
                IF parent_status IS NOT NULL AND parent_status <> 'draft' THEN
                    RAISE EXCEPTION
                        '只有 draft MaterializationDefinition 可以修改输入';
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
            CREATE TRIGGER trg_materialization_inputs_protect
            BEFORE INSERT OR UPDATE OR DELETE ON {SCHEMA}.materialization_inputs
            FOR EACH ROW
            EXECUTE FUNCTION {SCHEMA}.protect_materialization_input()
            """
        )
    elif dialect == "sqlite":
        immutable_columns = (
            "id",
            "data_contract_id",
            "code",
            "version",
            "materialization_kind",
            "transform_ref",
            "transform_version",
            "code_hash",
            "parameter_schema",
            "default_parameters",
            "output_schema_hash",
            "resource_policy",
            "partition_planner_ref",
            "asset_check_codes",
            "deterministic",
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
            CREATE TRIGGER trg_materialization_definitions_active_immutable
            BEFORE UPDATE ON materialization_definitions
            WHEN OLD.status = 'active'
              AND NOT (
                  NEW.status = 'deprecated'
              AND {unchanged}
              )
            BEGIN
                SELECT RAISE(
                    ABORT,
                    'active MaterializationDefinition 不可改写；必须创建新 version'
                );
            END
            """
        )
        op.execute(
            """
            CREATE TRIGGER trg_materialization_definitions_no_published_delete
            BEFORE DELETE ON materialization_definitions
            WHEN OLD.status <> 'draft'
            BEGIN
                SELECT RAISE(
                    ABORT,
                    '已进入测试或发布生命周期的 MaterializationDefinition 不可删除'
                );
            END
            """
        )
        for operation in ("INSERT", "UPDATE", "DELETE"):
            row_alias = "OLD" if operation == "DELETE" else "NEW"
            op.execute(
                f"""
                CREATE TRIGGER trg_materialization_inputs_{operation.lower()}_draft
                BEFORE {operation} ON materialization_inputs
                WHEN COALESCE(
                    (
                        SELECT status
                        FROM materialization_definitions
                        WHERE id = {row_alias}.materialization_definition_id
                    ),
                    'draft'
                ) <> 'draft'
                BEGIN
                    SELECT RAISE(
                        ABORT,
                        '只有 draft MaterializationDefinition 可以修改输入'
                    );
                END
                """
            )


def _drop_materialization_guards() -> None:
    dialect = op.get_bind().dialect.name
    if dialect == "postgresql":
        op.execute(
            f"DROP TRIGGER IF EXISTS trg_materialization_inputs_protect "
            f"ON {SCHEMA}.materialization_inputs"
        )
        op.execute(f"DROP FUNCTION IF EXISTS {SCHEMA}.protect_materialization_input()")
        op.execute(
            f"DROP TRIGGER IF EXISTS trg_materialization_definitions_protect "
            f"ON {SCHEMA}.materialization_definitions"
        )
        op.execute(
            f"DROP FUNCTION IF EXISTS {SCHEMA}.protect_materialization_revision()"
        )
    elif dialect == "sqlite":
        for operation in ("insert", "update", "delete"):
            op.execute(
                f"DROP TRIGGER IF EXISTS trg_materialization_inputs_{operation}_draft"
            )
        op.execute(
            "DROP TRIGGER IF EXISTS "
            "trg_materialization_definitions_no_published_delete"
        )
        op.execute(
            "DROP TRIGGER IF EXISTS "
            "trg_materialization_definitions_active_immutable"
        )
