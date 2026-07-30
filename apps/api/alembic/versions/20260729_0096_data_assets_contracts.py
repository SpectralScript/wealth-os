"""建立 DataAsset 与版本化 DataContract

Revision ID: 20260729_0096
Revises: 20260729_0095
Create Date: 2026-07-29
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260729_0096"
down_revision: str | None = "20260729_0095"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "data_platform"


def upgrade() -> None:
    op.create_table(
        "data_assets",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("asset_key", sa.String(128), nullable=False),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("description", sa.String(4000), nullable=False),
        sa.Column("domain", sa.String(96), nullable=False),
        sa.Column("owner", sa.String(160), nullable=False),
        sa.Column("asset_kind", sa.String(24), nullable=False),
        sa.Column("classification", sa.String(24), nullable=False),
        sa.Column("visibility", sa.String(24), nullable=False),
        sa.Column(
            "status",
            sa.String(24),
            server_default=sa.text("'active'"),
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deprecated_at", sa.DateTime(timezone=True)),
        sa.Column("retired_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint(
            "asset_kind IN ('reference', 'timeseries', 'event', 'document', 'derived')",
            name="ck_data_assets_asset_kind",
        ),
        sa.CheckConstraint(
            "classification IN ('public', 'internal', 'confidential', 'restricted')",
            name="ck_data_assets_classification",
        ),
        sa.CheckConstraint(
            "visibility IN ('private', 'domain', 'organization', 'public')",
            name="ck_data_assets_visibility",
        ),
        sa.CheckConstraint(
            "status IN ('active', 'deprecated', 'retired')",
            name="ck_data_assets_status",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_data_assets"),
        sa.UniqueConstraint("asset_key", name="uq_data_assets_asset_key"),
        schema=SCHEMA,
    )
    op.create_index(
        "ix_data_assets_domain",
        "data_assets",
        ["domain"],
        schema=SCHEMA,
    )

    op.create_table(
        "data_contracts",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("data_asset_id", sa.String(36), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column(
            "status",
            sa.String(24),
            server_default=sa.text("'draft'"),
            nullable=False,
        ),
        sa.Column("schema_definition", sa.JSON(), nullable=False),
        sa.Column("schema_hash", sa.String(71), nullable=False),
        sa.Column("primary_key", sa.JSON(), nullable=False),
        sa.Column("entity_keys", sa.JSON(), nullable=False),
        sa.Column("grain", sa.JSON(), nullable=False),
        sa.Column("partition_spec", sa.JSON(), nullable=False),
        sa.Column("sort_spec", sa.JSON(), nullable=False),
        sa.Column("effective_time_field", sa.String(128), nullable=False),
        sa.Column("known_time_field", sa.String(128), nullable=False),
        sa.Column("ingested_time_field", sa.String(128), nullable=False),
        sa.Column("timezone", sa.String(64), nullable=False),
        sa.Column("frequency", sa.String(64), nullable=False),
        sa.Column("currency_semantics", sa.JSON(), nullable=False),
        sa.Column("normalization_semantics", sa.JSON(), nullable=False),
        sa.Column("contract_constraints", sa.JSON(), nullable=False),
        sa.Column("freshness_policy", sa.JSON(), nullable=False),
        sa.Column("retention_policy", sa.JSON(), nullable=False),
        sa.Column("storage_policy", sa.JSON(), nullable=False),
        sa.Column("preview_policy", sa.JSON(), nullable=False),
        sa.Column("access_policy", sa.JSON(), nullable=False),
        sa.Column("default_quality_policy_version_id", sa.String(36)),
        sa.Column("compatibility", sa.String(24)),
        sa.Column("definition_hash", sa.String(71), nullable=False),
        sa.Column("created_by", sa.String(160), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deprecated_at", sa.DateTime(timezone=True)),
        sa.Column("retired_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint(
            "version >= 1",
            name="ck_data_contracts_version_positive",
        ),
        sa.CheckConstraint(
            "status IN ('draft', 'validating', 'active', 'deprecated', 'retired')",
            name="ck_data_contracts_status",
        ),
        sa.CheckConstraint(
            "compatibility IS NULL "
            "OR compatibility IN ('backward', 'forward', 'breaking')",
            name="ck_data_contracts_compatibility",
        ),
        sa.CheckConstraint(
            "(version = 1 AND compatibility IS NULL) "
            "OR (version > 1 AND compatibility IS NOT NULL)",
            name="ck_data_contracts_compatibility_version",
        ),
        sa.CheckConstraint(
            "(status IN ('active', 'deprecated', 'retired') "
            "AND published_at IS NOT NULL) "
            "OR (status IN ('draft', 'validating') AND published_at IS NULL)",
            name="ck_data_contracts_published_status",
        ),
        sa.ForeignKeyConstraint(
            ["data_asset_id"],
            [f"{SCHEMA}.data_assets.id"],
            name="fk_data_contracts_data_asset_id_data_assets",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_data_contracts"),
        sa.UniqueConstraint(
            "id",
            "data_asset_id",
            name="uq_data_contracts_id_data_asset_id",
        ),
        sa.UniqueConstraint(
            "data_asset_id",
            "version",
            name="uq_data_contracts_data_asset_id_version",
        ),
        schema=SCHEMA,
    )
    op.create_index(
        "ix_data_contracts_data_asset_id",
        "data_contracts",
        ["data_asset_id"],
        schema=SCHEMA,
    )
    op.create_index(
        "uq_data_contracts_active_asset",
        "data_contracts",
        ["data_asset_id"],
        unique=True,
        schema=SCHEMA,
        postgresql_where=sa.text("status = 'active'"),
        sqlite_where=sa.text("status = 'active'"),
    )
    _create_identity_and_contract_guards()


def downgrade() -> None:
    _drop_identity_and_contract_guards()
    op.drop_index(
        "uq_data_contracts_active_asset",
        table_name="data_contracts",
        schema=SCHEMA,
    )
    op.drop_index(
        "ix_data_contracts_data_asset_id",
        table_name="data_contracts",
        schema=SCHEMA,
    )
    op.drop_table("data_contracts", schema=SCHEMA)
    op.drop_index(
        "ix_data_assets_domain",
        table_name="data_assets",
        schema=SCHEMA,
    )
    op.drop_table("data_assets", schema=SCHEMA)


def _create_identity_and_contract_guards() -> None:
    dialect = op.get_bind().dialect.name
    if dialect == "postgresql":
        op.execute(
            f"""
            CREATE FUNCTION {SCHEMA}.protect_data_asset_identity()
            RETURNS trigger
            LANGUAGE plpgsql
            AS $$
            BEGIN
                IF TG_OP = 'DELETE' THEN
                    RAISE EXCEPTION 'DataAsset 是永久目录身份，不能删除；请使用 retired';
                END IF;
                IF NEW.id IS DISTINCT FROM OLD.id
                   OR NEW.asset_key IS DISTINCT FROM OLD.asset_key
                   OR NEW.asset_kind IS DISTINCT FROM OLD.asset_kind
                   OR NEW.created_at IS DISTINCT FROM OLD.created_at THEN
                    RAISE EXCEPTION 'DataAsset 稳定身份不可原地修改';
                END IF;
                RETURN NEW;
            END;
            $$
            """
        )
        op.execute(
            f"""
            CREATE TRIGGER trg_data_assets_protect_identity
            BEFORE UPDATE OR DELETE ON {SCHEMA}.data_assets
            FOR EACH ROW
            EXECUTE FUNCTION {SCHEMA}.protect_data_asset_identity()
            """
        )
        op.execute(
            f"""
            CREATE FUNCTION {SCHEMA}.protect_data_contract_revision()
            RETURNS trigger
            LANGUAGE plpgsql
            AS $$
            BEGIN
                IF TG_OP = 'DELETE' AND OLD.status <> 'draft' THEN
                    RAISE EXCEPTION '已进入验证或发布生命周期的 DataContract 不可删除';
                END IF;
                IF TG_OP = 'UPDATE' AND OLD.status = 'active' AND (
                    NEW.status <> 'deprecated'
                    OR (
                        to_jsonb(NEW) - ARRAY['status', 'deprecated_at']
                    ) IS DISTINCT FROM (
                        to_jsonb(OLD) - ARRAY['status', 'deprecated_at']
                    )
                ) THEN
                    RAISE EXCEPTION 'active DataContract 不可原地改写；必须创建新 version';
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
            CREATE TRIGGER trg_data_contracts_protect_revision
            BEFORE UPDATE OR DELETE ON {SCHEMA}.data_contracts
            FOR EACH ROW
            EXECUTE FUNCTION {SCHEMA}.protect_data_contract_revision()
            """
        )
    elif dialect == "sqlite":
        op.execute(
            """
            CREATE TRIGGER trg_data_assets_no_delete
            BEFORE DELETE ON data_assets
            BEGIN
                SELECT RAISE(
                    ABORT,
                    'DataAsset 是永久目录身份，不能删除；请使用 retired'
                );
            END
            """
        )
        op.execute(
            """
            CREATE TRIGGER trg_data_assets_immutable_identity
            BEFORE UPDATE ON data_assets
            WHEN NEW.id IS NOT OLD.id
              OR NEW.asset_key IS NOT OLD.asset_key
              OR NEW.asset_kind IS NOT OLD.asset_kind
              OR NEW.created_at IS NOT OLD.created_at
            BEGIN
                SELECT RAISE(ABORT, 'DataAsset 稳定身份不可原地修改');
            END
            """
        )
        immutable_contract_columns = (
            "id",
            "data_asset_id",
            "version",
            "schema_definition",
            "schema_hash",
            "primary_key",
            "entity_keys",
            "grain",
            "partition_spec",
            "sort_spec",
            "effective_time_field",
            "known_time_field",
            "ingested_time_field",
            "timezone",
            "frequency",
            "currency_semantics",
            "normalization_semantics",
            "contract_constraints",
            "freshness_policy",
            "retention_policy",
            "storage_policy",
            "preview_policy",
            "access_policy",
            "default_quality_policy_version_id",
            "compatibility",
            "definition_hash",
            "created_by",
            "published_at",
            "created_at",
            "retired_at",
        )
        unchanged = "\n              AND ".join(
            f"NEW.{column} IS OLD.{column}" for column in immutable_contract_columns
        )
        op.execute(
            f"""
            CREATE TRIGGER trg_data_contracts_active_immutable
            BEFORE UPDATE ON data_contracts
            WHEN OLD.status = 'active'
              AND NOT (
                  NEW.status = 'deprecated'
              AND {unchanged}
              )
            BEGIN
                SELECT RAISE(
                    ABORT,
                    'active DataContract 不可原地改写；必须创建新 version'
                );
            END
            """
        )
        op.execute(
            """
            CREATE TRIGGER trg_data_contracts_no_published_delete
            BEFORE DELETE ON data_contracts
            WHEN OLD.status <> 'draft'
            BEGIN
                SELECT RAISE(
                    ABORT,
                    '已进入验证或发布生命周期的 DataContract 不可删除'
                );
            END
            """
        )


def _drop_identity_and_contract_guards() -> None:
    dialect = op.get_bind().dialect.name
    if dialect == "postgresql":
        op.execute(
            f"DROP TRIGGER IF EXISTS trg_data_contracts_protect_revision "
            f"ON {SCHEMA}.data_contracts"
        )
        op.execute(
            f"DROP FUNCTION IF EXISTS {SCHEMA}.protect_data_contract_revision()"
        )
        op.execute(
            f"DROP TRIGGER IF EXISTS trg_data_assets_protect_identity "
            f"ON {SCHEMA}.data_assets"
        )
        op.execute(f"DROP FUNCTION IF EXISTS {SCHEMA}.protect_data_asset_identity()")
    elif dialect == "sqlite":
        op.execute("DROP TRIGGER IF EXISTS trg_data_contracts_no_published_delete")
        op.execute("DROP TRIGGER IF EXISTS trg_data_contracts_active_immutable")
        op.execute("DROP TRIGGER IF EXISTS trg_data_assets_immutable_identity")
        op.execute("DROP TRIGGER IF EXISTS trg_data_assets_no_delete")
