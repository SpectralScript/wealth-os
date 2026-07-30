"""建立质量定义、用途门禁、检查事实与问题处置模型

Revision ID: 20260729_0099
Revises: 20260729_0098
Create Date: 2026-07-29
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260729_0099"
down_revision: str | None = "20260729_0098"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "data_platform"


def upgrade() -> None:
    _create_asset_check_definitions()
    _create_quality_policy_versions()
    _create_quality_policy_check_specs()
    _create_asset_check_results()
    _create_quality_issues()
    _create_quality_issue_result_links()
    _create_quality_guards()


def downgrade() -> None:
    _drop_quality_guards()
    op.drop_table("quality_issue_result_links", schema=SCHEMA)
    op.drop_index(
        "ix_quality_issues_status",
        table_name="quality_issues",
        schema=SCHEMA,
    )
    op.drop_index(
        "ix_quality_issues_owner",
        table_name="quality_issues",
        schema=SCHEMA,
    )
    op.drop_index(
        "ix_quality_issues_contract",
        table_name="quality_issues",
        schema=SCHEMA,
    )
    op.drop_index(
        "ix_quality_issues_asset",
        table_name="quality_issues",
        schema=SCHEMA,
    )
    op.drop_table("quality_issues", schema=SCHEMA)
    for index_name in (
        "ix_asset_check_results_materialization",
        "ix_asset_check_results_run",
        "ix_asset_check_results_contract",
        "ix_asset_check_results_asset",
        "ix_asset_check_results_policy",
        "ix_asset_check_results_definition",
    ):
        op.drop_index(
            index_name,
            table_name="asset_check_results",
            schema=SCHEMA,
        )
    op.drop_table("asset_check_results", schema=SCHEMA)
    op.drop_index(
        "ix_quality_policy_check_specs_definition",
        table_name="quality_policy_check_specs",
        schema=SCHEMA,
    )
    op.drop_table("quality_policy_check_specs", schema=SCHEMA)
    op.drop_index(
        "uq_quality_policy_versions_active_contract",
        table_name="quality_policy_versions",
        schema=SCHEMA,
    )
    op.drop_index(
        "ix_quality_policy_versions_contract",
        table_name="quality_policy_versions",
        schema=SCHEMA,
    )
    op.drop_table("quality_policy_versions", schema=SCHEMA)
    op.drop_index(
        "uq_asset_check_definitions_active_code",
        table_name="asset_check_definitions",
        schema=SCHEMA,
    )
    op.drop_table("asset_check_definitions", schema=SCHEMA)


def _create_asset_check_definitions() -> None:
    op.create_table(
        "asset_check_definitions",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("code", sa.String(96), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column(
            "status",
            sa.String(24),
            server_default=sa.text("'draft'"),
            nullable=False,
        ),
        sa.Column("target_kind", sa.String(24), nullable=False),
        sa.Column("target_ref", sa.JSON(), nullable=False),
        sa.Column("quality_dimension", sa.String(24), nullable=False),
        sa.Column("evaluator_ref", sa.String(128), nullable=False),
        sa.Column("parameters", sa.JSON(), nullable=False),
        sa.Column("default_severity", sa.String(24), nullable=False),
        sa.Column("execution_phase", sa.String(24), nullable=False),
        sa.Column("evidence_schema", sa.JSON(), nullable=False),
        sa.Column("definition_hash", sa.String(71), nullable=False),
        sa.Column("created_by", sa.String(160), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("activated_at", sa.DateTime(timezone=True)),
        sa.Column("deprecated_at", sa.DateTime(timezone=True)),
        sa.Column("retired_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint(
            "version >= 1",
            name="ck_asset_check_definitions_version_positive",
        ),
        sa.CheckConstraint(
            "status IN ('draft', 'validating', 'active', 'deprecated', 'retired')",
            name="ck_asset_check_definitions_status",
        ),
        sa.CheckConstraint(
            "target_kind IN ('asset', 'materialization', 'source', 'cross_source', 'serving')",
            name="ck_asset_check_definitions_target_kind",
        ),
        sa.CheckConstraint(
            "quality_dimension IN "
            "('validity', 'completeness', 'uniqueness', 'freshness', 'coverage', "
            "'identity', 'consistency', 'cross_source', 'business_rule')",
            name="ck_asset_check_definitions_quality_dimension",
        ),
        sa.CheckConstraint(
            "default_severity IN ('warning', 'error', 'critical')",
            name="ck_asset_check_definitions_default_severity",
        ),
        sa.CheckConstraint(
            "execution_phase IN ('pre_transform', 'post_transform', 'pre_release', 'scheduled')",
            name="ck_asset_check_definitions_execution_phase",
        ),
        sa.CheckConstraint(
            "evaluator_ref NOT LIKE '%:%' AND evaluator_ref NOT LIKE '%.%'",
            name="ck_asset_check_definitions_evaluator_registry_key",
        ),
        sa.CheckConstraint(
            "(status IN ('active', 'deprecated', 'retired') "
            "AND activated_at IS NOT NULL) "
            "OR (status IN ('draft', 'validating') AND activated_at IS NULL)",
            name="ck_asset_check_definitions_activated_status",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_asset_check_definitions"),
        sa.UniqueConstraint(
            "code",
            "version",
            name="uq_asset_check_definitions_code_version",
        ),
        sa.UniqueConstraint(
            "id",
            "code",
            "version",
            name="uq_asset_check_definitions_id_code_version",
        ),
        schema=SCHEMA,
    )
    op.create_index(
        "uq_asset_check_definitions_active_code",
        "asset_check_definitions",
        ["code"],
        unique=True,
        schema=SCHEMA,
        postgresql_where=sa.text("status = 'active'"),
        sqlite_where=sa.text("status = 'active'"),
    )


def _create_quality_policy_versions() -> None:
    op.create_table(
        "quality_policy_versions",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("data_contract_id", sa.String(36), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column(
            "status",
            sa.String(24),
            server_default=sa.text("'draft'"),
            nullable=False,
        ),
        sa.Column("research_gate", sa.JSON(), nullable=False),
        sa.Column("production_gate", sa.JSON(), nullable=False),
        sa.Column("waiver_policy", sa.JSON(), nullable=False),
        sa.Column("definition_hash", sa.String(71), nullable=False),
        sa.Column("created_by", sa.String(160), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("activated_at", sa.DateTime(timezone=True)),
        sa.Column("deprecated_at", sa.DateTime(timezone=True)),
        sa.Column("retired_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint(
            "version >= 1",
            name="ck_quality_policy_versions_version_positive",
        ),
        sa.CheckConstraint(
            "status IN ('draft', 'validating', 'active', 'deprecated', 'retired')",
            name="ck_quality_policy_versions_status",
        ),
        sa.CheckConstraint(
            "(status IN ('active', 'deprecated', 'retired') "
            "AND activated_at IS NOT NULL) "
            "OR (status IN ('draft', 'validating') AND activated_at IS NULL)",
            name="ck_quality_policy_versions_activated_status",
        ),
        sa.ForeignKeyConstraint(
            ["data_contract_id"],
            [f"{SCHEMA}.data_contracts.id"],
            name="fk_quality_policy_versions_contract",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_quality_policy_versions"),
        sa.UniqueConstraint(
            "id",
            "data_contract_id",
            name="uq_quality_policy_versions_id_contract",
        ),
        sa.UniqueConstraint(
            "data_contract_id",
            "version",
            name="uq_quality_policy_versions_contract_version",
        ),
        schema=SCHEMA,
    )
    op.create_index(
        "ix_quality_policy_versions_contract",
        "quality_policy_versions",
        ["data_contract_id"],
        schema=SCHEMA,
    )
    op.create_index(
        "uq_quality_policy_versions_active_contract",
        "quality_policy_versions",
        ["data_contract_id"],
        unique=True,
        schema=SCHEMA,
        postgresql_where=sa.text("status = 'active'"),
        sqlite_where=sa.text("status = 'active'"),
    )


def _create_quality_policy_check_specs() -> None:
    op.create_table(
        "quality_policy_check_specs",
        sa.Column("quality_policy_version_id", sa.String(36), nullable=False),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("data_contract_id", sa.String(36), nullable=False),
        sa.Column("asset_check_definition_id", sa.String(36), nullable=False),
        sa.Column("asset_check_code", sa.String(96), nullable=False),
        sa.Column("asset_check_version", sa.Integer(), nullable=False),
        sa.Column("required", sa.Boolean(), nullable=False),
        sa.Column("severity_override", sa.String(24)),
        sa.CheckConstraint(
            "sequence >= 1",
            name="ck_quality_policy_check_specs_sequence_positive",
        ),
        sa.CheckConstraint(
            "asset_check_version >= 1",
            name="ck_quality_policy_check_specs_check_version_positive",
        ),
        sa.CheckConstraint(
            "severity_override IS NULL OR severity_override IN ('warning', 'error', 'critical')",
            name="ck_quality_policy_check_specs_severity_override",
        ),
        sa.ForeignKeyConstraint(
            ["quality_policy_version_id", "data_contract_id"],
            [
                f"{SCHEMA}.quality_policy_versions.id",
                f"{SCHEMA}.quality_policy_versions.data_contract_id",
            ],
            name="fk_quality_policy_check_specs_policy_contract",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            [
                "asset_check_definition_id",
                "asset_check_code",
                "asset_check_version",
            ],
            [
                f"{SCHEMA}.asset_check_definitions.id",
                f"{SCHEMA}.asset_check_definitions.code",
                f"{SCHEMA}.asset_check_definitions.version",
            ],
            name="fk_quality_policy_check_specs_definition_version",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint(
            "quality_policy_version_id",
            "sequence",
            name="pk_quality_policy_check_specs",
        ),
        sa.UniqueConstraint(
            "quality_policy_version_id",
            "asset_check_definition_id",
            name="uq_quality_policy_check_specs_policy_definition",
        ),
        sa.UniqueConstraint(
            "quality_policy_version_id",
            "asset_check_code",
            name="uq_quality_policy_check_specs_policy_code",
        ),
        schema=SCHEMA,
    )
    op.create_index(
        "ix_quality_policy_check_specs_definition",
        "quality_policy_check_specs",
        ["asset_check_definition_id"],
        schema=SCHEMA,
    )


def _create_asset_check_results() -> None:
    op.create_table(
        "asset_check_results",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("asset_check_definition_id", sa.String(36), nullable=False),
        sa.Column("quality_policy_version_id", sa.String(36), nullable=False),
        sa.Column("data_asset_id", sa.String(36), nullable=False),
        sa.Column("data_contract_id", sa.String(36), nullable=False),
        # 运行事实表在下一修订建立，因此实际外键由 0100 添加。
        sa.Column("run_id", sa.String(36), nullable=False),
        sa.Column("asset_materialization_id", sa.String(36), nullable=False),
        sa.Column("partition_key", sa.JSON()),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("severity", sa.String(24), nullable=False),
        sa.Column("metrics", sa.JSON(), nullable=False),
        sa.Column("findings", sa.JSON(), nullable=False),
        sa.Column("evidence_refs", sa.JSON(), nullable=False),
        sa.Column("result_message", sa.String(4000)),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("result_hash", sa.String(71), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "status IN ('passed', 'failed', 'error', 'skipped')",
            name="ck_asset_check_results_status",
        ),
        sa.CheckConstraint(
            "severity IN ('info', 'warning', 'error', 'critical')",
            name="ck_asset_check_results_severity",
        ),
        sa.CheckConstraint(
            "completed_at >= started_at",
            name="ck_asset_check_results_execution_time_order",
        ),
        sa.CheckConstraint(
            "(status = 'passed' AND severity = 'info') "
            "OR (status = 'failed' AND severity IN ('warning', 'error', 'critical') "
            "AND json_array_length(findings) > 0) "
            "OR (status = 'error' AND severity IN ('error', 'critical') "
            "AND result_message IS NOT NULL) "
            "OR (status = 'skipped' AND severity = 'info' "
            "AND json_array_length(findings) = 0 AND result_message IS NOT NULL)",
            name="ck_asset_check_results_status_evidence",
        ),
        sa.ForeignKeyConstraint(
            ["asset_check_definition_id"],
            [f"{SCHEMA}.asset_check_definitions.id"],
            name="fk_asset_check_results_definition",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["data_asset_id"],
            [f"{SCHEMA}.data_assets.id"],
            name="fk_asset_check_results_asset",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["data_contract_id", "data_asset_id"],
            [
                f"{SCHEMA}.data_contracts.id",
                f"{SCHEMA}.data_contracts.data_asset_id",
            ],
            name="fk_asset_check_results_contract_asset",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["quality_policy_version_id", "data_contract_id"],
            [
                f"{SCHEMA}.quality_policy_versions.id",
                f"{SCHEMA}.quality_policy_versions.data_contract_id",
            ],
            name="fk_asset_check_results_policy_contract",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["quality_policy_version_id", "asset_check_definition_id"],
            [
                f"{SCHEMA}.quality_policy_check_specs.quality_policy_version_id",
                f"{SCHEMA}.quality_policy_check_specs.asset_check_definition_id",
            ],
            name="fk_asset_check_results_policy_check",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_asset_check_results"),
        sa.UniqueConstraint(
            "id",
            "data_asset_id",
            "data_contract_id",
            name="uq_asset_check_results_id_asset_contract",
        ),
        schema=SCHEMA,
    )
    for index_name, columns in (
        ("ix_asset_check_results_definition", ["asset_check_definition_id"]),
        ("ix_asset_check_results_policy", ["quality_policy_version_id"]),
        ("ix_asset_check_results_asset", ["data_asset_id"]),
        ("ix_asset_check_results_contract", ["data_contract_id"]),
        ("ix_asset_check_results_run", ["run_id"]),
        ("ix_asset_check_results_materialization", ["asset_materialization_id"]),
    ):
        op.create_index(
            index_name,
            "asset_check_results",
            columns,
            schema=SCHEMA,
        )


def _create_quality_issues() -> None:
    op.create_table(
        "quality_issues",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("data_asset_id", sa.String(36), nullable=False),
        sa.Column("data_contract_id", sa.String(36), nullable=False),
        sa.Column(
            "status",
            sa.String(24),
            server_default=sa.text("'open'"),
            nullable=False,
        ),
        sa.Column("title", sa.String(240), nullable=False),
        sa.Column("description", sa.String(8000), nullable=False),
        sa.Column("owner", sa.String(160)),
        sa.Column("resolution", sa.String(8000)),
        sa.Column("approved_by", sa.String(160)),
        sa.Column("applicable_purposes", sa.JSON(), nullable=False),
        sa.Column("waiver_expires_at", sa.DateTime(timezone=True)),
        sa.Column("created_by", sa.String(160), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("acknowledged_at", sa.DateTime(timezone=True)),
        sa.Column("resolved_at", sa.DateTime(timezone=True)),
        sa.Column("waived_at", sa.DateTime(timezone=True)),
        sa.Column("lock_version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.CheckConstraint(
            "status IN ('open', 'acknowledged', 'resolved', 'waived')",
            name="ck_quality_issues_status",
        ),
        sa.CheckConstraint(
            "lock_version >= 1",
            name="ck_quality_issues_lock_version_positive",
        ),
        sa.CheckConstraint(
            "updated_at >= created_at",
            name="ck_quality_issues_updated_time_order",
        ),
        sa.CheckConstraint(
            "(status = 'open' AND owner IS NULL AND resolution IS NULL "
            "AND approved_by IS NULL AND acknowledged_at IS NULL "
            "AND resolved_at IS NULL AND waived_at IS NULL "
            "AND waiver_expires_at IS NULL "
            "AND json_array_length(applicable_purposes) = 0) "
            "OR (status = 'acknowledged' AND owner IS NOT NULL "
            "AND acknowledged_at IS NOT NULL AND resolution IS NULL "
            "AND approved_by IS NULL AND resolved_at IS NULL "
            "AND waived_at IS NULL AND waiver_expires_at IS NULL "
            "AND json_array_length(applicable_purposes) = 0) "
            "OR (status = 'resolved' AND owner IS NOT NULL "
            "AND resolution IS NOT NULL AND resolved_at IS NOT NULL "
            "AND approved_by IS NULL AND waived_at IS NULL "
            "AND waiver_expires_at IS NULL "
            "AND json_array_length(applicable_purposes) = 0) "
            "OR (status = 'waived' AND owner IS NOT NULL "
            "AND resolution IS NOT NULL AND approved_by IS NOT NULL "
            "AND waived_at IS NOT NULL AND waiver_expires_at > waived_at "
            "AND resolved_at IS NULL "
            "AND json_array_length(applicable_purposes) > 0)",
            name="ck_quality_issues_status_evidence",
        ),
        sa.ForeignKeyConstraint(
            ["data_asset_id"],
            [f"{SCHEMA}.data_assets.id"],
            name="fk_quality_issues_asset",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["data_contract_id", "data_asset_id"],
            [
                f"{SCHEMA}.data_contracts.id",
                f"{SCHEMA}.data_contracts.data_asset_id",
            ],
            name="fk_quality_issues_contract_asset",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_quality_issues"),
        sa.UniqueConstraint(
            "id",
            "data_asset_id",
            "data_contract_id",
            name="uq_quality_issues_id_asset_contract",
        ),
        schema=SCHEMA,
    )
    for index_name, columns in (
        ("ix_quality_issues_asset", ["data_asset_id"]),
        ("ix_quality_issues_contract", ["data_contract_id"]),
        ("ix_quality_issues_owner", ["owner"]),
        ("ix_quality_issues_status", ["status"]),
    ):
        op.create_index(index_name, "quality_issues", columns, schema=SCHEMA)


def _create_quality_issue_result_links() -> None:
    op.create_table(
        "quality_issue_result_links",
        sa.Column("quality_issue_id", sa.String(36), nullable=False),
        sa.Column("asset_check_result_id", sa.String(36), nullable=False),
        sa.Column("data_asset_id", sa.String(36), nullable=False),
        sa.Column("data_contract_id", sa.String(36), nullable=False),
        sa.Column("linked_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("linked_by", sa.String(160), nullable=False),
        sa.ForeignKeyConstraint(
            ["quality_issue_id", "data_asset_id", "data_contract_id"],
            [
                f"{SCHEMA}.quality_issues.id",
                f"{SCHEMA}.quality_issues.data_asset_id",
                f"{SCHEMA}.quality_issues.data_contract_id",
            ],
            name="fk_quality_issue_result_links_issue",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["asset_check_result_id", "data_asset_id", "data_contract_id"],
            [
                f"{SCHEMA}.asset_check_results.id",
                f"{SCHEMA}.asset_check_results.data_asset_id",
                f"{SCHEMA}.asset_check_results.data_contract_id",
            ],
            name="fk_quality_issue_result_links_result",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint(
            "quality_issue_id",
            "asset_check_result_id",
            name="pk_quality_issue_result_links",
        ),
        schema=SCHEMA,
    )


def _create_quality_guards() -> None:
    if op.get_bind().dialect.name == "postgresql":
        _create_postgresql_quality_guards()
    elif op.get_bind().dialect.name == "sqlite":
        _create_sqlite_quality_guards()


def _drop_quality_guards() -> None:
    dialect = op.get_bind().dialect.name
    if dialect == "postgresql":
        for trigger_name, table_name in (
            ("trg_quality_issue_result_links_protect", "quality_issue_result_links"),
            ("trg_quality_issues_protect", "quality_issues"),
            ("trg_asset_check_results_immutable", "asset_check_results"),
            ("trg_quality_policy_check_specs_protect", "quality_policy_check_specs"),
            ("trg_quality_policy_versions_protect", "quality_policy_versions"),
            ("trg_asset_check_definitions_protect", "asset_check_definitions"),
        ):
            op.execute(f"DROP TRIGGER IF EXISTS {trigger_name} ON {SCHEMA}.{table_name}")
        for function_name in (
            "protect_quality_issue_result_link",
            "protect_quality_issue",
            "protect_asset_check_result",
            "protect_quality_policy_check_spec",
            "protect_quality_policy_version",
            "protect_asset_check_definition",
        ):
            op.execute(f"DROP FUNCTION IF EXISTS {SCHEMA}.{function_name}()")
    elif dialect == "sqlite":
        for trigger_name in _SQLITE_QUALITY_TRIGGER_NAMES:
            op.execute(f"DROP TRIGGER IF EXISTS {trigger_name}")


def _create_postgresql_quality_guards() -> None:
    _create_postgresql_definition_guard(
        table_name="asset_check_definitions",
        label="AssetCheckDefinition",
        function_name="protect_asset_check_definition",
        trigger_name="trg_asset_check_definitions_protect",
        identity_columns=("id", "code", "version", "created_by", "created_at"),
    )
    _create_postgresql_definition_guard(
        table_name="quality_policy_versions",
        label="QualityPolicyVersion",
        function_name="protect_quality_policy_version",
        trigger_name="trg_quality_policy_versions_protect",
        identity_columns=(
            "id",
            "data_contract_id",
            "version",
            "created_by",
            "created_at",
        ),
    )
    op.execute(
        f"""
        CREATE FUNCTION {SCHEMA}.protect_quality_policy_check_spec()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        DECLARE
            parent_id text;
            parent_status text;
        BEGIN
            parent_id := CASE
                WHEN TG_OP = 'DELETE' THEN OLD.quality_policy_version_id
                ELSE NEW.quality_policy_version_id
            END;
            SELECT status INTO parent_status
            FROM {SCHEMA}.quality_policy_versions
            WHERE id = parent_id;
            IF parent_status IS NOT NULL AND parent_status <> 'draft' THEN
                RAISE EXCEPTION
                    '只有 draft QualityPolicyVersion 可以修改检查项';
            END IF;
            IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
            RETURN NEW;
        END;
        $$
        """
    )
    op.execute(
        f"""
        CREATE TRIGGER trg_quality_policy_check_specs_protect
        BEFORE INSERT OR UPDATE OR DELETE
        ON {SCHEMA}.quality_policy_check_specs
        FOR EACH ROW
        EXECUTE FUNCTION {SCHEMA}.protect_quality_policy_check_spec()
        """
    )
    op.execute(
        f"""
        CREATE FUNCTION {SCHEMA}.protect_asset_check_result()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        BEGIN
            RAISE EXCEPTION
                'AssetCheckResult 是不可变事实；重检必须追加新结果';
        END;
        $$
        """
    )
    op.execute(
        f"""
        CREATE TRIGGER trg_asset_check_results_immutable
        BEFORE UPDATE OR DELETE ON {SCHEMA}.asset_check_results
        FOR EACH ROW
        EXECUTE FUNCTION {SCHEMA}.protect_asset_check_result()
        """
    )
    op.execute(
        f"""
        CREATE FUNCTION {SCHEMA}.protect_quality_issue()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        BEGIN
            IF TG_OP = 'DELETE' THEN
                RAISE EXCEPTION 'QualityIssue 是审计工作项，不可删除';
            END IF;
            IF NEW.id <> OLD.id
                OR NEW.data_asset_id <> OLD.data_asset_id
                OR NEW.data_contract_id <> OLD.data_contract_id
                OR NEW.created_by <> OLD.created_by
                OR NEW.created_at <> OLD.created_at THEN
                RAISE EXCEPTION 'QualityIssue 的资产、契约和创建证据不可修改';
            END IF;
            IF NOT (
                (NEW.status = OLD.status AND OLD.status IN ('open', 'acknowledged'))
                OR (OLD.status = 'open'
                    AND NEW.status IN ('acknowledged', 'resolved', 'waived'))
                OR (OLD.status = 'acknowledged'
                    AND NEW.status IN ('open', 'resolved', 'waived'))
                OR (OLD.status IN ('resolved', 'waived') AND NEW.status = 'open')
            ) THEN
                RAISE EXCEPTION 'QualityIssue 状态转移不合法';
            END IF;
            RETURN NEW;
        END;
        $$
        """
    )
    op.execute(
        f"""
        CREATE TRIGGER trg_quality_issues_protect
        BEFORE UPDATE OR DELETE ON {SCHEMA}.quality_issues
        FOR EACH ROW
        EXECUTE FUNCTION {SCHEMA}.protect_quality_issue()
        """
    )
    op.execute(
        f"""
        CREATE FUNCTION {SCHEMA}.protect_quality_issue_result_link()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        DECLARE
            parent_id text;
            parent_status text;
        BEGIN
            IF TG_OP = 'UPDATE' THEN
                RAISE EXCEPTION 'QualityIssueResultLink 不可原地修改';
            END IF;
            parent_id := CASE
                WHEN TG_OP = 'DELETE' THEN OLD.quality_issue_id
                ELSE NEW.quality_issue_id
            END;
            SELECT status INTO parent_status
            FROM {SCHEMA}.quality_issues
            WHERE id = parent_id;
            IF parent_status IS NOT NULL
                AND parent_status NOT IN ('open', 'acknowledged') THEN
                RAISE EXCEPTION
                    'resolved/waived QualityIssue 不可修改检查结果关联';
            END IF;
            IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
            RETURN NEW;
        END;
        $$
        """
    )
    op.execute(
        f"""
        CREATE TRIGGER trg_quality_issue_result_links_protect
        BEFORE INSERT OR UPDATE OR DELETE
        ON {SCHEMA}.quality_issue_result_links
        FOR EACH ROW
        EXECUTE FUNCTION {SCHEMA}.protect_quality_issue_result_link()
        """
    )


def _create_postgresql_definition_guard(
    *,
    table_name: str,
    label: str,
    function_name: str,
    trigger_name: str,
    identity_columns: tuple[str, ...],
) -> None:
    identity_changed = "\n                OR ".join(
        f"NEW.{column} IS DISTINCT FROM OLD.{column}" for column in identity_columns
    )
    op.execute(
        f"""
        CREATE FUNCTION {SCHEMA}.{function_name}()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        BEGIN
            IF TG_OP = 'DELETE' THEN
                IF OLD.status <> 'draft' THEN
                    RAISE EXCEPTION
                        '已进入验证或发布生命周期的 {label} 不可删除';
                END IF;
                RETURN OLD;
            END IF;
            IF {identity_changed} THEN
                RAISE EXCEPTION '{label} 的稳定身份和创建证据不可修改';
            END IF;
            IF OLD.status = 'draft' AND NEW.status = 'draft' THEN
                RETURN NEW;
            END IF;
            IF NEW.status <> OLD.status AND (
                to_jsonb(NEW)
                    - ARRAY['status', 'activated_at', 'deprecated_at', 'retired_at']
            ) IS DISTINCT FROM (
                to_jsonb(OLD)
                    - ARRAY['status', 'activated_at', 'deprecated_at', 'retired_at']
            ) THEN
                RAISE EXCEPTION '{label} 进入验证后定义内容冻结';
            END IF;
            IF NOT (
                (OLD.status = 'draft' AND NEW.status = 'validating')
                OR (OLD.status = 'validating' AND NEW.status IN ('draft', 'active'))
                OR (OLD.status = 'active' AND NEW.status = 'deprecated')
                OR (OLD.status = 'deprecated' AND NEW.status = 'retired')
            ) THEN
                RAISE EXCEPTION '{label} 状态转移不合法或 revision 已冻结';
            END IF;
            RETURN NEW;
        END;
        $$
        """
    )
    op.execute(
        f"""
        CREATE TRIGGER {trigger_name}
        BEFORE UPDATE OR DELETE ON {SCHEMA}.{table_name}
        FOR EACH ROW
        EXECUTE FUNCTION {SCHEMA}.{function_name}()
        """
    )


_SQLITE_QUALITY_TRIGGER_NAMES = (
    "trg_asset_check_definitions_no_published_delete",
    "trg_asset_check_definitions_identity_immutable",
    "trg_asset_check_definitions_revision_frozen",
    "trg_asset_check_definitions_lifecycle",
    "trg_quality_policy_versions_no_published_delete",
    "trg_quality_policy_versions_identity_immutable",
    "trg_quality_policy_versions_revision_frozen",
    "trg_quality_policy_versions_lifecycle",
    "trg_quality_policy_check_specs_insert_draft",
    "trg_quality_policy_check_specs_update_draft",
    "trg_quality_policy_check_specs_delete_draft",
    "trg_asset_check_results_no_update",
    "trg_asset_check_results_no_delete",
    "trg_quality_issues_no_delete",
    "trg_quality_issues_identity_immutable",
    "trg_quality_issues_lifecycle",
    "trg_quality_issue_result_links_insert_mutable",
    "trg_quality_issue_result_links_no_update",
    "trg_quality_issue_result_links_delete_mutable",
)


def _create_sqlite_quality_guards() -> None:
    _create_sqlite_definition_guard(
        table_name="asset_check_definitions",
        label="AssetCheckDefinition",
        prefix="asset_check_definitions",
        identity_columns=("id", "code", "version", "created_by", "created_at"),
        frozen_columns=(
            "target_kind",
            "target_ref",
            "quality_dimension",
            "evaluator_ref",
            "parameters",
            "default_severity",
            "execution_phase",
            "evidence_schema",
            "definition_hash",
        ),
    )
    _create_sqlite_definition_guard(
        table_name="quality_policy_versions",
        label="QualityPolicyVersion",
        prefix="quality_policy_versions",
        identity_columns=(
            "id",
            "data_contract_id",
            "version",
            "created_by",
            "created_at",
        ),
        frozen_columns=(
            "research_gate",
            "production_gate",
            "waiver_policy",
            "definition_hash",
        ),
    )
    for operation in ("INSERT", "UPDATE", "DELETE"):
        alias = "OLD" if operation == "DELETE" else "NEW"
        op.execute(
            f"""
            CREATE TRIGGER
            trg_quality_policy_check_specs_{operation.lower()}_draft
            BEFORE {operation} ON quality_policy_check_specs
            WHEN COALESCE(
                (
                    SELECT status FROM quality_policy_versions
                    WHERE id = {alias}.quality_policy_version_id
                ),
                'draft'
            ) <> 'draft'
            BEGIN
                SELECT RAISE(
                    ABORT,
                    '只有 draft QualityPolicyVersion 可以修改检查项'
                );
            END
            """
        )
    for operation in ("UPDATE", "DELETE"):
        op.execute(
            f"""
            CREATE TRIGGER trg_asset_check_results_no_{operation.lower()}
            BEFORE {operation} ON asset_check_results
            BEGIN
                SELECT RAISE(
                    ABORT,
                    'AssetCheckResult 是不可变事实；重检必须追加新结果'
                );
            END
            """
        )
    op.execute(
        """
        CREATE TRIGGER trg_quality_issues_no_delete
        BEFORE DELETE ON quality_issues
        BEGIN
            SELECT RAISE(ABORT, 'QualityIssue 是审计工作项，不可删除');
        END
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_quality_issues_identity_immutable
        BEFORE UPDATE ON quality_issues
        WHEN NEW.id IS NOT OLD.id
          OR NEW.data_asset_id IS NOT OLD.data_asset_id
          OR NEW.data_contract_id IS NOT OLD.data_contract_id
          OR NEW.created_by IS NOT OLD.created_by
          OR NEW.created_at IS NOT OLD.created_at
        BEGIN
            SELECT RAISE(
                ABORT,
                'QualityIssue 的资产、契约和创建证据不可修改'
            );
        END
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_quality_issues_lifecycle
        BEFORE UPDATE ON quality_issues
        WHEN NOT (
            (NEW.status = OLD.status AND OLD.status IN ('open', 'acknowledged'))
            OR (OLD.status = 'open'
                AND NEW.status IN ('acknowledged', 'resolved', 'waived'))
            OR (OLD.status = 'acknowledged'
                AND NEW.status IN ('open', 'resolved', 'waived'))
            OR (OLD.status IN ('resolved', 'waived') AND NEW.status = 'open')
        )
        BEGIN
            SELECT RAISE(ABORT, 'QualityIssue 状态转移不合法');
        END
        """
    )
    for operation in ("INSERT", "DELETE"):
        alias = "OLD" if operation == "DELETE" else "NEW"
        op.execute(
            f"""
            CREATE TRIGGER
            trg_quality_issue_result_links_{operation.lower()}_mutable
            BEFORE {operation} ON quality_issue_result_links
            WHEN COALESCE(
                (
                    SELECT status FROM quality_issues
                    WHERE id = {alias}.quality_issue_id
                ),
                'open'
            ) NOT IN ('open', 'acknowledged')
            BEGIN
                SELECT RAISE(
                    ABORT,
                    'resolved/waived QualityIssue 不可修改检查结果关联'
                );
            END
            """
        )
    op.execute(
        """
        CREATE TRIGGER trg_quality_issue_result_links_no_update
        BEFORE UPDATE ON quality_issue_result_links
        BEGIN
            SELECT RAISE(ABORT, 'QualityIssueResultLink 不可原地修改');
        END
        """
    )


def _create_sqlite_definition_guard(
    *,
    table_name: str,
    label: str,
    prefix: str,
    identity_columns: tuple[str, ...],
    frozen_columns: tuple[str, ...],
) -> None:
    identity_changed = "\n          OR ".join(
        f"NEW.{column} IS NOT OLD.{column}" for column in identity_columns
    )
    definition_changed = "\n          OR ".join(
        f"NEW.{column} IS NOT OLD.{column}" for column in frozen_columns
    )
    op.execute(
        f"""
        CREATE TRIGGER trg_{prefix}_no_published_delete
        BEFORE DELETE ON {table_name}
        WHEN OLD.status <> 'draft'
        BEGIN
            SELECT RAISE(
                ABORT,
                '已进入验证或发布生命周期的 {label} 不可删除'
            );
        END
        """
    )
    op.execute(
        f"""
        CREATE TRIGGER trg_{prefix}_identity_immutable
        BEFORE UPDATE ON {table_name}
        WHEN {identity_changed}
        BEGIN
            SELECT RAISE(
                ABORT,
                '{label} 的稳定身份和创建证据不可修改'
            );
        END
        """
    )
    op.execute(
        f"""
        CREATE TRIGGER trg_{prefix}_revision_frozen
        BEFORE UPDATE ON {table_name}
        WHEN NEW.status <> OLD.status
          AND ({definition_changed})
        BEGIN
            SELECT RAISE(
                ABORT,
                '{label} 进入验证后定义内容冻结'
            );
        END
        """
    )
    op.execute(
        f"""
        CREATE TRIGGER trg_{prefix}_lifecycle
        BEFORE UPDATE ON {table_name}
        WHEN NOT (
            (OLD.status = 'draft' AND NEW.status IN ('draft', 'validating'))
            OR (OLD.status = 'validating' AND NEW.status IN ('draft', 'active'))
            OR (OLD.status = 'active' AND NEW.status = 'deprecated')
            OR (OLD.status = 'deprecated' AND NEW.status = 'retired')
        )
        BEGIN
            SELECT RAISE(
                ABORT,
                '{label} 状态转移不合法或 revision 已冻结'
            );
        END
        """
    )
