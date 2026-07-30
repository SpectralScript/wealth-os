"""建立分区规划所需的 watermark 与 Source/Stream 配额账本。

Revision ID: 20260729_0109
Revises: 20260729_0108
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260729_0109"
down_revision: str | None = "20260729_0108"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "data_platform"


def upgrade() -> None:
    _create_watermarks()
    _create_quota_accounts()
    _create_quota_ledger()
    _create_guards()


def downgrade() -> None:
    _drop_guards()
    op.drop_index(
        "ix_source_quota_ledger_entries_run_partition_id",
        table_name="source_quota_ledger_entries",
        schema=SCHEMA,
    )
    op.drop_index(
        "ix_source_quota_ledger_entries_run_event",
        table_name="source_quota_ledger_entries",
        schema=SCHEMA,
    )
    op.drop_index(
        "ix_source_quota_ledger_entries_account_occurred",
        table_name="source_quota_ledger_entries",
        schema=SCHEMA,
    )
    op.drop_table("source_quota_ledger_entries", schema=SCHEMA)
    op.drop_table("source_quota_accounts", schema=SCHEMA)
    op.drop_index(
        "ix_data_watermarks_updated_by_run_id",
        table_name="data_watermarks",
        schema=SCHEMA,
    )
    op.drop_index(
        "ix_data_watermarks_release_id",
        table_name="data_watermarks",
        schema=SCHEMA,
    )
    op.drop_index(
        "ix_data_watermarks_snapshot_id",
        table_name="data_watermarks",
        schema=SCHEMA,
    )
    op.drop_table("data_watermarks", schema=SCHEMA)


def _create_watermarks() -> None:
    op.create_table(
        "data_watermarks",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("data_asset_id", sa.String(36), nullable=False),
        sa.Column("data_contract_id", sa.String(36), nullable=False),
        sa.Column("materialization_definition_id", sa.String(36), nullable=False),
        sa.Column("logical_scope", sa.JSON(), nullable=False),
        sa.Column("logical_scope_hash", sa.String(71), nullable=False),
        sa.Column("partition_key", sa.JSON(), nullable=False),
        sa.Column("partition_key_hash", sa.String(71), nullable=False),
        sa.Column("release_channel", sa.String(16), nullable=False),
        sa.Column("effective_through", sa.DateTime(timezone=True), nullable=False),
        sa.Column("known_through", sa.DateTime(timezone=True), nullable=False),
        sa.Column("snapshot_id", sa.String(36), nullable=False),
        sa.Column("release_id", sa.String(36), nullable=False),
        sa.Column("updated_by_run_id", sa.String(36), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("lock_version", sa.Integer(), nullable=False),
        sa.CheckConstraint(
            "release_channel IN ('research', 'production')",
            name="ck_data_watermarks_release_channel",
        ),
        sa.CheckConstraint(
            "lock_version >= 1",
            name="ck_data_watermarks_lock_version_positive",
        ),
        sa.ForeignKeyConstraint(
            ["data_asset_id"],
            [f"{SCHEMA}.data_assets.id"],
            name="fk_data_watermarks_data_asset_id_data_assets",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["data_contract_id", "data_asset_id"],
            [
                f"{SCHEMA}.data_contracts.id",
                f"{SCHEMA}.data_contracts.data_asset_id",
            ],
            name="fk_data_watermarks_contract_asset",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["materialization_definition_id", "data_contract_id"],
            [
                f"{SCHEMA}.materialization_definitions.id",
                f"{SCHEMA}.materialization_definitions.data_contract_id",
            ],
            name="fk_data_watermarks_definition_contract",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["snapshot_id"],
            [f"{SCHEMA}.dataset_snapshots.id"],
            name="fk_data_watermarks_snapshot_id_dataset_snapshots",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["release_id"],
            [f"{SCHEMA}.asset_releases.id"],
            name="fk_data_watermarks_release_id_asset_releases",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["updated_by_run_id"],
            [f"{SCHEMA}.data_runs.id"],
            name="fk_data_watermarks_updated_by_run_id_data_runs",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_data_watermarks"),
        sa.UniqueConstraint(
            "data_asset_id",
            "data_contract_id",
            "materialization_definition_id",
            "logical_scope_hash",
            "partition_key_hash",
            "release_channel",
            name="uq_data_watermarks_context",
        ),
        schema=SCHEMA,
    )
    op.create_index(
        "ix_data_watermarks_snapshot_id",
        "data_watermarks",
        ["snapshot_id"],
        schema=SCHEMA,
    )
    op.create_index(
        "ix_data_watermarks_release_id",
        "data_watermarks",
        ["release_id"],
        schema=SCHEMA,
    )
    op.create_index(
        "ix_data_watermarks_updated_by_run_id",
        "data_watermarks",
        ["updated_by_run_id"],
        schema=SCHEMA,
    )


def _create_quota_accounts() -> None:
    op.create_table(
        "source_quota_accounts",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("source_id", sa.String(36), nullable=False),
        sa.Column("source_stream_id", sa.String(36), nullable=False),
        sa.Column("policy_hash", sa.String(71), nullable=False),
        sa.Column("max_requests_per_minute", sa.Integer()),
        sa.Column("max_requests_per_day", sa.Integer()),
        sa.Column("max_rows_per_day", sa.BigInteger()),
        sa.Column("max_bytes_per_day", sa.BigInteger()),
        sa.Column("max_concurrent_requests", sa.Integer()),
        sa.Column("minute_window_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("minute_window_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("minute_requests_used", sa.Integer(), nullable=False),
        sa.Column("minute_requests_reserved", sa.Integer(), nullable=False),
        sa.Column("day_window_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("day_window_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("day_requests_used", sa.Integer(), nullable=False),
        sa.Column("day_requests_reserved", sa.Integer(), nullable=False),
        sa.Column("day_rows_used", sa.BigInteger(), nullable=False),
        sa.Column("day_rows_reserved", sa.BigInteger(), nullable=False),
        sa.Column("day_bytes_used", sa.BigInteger(), nullable=False),
        sa.Column("day_bytes_reserved", sa.BigInteger(), nullable=False),
        sa.Column("concurrent_requests", sa.Integer(), nullable=False),
        sa.Column("provider_remaining_requests", sa.Integer()),
        sa.Column("provider_reset_at", sa.DateTime(timezone=True)),
        sa.Column("backoff_until", sa.DateTime(timezone=True)),
        sa.Column("circuit_status", sa.String(16), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("lock_version", sa.Integer(), nullable=False),
        sa.CheckConstraint(
            "max_requests_per_minute IS NULL OR max_requests_per_minute >= 1",
            name="ck_source_quota_accounts_minute_limit_positive",
        ),
        sa.CheckConstraint(
            "max_requests_per_day IS NULL OR max_requests_per_day >= 1",
            name="ck_source_quota_accounts_day_request_limit_positive",
        ),
        sa.CheckConstraint(
            "max_rows_per_day IS NULL OR max_rows_per_day >= 1",
            name="ck_source_quota_accounts_day_row_limit_positive",
        ),
        sa.CheckConstraint(
            "max_bytes_per_day IS NULL OR max_bytes_per_day >= 1",
            name="ck_source_quota_accounts_day_byte_limit_positive",
        ),
        sa.CheckConstraint(
            "max_concurrent_requests IS NULL OR max_concurrent_requests >= 1",
            name="ck_source_quota_accounts_concurrent_limit_positive",
        ),
        sa.CheckConstraint(
            "minute_window_end > minute_window_start",
            name="ck_source_quota_accounts_minute_window_order",
        ),
        sa.CheckConstraint(
            "day_window_end > day_window_start",
            name="ck_source_quota_accounts_day_window_order",
        ),
        sa.CheckConstraint(
            "minute_requests_used >= 0 AND minute_requests_reserved >= 0 "
            "AND day_requests_used >= 0 AND day_requests_reserved >= 0 "
            "AND day_rows_used >= 0 AND day_rows_reserved >= 0 "
            "AND day_bytes_used >= 0 AND day_bytes_reserved >= 0 "
            "AND concurrent_requests >= 0",
            name="ck_source_quota_accounts_balances_non_negative",
        ),
        sa.CheckConstraint(
            "max_requests_per_minute IS NULL OR "
            "minute_requests_used + minute_requests_reserved "
            "<= max_requests_per_minute",
            name="ck_source_quota_accounts_minute_request_balance",
        ),
        sa.CheckConstraint(
            "max_requests_per_day IS NULL OR "
            "day_requests_used + day_requests_reserved <= max_requests_per_day",
            name="ck_source_quota_accounts_day_request_balance",
        ),
        sa.CheckConstraint(
            "max_rows_per_day IS NULL OR day_rows_used + day_rows_reserved <= max_rows_per_day",
            name="ck_source_quota_accounts_day_row_balance",
        ),
        sa.CheckConstraint(
            "max_bytes_per_day IS NULL OR day_bytes_used + day_bytes_reserved <= max_bytes_per_day",
            name="ck_source_quota_accounts_day_byte_balance",
        ),
        sa.CheckConstraint(
            "max_concurrent_requests IS NULL OR concurrent_requests <= max_concurrent_requests",
            name="ck_source_quota_accounts_concurrent_balance",
        ),
        sa.CheckConstraint(
            "provider_remaining_requests IS NULL OR provider_remaining_requests >= 0",
            name="ck_source_quota_accounts_provider_remaining_non_negative",
        ),
        sa.CheckConstraint(
            "circuit_status IN ('closed', 'open', 'half_open')",
            name="ck_source_quota_accounts_circuit_status",
        ),
        sa.CheckConstraint(
            "lock_version >= 1",
            name="ck_source_quota_accounts_lock_version_positive",
        ),
        sa.ForeignKeyConstraint(
            ["source_id"],
            [f"{SCHEMA}.data_sources.id"],
            name="fk_source_quota_accounts_source_id_data_sources",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["source_stream_id", "source_id"],
            [
                f"{SCHEMA}.source_streams.id",
                f"{SCHEMA}.source_streams.source_id",
            ],
            name="fk_source_quota_accounts_stream_source",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_source_quota_accounts"),
        sa.UniqueConstraint(
            "source_id",
            "source_stream_id",
            name="uq_source_quota_accounts_source_stream",
        ),
        sa.UniqueConstraint(
            "id",
            "source_id",
            "source_stream_id",
            name="uq_source_quota_accounts_identity_context",
        ),
        schema=SCHEMA,
    )


def _create_quota_ledger() -> None:
    op.create_table(
        "source_quota_ledger_entries",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("quota_account_id", sa.String(36), nullable=False),
        sa.Column("source_id", sa.String(36), nullable=False),
        sa.Column("source_stream_id", sa.String(36), nullable=False),
        sa.Column("run_id", sa.String(36), nullable=False),
        sa.Column("run_partition_id", sa.String(36)),
        sa.Column("event_type", sa.String(16), nullable=False),
        sa.Column("idempotency_key", sa.String(500), nullable=False),
        sa.Column("request_count", sa.Integer(), nullable=False),
        sa.Column("row_count", sa.BigInteger(), nullable=False),
        sa.Column("byte_count", sa.BigInteger(), nullable=False),
        sa.Column("concurrency_units", sa.Integer(), nullable=False),
        sa.Column("minute_window_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("day_window_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reason_code", sa.String(96)),
        sa.Column("retry_at", sa.DateTime(timezone=True)),
        sa.Column("provider_evidence", sa.JSON(), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "event_type IN ('reserved', 'consumed', 'released', 'rejected', 'reconciled')",
            name="ck_source_quota_ledger_entries_event_type",
        ),
        sa.CheckConstraint(
            "request_count >= 1 AND row_count >= 0 AND byte_count >= 0 AND concurrency_units >= 1",
            name="ck_source_quota_ledger_entries_estimate_positive",
        ),
        sa.CheckConstraint(
            "(event_type = 'rejected' AND reason_code IS NOT NULL) "
            "OR (event_type <> 'rejected' AND reason_code IS NULL "
            "AND retry_at IS NULL)",
            name="ck_source_quota_ledger_entries_rejection_evidence",
        ),
        sa.ForeignKeyConstraint(
            ["quota_account_id", "source_id", "source_stream_id"],
            [
                f"{SCHEMA}.source_quota_accounts.id",
                f"{SCHEMA}.source_quota_accounts.source_id",
                f"{SCHEMA}.source_quota_accounts.source_stream_id",
            ],
            name="fk_source_quota_ledger_entries_account_context",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["run_id"],
            [f"{SCHEMA}.data_runs.id"],
            name="fk_source_quota_ledger_entries_run_id_data_runs",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["run_partition_id", "run_id"],
            [
                f"{SCHEMA}.run_partitions.id",
                f"{SCHEMA}.run_partitions.run_id",
            ],
            name="fk_source_quota_ledger_entries_partition_run",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_source_quota_ledger_entries"),
        sa.UniqueConstraint(
            "idempotency_key",
            name="uq_source_quota_ledger_entries_idempotency_key",
        ),
        schema=SCHEMA,
    )
    op.create_index(
        "ix_source_quota_ledger_entries_account_occurred",
        "source_quota_ledger_entries",
        ["quota_account_id", "occurred_at"],
        schema=SCHEMA,
    )
    op.create_index(
        "ix_source_quota_ledger_entries_run_event",
        "source_quota_ledger_entries",
        ["run_id", "event_type", "occurred_at"],
        schema=SCHEMA,
    )
    op.create_index(
        "ix_source_quota_ledger_entries_run_partition_id",
        "source_quota_ledger_entries",
        ["run_partition_id"],
        schema=SCHEMA,
    )


def _create_guards() -> None:
    dialect = op.get_bind().dialect.name
    if dialect == "postgresql":
        _create_postgresql_guards()
    elif dialect == "sqlite":
        _create_sqlite_guards()


def _create_postgresql_guards() -> None:
    op.execute(
        f"""
        CREATE FUNCTION {SCHEMA}.protect_data_watermark()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        BEGIN
            IF TG_OP = 'DELETE' THEN
                RAISE EXCEPTION 'DataWatermark 不能删除';
            END IF;
            IF (
                NEW.id IS DISTINCT FROM OLD.id
                OR NEW.data_asset_id IS DISTINCT FROM OLD.data_asset_id
                OR NEW.data_contract_id IS DISTINCT FROM OLD.data_contract_id
                OR NEW.materialization_definition_id
                    IS DISTINCT FROM OLD.materialization_definition_id
                OR NEW.logical_scope::jsonb IS DISTINCT FROM OLD.logical_scope::jsonb
                OR NEW.logical_scope_hash IS DISTINCT FROM OLD.logical_scope_hash
                OR NEW.partition_key::jsonb IS DISTINCT FROM OLD.partition_key::jsonb
                OR NEW.partition_key_hash IS DISTINCT FROM OLD.partition_key_hash
                OR NEW.release_channel IS DISTINCT FROM OLD.release_channel
            ) THEN
                RAISE EXCEPTION 'DataWatermark 身份不可修改';
            END IF;
            IF NEW.lock_version <> OLD.lock_version + 1 THEN
                RAISE EXCEPTION 'Watermark lock_version 必须严格加一';
            END IF;
            IF (
                NEW.effective_through < OLD.effective_through
                OR NEW.known_through < OLD.known_through
                OR NEW.updated_at <= OLD.updated_at
            ) THEN
                RAISE EXCEPTION 'Watermark 位置和更新时间必须严格单调';
            END IF;
            RETURN NEW;
        END;
        $$
        """
    )
    op.execute(
        f"""
        CREATE TRIGGER trg_data_watermarks_protect
        BEFORE UPDATE OR DELETE ON {SCHEMA}.data_watermarks
        FOR EACH ROW
        EXECUTE FUNCTION {SCHEMA}.protect_data_watermark()
        """
    )
    op.execute(
        f"""
        CREATE FUNCTION {SCHEMA}.protect_source_quota_account()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        BEGIN
            IF TG_OP = 'DELETE' THEN
                RAISE EXCEPTION 'SourceQuotaAccount 不能删除';
            END IF;
            IF (
                NEW.id IS DISTINCT FROM OLD.id
                OR NEW.source_id IS DISTINCT FROM OLD.source_id
                OR NEW.source_stream_id IS DISTINCT FROM OLD.source_stream_id
            ) THEN
                RAISE EXCEPTION 'SourceQuotaAccount 身份不可修改';
            END IF;
            IF NEW.lock_version <> OLD.lock_version + 1 THEN
                RAISE EXCEPTION 'SourceQuotaAccount lock_version 必须严格加一';
            END IF;
            IF (
                NEW.minute_window_start < OLD.minute_window_start
                OR NEW.day_window_start < OLD.day_window_start
                OR NEW.updated_at < OLD.updated_at
            ) THEN
                RAISE EXCEPTION 'Quota 窗口和更新时间不能倒退';
            END IF;
            RETURN NEW;
        END;
        $$
        """
    )
    op.execute(
        f"""
        CREATE TRIGGER trg_source_quota_accounts_protect
        BEFORE UPDATE OR DELETE ON {SCHEMA}.source_quota_accounts
        FOR EACH ROW
        EXECUTE FUNCTION {SCHEMA}.protect_source_quota_account()
        """
    )
    op.execute(
        f"""
        CREATE FUNCTION {SCHEMA}.reject_source_quota_ledger_mutation()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        BEGIN
            RAISE EXCEPTION '配额账本事件不可修改或删除';
        END;
        $$
        """
    )
    op.execute(
        f"""
        CREATE TRIGGER trg_source_quota_ledger_entries_immutable
        BEFORE UPDATE OR DELETE ON {SCHEMA}.source_quota_ledger_entries
        FOR EACH ROW
        EXECUTE FUNCTION {SCHEMA}.reject_source_quota_ledger_mutation()
        """
    )


def _create_sqlite_guards() -> None:
    op.execute(
        """
        CREATE TRIGGER trg_data_watermarks_no_delete
        BEFORE DELETE ON data_watermarks
        BEGIN
            SELECT RAISE(ABORT, 'DataWatermark 不能删除');
        END
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_data_watermarks_protect_update
        BEFORE UPDATE ON data_watermarks
        WHEN (
            NEW.id IS NOT OLD.id
            OR NEW.data_asset_id IS NOT OLD.data_asset_id
            OR NEW.data_contract_id IS NOT OLD.data_contract_id
            OR NEW.materialization_definition_id
                IS NOT OLD.materialization_definition_id
            OR NEW.logical_scope IS NOT OLD.logical_scope
            OR NEW.logical_scope_hash IS NOT OLD.logical_scope_hash
            OR NEW.partition_key IS NOT OLD.partition_key
            OR NEW.partition_key_hash IS NOT OLD.partition_key_hash
            OR NEW.release_channel IS NOT OLD.release_channel
            OR NEW.lock_version <> OLD.lock_version + 1
            OR NEW.effective_through < OLD.effective_through
            OR NEW.known_through < OLD.known_through
            OR NEW.updated_at <= OLD.updated_at
        )
        BEGIN
            SELECT RAISE(ABORT, 'DataWatermark 更新违反单调门禁');
        END
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_source_quota_accounts_no_delete
        BEFORE DELETE ON source_quota_accounts
        BEGIN
            SELECT RAISE(ABORT, 'SourceQuotaAccount 不能删除');
        END
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_source_quota_accounts_protect_update
        BEFORE UPDATE ON source_quota_accounts
        WHEN (
            NEW.id IS NOT OLD.id
            OR NEW.source_id IS NOT OLD.source_id
            OR NEW.source_stream_id IS NOT OLD.source_stream_id
            OR NEW.lock_version <> OLD.lock_version + 1
            OR NEW.minute_window_start < OLD.minute_window_start
            OR NEW.day_window_start < OLD.day_window_start
            OR NEW.updated_at < OLD.updated_at
        )
        BEGIN
            SELECT RAISE(ABORT, 'SourceQuotaAccount 更新违反单调门禁');
        END
        """
    )
    for operation in ("UPDATE", "DELETE"):
        op.execute(
            f"""
            CREATE TRIGGER trg_source_quota_ledger_entries_no_{operation.lower()}
            BEFORE {operation} ON source_quota_ledger_entries
            BEGIN
                SELECT RAISE(ABORT, '配额账本事件不可修改或删除');
            END
            """
        )


def _drop_guards() -> None:
    dialect = op.get_bind().dialect.name
    if dialect == "postgresql":
        op.execute(
            "DROP TRIGGER IF EXISTS trg_source_quota_ledger_entries_immutable "
            f"ON {SCHEMA}.source_quota_ledger_entries"
        )
        op.execute(f"DROP FUNCTION IF EXISTS {SCHEMA}.reject_source_quota_ledger_mutation()")
        op.execute(
            "DROP TRIGGER IF EXISTS trg_source_quota_accounts_protect "
            f"ON {SCHEMA}.source_quota_accounts"
        )
        op.execute(f"DROP FUNCTION IF EXISTS {SCHEMA}.protect_source_quota_account()")
        op.execute(
            f"DROP TRIGGER IF EXISTS trg_data_watermarks_protect ON {SCHEMA}.data_watermarks"
        )
        op.execute(f"DROP FUNCTION IF EXISTS {SCHEMA}.protect_data_watermark()")
    elif dialect == "sqlite":
        for name in (
            "trg_source_quota_ledger_entries_no_delete",
            "trg_source_quota_ledger_entries_no_update",
            "trg_source_quota_accounts_protect_update",
            "trg_source_quota_accounts_no_delete",
            "trg_data_watermarks_protect_update",
            "trg_data_watermarks_no_delete",
        ):
            op.execute(f"DROP TRIGGER IF EXISTS {name}")
