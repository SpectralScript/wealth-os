"""建立 L1 来源副本层级与覆盖证据基础。

Revision ID: 20260813_0117
Revises: 20260809_0116
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260813_0117"
down_revision: str | None = "20260809_0116"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "data_platform"


def _schema() -> str | None:
    return None if op.get_bind().dialect.name == "sqlite" else SCHEMA


def _target(table: str) -> str:
    return table if _schema() is None else f"{SCHEMA}.{table}"


def upgrade() -> None:
    schema = _schema()
    with op.batch_alter_table("data_assets", schema=schema) as batch:
        batch.add_column(
            sa.Column(
                "data_layer",
                sa.String(32),
                nullable=False,
                server_default=sa.text("'standard'"),
            )
        )
        batch.add_column(sa.Column("asset_subtype", sa.String(128)))
        batch.create_check_constraint(
            "ck_data_assets_data_layer",
            "data_layer IN ('source_replica', 'standard', 'derived', 'application_dataset')",
        )
    assets = sa.table(
        "data_assets",
        sa.column("asset_kind", sa.String()),
        sa.column("data_layer", sa.String()),
        schema=schema,
    )
    op.execute(
        assets.update()
        .where(assets.c.asset_kind == "derived")
        .values(data_layer="derived")
    )
    op.create_index(
        "ix_data_assets_data_layer",
        "data_assets",
        ["data_layer"],
        schema=schema,
    )
    op.create_table(
        "source_replica_coverage_evidence",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("data_asset_id", sa.String(36), nullable=False),
        sa.Column("data_contract_id", sa.String(36), nullable=False),
        sa.Column("source_id", sa.String(36), nullable=False),
        sa.Column("source_stream_id", sa.String(36), nullable=False),
        sa.Column("run_id", sa.String(36), nullable=False),
        sa.Column("run_partition_id", sa.String(36), nullable=False),
        sa.Column("scope", sa.JSON(), nullable=False),
        sa.Column("scope_hash", sa.String(71), nullable=False),
        sa.Column("materialization_fingerprint", sa.String(71), nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("canonical_partition_id", sa.String(36)),
        sa.Column("row_count", sa.Integer(), nullable=False),
        sa.Column("observed_watermark", sa.DateTime(timezone=True)),
        sa.Column("fresh_until", sa.DateTime(timezone=True), nullable=False),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_source_replica_coverage_evidence"),
        sa.UniqueConstraint(
            "run_partition_id",
            "materialization_fingerprint",
            name="uq_source_replica_coverage_identity",
        ),
        sa.ForeignKeyConstraint(
            ["data_contract_id", "data_asset_id"],
            [_target("data_contracts") + ".id", _target("data_contracts") + ".data_asset_id"],
            name="fk_source_replica_coverage_contract",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["source_stream_id", "source_id"],
            [_target("source_streams") + ".id", _target("source_streams") + ".source_id"],
            name="fk_source_replica_coverage_stream",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["run_partition_id", "run_id"],
            [_target("run_partitions") + ".id", _target("run_partitions") + ".run_id"],
            name="fk_source_replica_coverage_run_partition",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["canonical_partition_id"],
            [_target("canonical_partitions") + ".id"],
            name="fk_source_replica_coverage_partition",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint(
            "status IN ('complete', 'complete_empty')",
            name="ck_source_replica_coverage_status",
        ),
        sa.CheckConstraint(
            "row_count >= 0",
            name="ck_source_replica_coverage_row_count_non_negative",
        ),
        sa.CheckConstraint(
            "fresh_until > recorded_at",
            name="ck_source_replica_coverage_fresh_time_order",
        ),
        sa.CheckConstraint(
            "(status = 'complete' AND row_count > 0 AND canonical_partition_id IS NOT NULL) "
            "OR (status = 'complete_empty' AND row_count = 0 "
            "AND canonical_partition_id IS NULL)",
            name="ck_source_replica_coverage_result_consistency",
        ),
        schema=schema,
    )
    for name, columns in (
        (
            "ix_source_replica_coverage_reusable",
            [
                "data_asset_id",
                "data_contract_id",
                "source_stream_id",
                "scope_hash",
                "materialization_fingerprint",
                "fresh_until",
            ],
        ),
        (
            "ix_source_replica_coverage_asset_recorded",
            ["data_asset_id", "recorded_at"],
        ),
        ("ix_source_replica_coverage_source_id", ["source_id"]),
        ("ix_source_replica_coverage_run_id", ["run_id"]),
        ("ix_source_replica_coverage_run_partition_id", ["run_partition_id"]),
        ("ix_source_replica_coverage_canonical_partition_id", ["canonical_partition_id"]),
    ):
        op.create_index(
            name,
            "source_replica_coverage_evidence",
            columns,
            schema=schema,
        )
    _create_immutable_guards()


def downgrade() -> None:
    schema = _schema()
    _drop_immutable_guards()
    op.drop_table("source_replica_coverage_evidence", schema=schema)
    op.drop_index(
        "ix_data_assets_data_layer",
        table_name="data_assets",
        schema=schema,
    )
    with op.batch_alter_table("data_assets", schema=schema) as batch:
        batch.drop_constraint("ck_data_assets_data_layer", type_="check")
        batch.drop_column("asset_subtype")
        batch.drop_column("data_layer")


def _create_immutable_guards() -> None:
    if op.get_bind().dialect.name == "postgresql":
        op.execute(
            f"""
            CREATE FUNCTION {SCHEMA}.reject_source_replica_coverage_mutation()
            RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                RAISE EXCEPTION 'L1 覆盖证据不可更新或删除';
            END;
            $$
            """
        )
        op.execute(
            f"""
            CREATE TRIGGER trg_source_replica_coverage_immutable
            BEFORE UPDATE OR DELETE ON {SCHEMA}.source_replica_coverage_evidence
            FOR EACH ROW EXECUTE FUNCTION {SCHEMA}.reject_source_replica_coverage_mutation()
            """
        )
        return
    op.execute(
        """
        CREATE TRIGGER trg_source_replica_coverage_no_update
        BEFORE UPDATE ON source_replica_coverage_evidence
        BEGIN SELECT RAISE(ABORT, 'L1 覆盖证据不可更新'); END
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_source_replica_coverage_no_delete
        BEFORE DELETE ON source_replica_coverage_evidence
        BEGIN SELECT RAISE(ABORT, 'L1 覆盖证据不可删除'); END
        """
    )


def _drop_immutable_guards() -> None:
    if op.get_bind().dialect.name == "postgresql":
        op.execute(
            f"DROP TRIGGER IF EXISTS trg_source_replica_coverage_immutable "
            f"ON {SCHEMA}.source_replica_coverage_evidence"
        )
        op.execute(
            f"DROP FUNCTION IF EXISTS {SCHEMA}.reject_source_replica_coverage_mutation()"
        )
        return
    op.execute("DROP TRIGGER IF EXISTS trg_source_replica_coverage_no_update")
    op.execute("DROP TRIGGER IF EXISTS trg_source_replica_coverage_no_delete")
