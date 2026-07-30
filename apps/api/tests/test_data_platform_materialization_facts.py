from __future__ import annotations

import os
import sqlite3
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import cast

import pytest
import sqlalchemy as sa

from app.domain.data import (
    AssetMaterialization,
    AssetMaterializationStatus,
    CanonicalInputKind,
    CanonicalInputRef,
    CanonicalPartition,
    ConnectorCode,
    ContentHash,
    DataScope,
    DefinitionCode,
    ExtractionCompleteness,
    ExtractionEvent,
    ExtractionResult,
    PartitionKey,
    RawObject,
    RawRetentionClass,
    RunErrorCode,
    TimeRange,
)
from app.infrastructure.data import (
    AssetMaterializationModel,
    CanonicalPartitionModel,
    DataPlatformBase,
    ExtractionEventModel,
    ImmutableRawObjectError,
    RawObjectModel,
    data_platform_execution_options,
)

API_ROOT = Path(__file__).resolve().parents[1]
MIGRATION_PATH = (
    API_ROOT / "alembic/versions/20260729_0101_materialization_facts.py"
)
NOW = datetime(2026, 7, 29, 15, tzinfo=UTC)
HASH_A = ContentHash("sha256:" + "a" * 64)
HASH_B = ContentHash("sha256:" + "b" * 64)
HASH_C = ContentHash("sha256:" + "c" * 64)
RAW_ID = "a1000000-0000-0000-0000-000000000001"
EVENT_ID = "a2000000-0000-0000-0000-000000000001"
RUN_ID = "a3000000-0000-0000-0000-000000000001"
TASK_ID = "a4000000-0000-0000-0000-000000000001"
RUN_PARTITION_ID = "a5000000-0000-0000-0000-000000000001"
SOURCE_ID = "a6000000-0000-0000-0000-000000000001"
STREAM_ID = "a7000000-0000-0000-0000-000000000001"
ASSET_ID = "a8000000-0000-0000-0000-000000000001"
CONTRACT_ID = "a9000000-0000-0000-0000-000000000001"
QUALITY_POLICY_ID = "aa000000-0000-0000-0000-000000000001"
DEFINITION_ID = "ab000000-0000-0000-0000-000000000001"
MATERIALIZATION_ID = "ac000000-0000-0000-0000-000000000001"
CANONICAL_ID = "ad000000-0000-0000-0000-000000000001"


def scope() -> DataScope:
    return DataScope(
        time_range=TimeRange(NOW, NOW + timedelta(days=1)),
        partitions=(PartitionKey({"market": "CN", "trade_date": "2026-07-29"}),),
    )


def raw_object() -> RawObject:
    return RawObject(
        id=RAW_ID,
        sha256=HASH_A,
        uri="s3://wealth-quant-raw/a1/object.json.zst",
        media_type="application/json",
        content_encoding="zstd",
        byte_size=128,
        retention_class=RawRetentionClass.STANDARD,
        schema_fingerprint=HASH_B,
        encryption_key_ref="kms://data/raw-key",
        retention_until=NOW + timedelta(days=30),
        legal_hold=False,
        created_at=NOW,
    )


def extraction_event(**overrides: object) -> ExtractionEvent:
    values: dict[str, object] = {
        "id": EVENT_ID,
        "run_id": RUN_ID,
        "task_run_id": TASK_ID,
        "run_partition_id": RUN_PARTITION_ID,
        "event_sequence": 1,
        "source_id": SOURCE_ID,
        "source_stream_id": STREAM_ID,
        "raw_object_id": RAW_ID,
        "request_fingerprint": HASH_B,
        "request_summary": {"symbol": "000001.SZ", "trade_date": "2026-07-29"},
        "source_request_id": "request-1",
        "page_cursor": {"page": 1},
        "requested_at": NOW,
        "responded_at": NOW + timedelta(seconds=1),
        "source_event_at": NOW - timedelta(minutes=1),
        "protocol_status": "http:200",
        "completeness": ExtractionCompleteness.COMPLETE,
        "row_count": 100,
        "quota_evidence": {"remaining": 900},
        "rate_limit_evidence": {"retry_after_seconds": 0},
        "result": ExtractionResult.SUCCEEDED,
        "error_code": None,
        "connector_code": ConnectorCode("tushare_http"),
        "connector_revision": 3,
        "created_at": NOW + timedelta(seconds=1),
    }
    values.update(overrides)
    return ExtractionEvent(**values)  # type: ignore[arg-type]


def asset_materialization(**overrides: object) -> AssetMaterialization:
    values: dict[str, object] = {
        "id": MATERIALIZATION_ID,
        "run_id": RUN_ID,
        "data_asset_id": ASSET_ID,
        "data_contract_id": CONTRACT_ID,
        "quality_policy_version_id": QUALITY_POLICY_ID,
        "materialization_definition_id": DEFINITION_ID,
        "status": AssetMaterializationStatus.PENDING,
        "coverage": None,
        "partition_manifest_uri": None,
        "partition_manifest_hash": None,
        "row_count": 0,
        "byte_count": 0,
        "file_count": 0,
        "schema_hash": None,
        "input_hash": None,
        "final_check_summary": {},
        "created_at": NOW,
        "finalized_at": None,
        "lock_version": 1,
    }
    values.update(overrides)
    return AssetMaterialization(**values)  # type: ignore[arg-type]


def test_raw_content_identity_is_separate_from_each_extraction_request() -> None:
    raw = raw_object()
    first = extraction_event()
    second = extraction_event(
        id="a2000000-0000-0000-0000-000000000002",
        event_sequence=2,
        source_request_id="request-2",
        page_cursor={"page": 2},
    )

    assert first.raw_object_id == second.raw_object_id == raw.id
    assert first.id != second.id
    assert raw.content_identity == (
        str(HASH_A),
        "application/json",
        "zstd",
        "standard",
    )


@pytest.mark.parametrize(
    "request_summary",
    (
        {"token": "raw-secret"},
        {"headers": {"cookie": "session=secret"}},
        {"signature": "signed-secret"},
    ),
)
def test_extraction_event_rejects_secret_request_fields(
    request_summary: dict[str, object],
) -> None:
    with pytest.raises(ValueError, match="敏感字段"):
        extraction_event(request_summary=request_summary)


def test_failed_extraction_has_explicit_error_and_unknown_completeness() -> None:
    failed = extraction_event(
        raw_object_id=None,
        result=ExtractionResult.FAILED,
        completeness=ExtractionCompleteness.UNKNOWN,
        row_count=None,
        error_code=RunErrorCode.SOURCE_UNAVAILABLE,
        protocol_status="http:503",
    )
    assert failed.raw_object_id is None
    assert failed.error_code is RunErrorCode.SOURCE_UNAVAILABLE


def test_materialization_freezes_outputs_once_and_quarantine_is_terminal() -> None:
    writing = asset_materialization().transition(
        AssetMaterializationStatus.WRITING,
        occurred_at=NOW + timedelta(seconds=1),
    )
    validating = writing.transition(
        AssetMaterializationStatus.VALIDATING,
        occurred_at=NOW + timedelta(seconds=2),
        coverage=scope(),
        partition_manifest_uri="s3://wealth-quant-canonical/manifests/ac.json",
        partition_manifest_hash=HASH_A,
        row_count=100,
        byte_count=1024,
        file_count=1,
        schema_hash=HASH_B,
        input_hash=HASH_C,
    )
    quarantined = validating.transition(
        AssetMaterializationStatus.QUARANTINED,
        occurred_at=NOW + timedelta(seconds=3),
        final_check_summary={"highest_severity": "error", "failed_checks": 1},
    )

    assert quarantined.status is AssetMaterializationStatus.QUARANTINED
    assert quarantined.finalized_at == NOW + timedelta(seconds=3)
    with pytest.raises(ValueError, match="不允许"):
        quarantined.transition(
            AssetMaterializationStatus.COMMITTED,
            occurred_at=NOW + timedelta(seconds=4),
        )
    with pytest.raises(ValueError, match="只能在 writing"):
        validating.transition(
            AssetMaterializationStatus.COMMITTED,
            occurred_at=NOW + timedelta(seconds=3),
            input_hash=HASH_A,
            final_check_summary={"passed_checks": 1},
        )


def test_canonical_partition_derives_reproducibility_hashes() -> None:
    partition = CanonicalPartition(
        id=CANONICAL_ID,
        asset_materialization_id=MATERIALIZATION_ID,
        run_id=RUN_ID,
        run_partition_id=RUN_PARTITION_ID,
        created_by_task_run_id=TASK_ID,
        data_asset_id=ASSET_ID,
        data_contract_id=CONTRACT_ID,
        data_contract_version=2,
        data_contract_hash=HASH_A,
        materialization_definition_id=DEFINITION_ID,
        materialization_code=DefinitionCode("cn_daily_bars"),
        materialization_version=3,
        materialization_definition_hash=HASH_B,
        transform_code_hash=HASH_C,
        inputs=(
            CanonicalInputRef(
                kind=CanonicalInputKind.RAW_OBJECT,
                object_id=RAW_ID,
                content_hash=HASH_A,
            ),
        ),
        partition_key=PartitionKey(
            {"market": "CN", "trade_date": "2026-07-29"}
        ),
        coverage=scope(),
        statistics={"null_count": 0},
        arrow_schema_hash=HASH_B,
        file_hash=HASH_C,
        object_uri="s3://wealth-quant-canonical/cn/2026-07-29.parquet",
        row_count=100,
        byte_size=1024,
        effective_time_range=TimeRange(NOW, NOW + timedelta(days=1)),
        known_time_range=TimeRange(NOW, NOW + timedelta(days=1)),
        ingested_time_range=TimeRange(NOW, NOW + timedelta(days=1)),
        source_provenance=(
            {
                "source_id": SOURCE_ID,
                "source_stream_id": STREAM_ID,
                "extraction_event_id": EVENT_ID,
            },
        ),
        quality_summary={"status": "pending"},
        created_at=NOW,
    )

    assert partition.input_hash is not None
    assert partition.partition_key_hash is not None
    assert partition.coverage_hash is not None


def run_alembic(
    database_url: str,
    *arguments: str,
) -> subprocess.CompletedProcess[str]:
    environment = os.environ.copy()
    environment["DATABASE_URL"] = database_url
    environment["DATA_PLATFORM_SCHEMA_TRANSLATE_FOR_TESTS"] = "1"
    return subprocess.run(
        [sys.executable, "-m", "alembic", *arguments],
        cwd=API_ROOT,
        env=environment,
        capture_output=True,
        check=False,
        text=True,
    )


def test_models_use_isolated_metadata_and_expected_constraints() -> None:
    assert {
        RawObjectModel: "raw_objects",
        ExtractionEventModel: "extraction_events",
        AssetMaterializationModel: "asset_materializations",
        CanonicalPartitionModel: "canonical_partitions",
    } == {model: model.__tablename__ for model in (
        RawObjectModel,
        ExtractionEventModel,
        AssetMaterializationModel,
        CanonicalPartitionModel,
    )}
    assert all(
        model.metadata is DataPlatformBase.metadata
        for model in (
            RawObjectModel,
            ExtractionEventModel,
            AssetMaterializationModel,
            CanonicalPartitionModel,
        )
    )
    raw_table = cast(sa.Table, RawObjectModel.__table__)
    raw_uniques = {
        tuple(constraint.columns.keys())
        for constraint in raw_table.constraints
        if isinstance(constraint, sa.UniqueConstraint)
    }
    assert (
        "sha256",
        "media_type",
        "content_encoding",
        "retention_class",
    ) in raw_uniques


def test_orm_rejects_raw_object_update() -> None:
    engine = sa.create_engine("sqlite://")
    options = data_platform_execution_options("sqlite", test_mode=True)
    raw_table = cast(sa.Table, RawObjectModel.__table__)
    with engine.begin() as raw_connection:
        connection = raw_connection.execution_options(**options)
        DataPlatformBase.metadata.create_all(
            connection,
            tables=[raw_table],
        )
        with sa.orm.Session(bind=connection) as session:
            model = RawObjectModel(
                id=RAW_ID,
                sha256=str(HASH_A),
                uri="s3://wealth-quant-raw/a1/object.json.zst",
                media_type="application/json",
                content_encoding="zstd",
                byte_size=128,
                retention_class="standard",
                schema_fingerprint=str(HASH_B),
                encryption_key_ref="kms://data/raw-key",
                retention_until=NOW + timedelta(days=30),
                legal_hold=False,
                created_at=NOW,
            )
            session.add(model)
            session.flush()
            model.byte_size = 129
            with pytest.raises(ImmutableRawObjectError, match="不可变事实"):
                session.flush()
            session.rollback()
    engine.dispose()


def test_sqlite_migration_round_trip_and_immutable_guards(tmp_path: Path) -> None:
    database_path = tmp_path / "dm11b.sqlite"
    database_url = f"sqlite:///{database_path}"

    upgrade = run_alembic(database_url, "upgrade", "20260730_0111")
    assert upgrade.returncode == 0, upgrade.stdout + upgrade.stderr

    with sqlite3.connect(database_path) as connection:
        revision = connection.execute("SELECT version_num FROM alembic_version").fetchone()
        tables = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
        }
        triggers = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'trigger'"
            )
        }
        connection.execute("PRAGMA foreign_keys = OFF")
        connection.execute(
            """
            INSERT INTO raw_objects (
                id, sha256, uri, media_type, content_encoding, byte_size,
                retention_class, legal_hold, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                RAW_ID,
                str(HASH_A),
                "s3://wealth-quant-raw/a1/object.json.zst",
                "application/json",
                "zstd",
                128,
                "standard",
                0,
                NOW.isoformat(),
            ),
        )
        with pytest.raises(sqlite3.IntegrityError, match="不可变"):
            connection.execute(
                "UPDATE raw_objects SET byte_size = 129 WHERE id = ?",
                (RAW_ID,),
            )
        connection.execute(
            """
            INSERT INTO asset_materializations (
                id, run_id, data_asset_id, data_contract_id,
                quality_policy_version_id, materialization_definition_id,
                status, row_count, byte_count, file_count, final_check_summary,
                created_at, lock_version
            ) VALUES (?, ?, ?, ?, ?, ?, 'pending', 0, 0, 0, '{}', ?, 1)
            """,
            (
                MATERIALIZATION_ID,
                RUN_ID,
                ASSET_ID,
                CONTRACT_ID,
                QUALITY_POLICY_ID,
                DEFINITION_ID,
                NOW.isoformat(),
            ),
        )
        connection.execute(
            """
            UPDATE asset_materializations
            SET status = 'writing', lock_version = 2
            WHERE id = ?
            """,
            (MATERIALIZATION_ID,),
        )
        with pytest.raises(sqlite3.IntegrityError, match="状态或冻结证据"):
            connection.execute(
                """
                UPDATE asset_materializations
                SET status = 'committed', finalized_at = ?, lock_version = 3
                WHERE id = ?
                """,
                ((NOW + timedelta(seconds=1)).isoformat(), MATERIALIZATION_ID),
            )

    assert revision == ("20260730_0111",)
    assert {
        "raw_objects",
        "extraction_events",
        "asset_materializations",
        "canonical_partitions",
        "legacy_canonical_partitions",
    } <= tables
    assert {
        "trg_raw_objects_immutable_update",
        "trg_extraction_events_immutable_update",
        "trg_canonical_partitions_immutable_update",
        "trg_asset_materializations_protect_update",
        "trg_extraction_events_validate_context",
        "trg_canonical_partitions_validate_context",
        "trg_asset_check_results_materialization_exists_insert",
    } <= triggers

    downgrade = run_alembic(database_url, "downgrade", "20260729_0100")
    assert downgrade.returncode == 0, downgrade.stdout + downgrade.stderr
    reupgrade = run_alembic(database_url, "upgrade", "head")
    assert reupgrade.returncode == 0, reupgrade.stdout + reupgrade.stderr


def test_migration_declares_postgresql_guards_and_real_quality_fk() -> None:
    source = MIGRATION_PATH.read_text(encoding="utf-8")
    assert "fk_asset_check_results_materialization_context" in source
    assert "trg_raw_objects_immutable" in source
    assert "trg_extraction_events_immutable" in source
    assert "trg_canonical_partitions_immutable" in source
    assert "trg_asset_materializations_protect" in source
    assert "trg_extraction_events_validate_context" in source
    assert "trg_canonical_partitions_validate_context" in source


def test_postgresql_raw_object_guard_rejects_actual_update() -> None:
    database_url = os.environ.get("DATABASE_URL", "")
    if os.environ.get("APP_ENV") != "test" or not database_url.startswith("postgresql"):
        pytest.skip("仅在隔离 PostgreSQL 测试环境验证不可变事实。")

    upgrade = run_alembic(database_url, "upgrade", "head")
    assert upgrade.returncode == 0, upgrade.stdout + upgrade.stderr

    engine = sa.create_engine(database_url)
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            try:
                connection.execute(
                    cast(sa.Table, RawObjectModel.__table__).insert().values(
                        id=RAW_ID,
                        sha256=str(HASH_A),
                        uri="s3://wealth-quant-raw/a1/object.json.zst",
                        media_type="application/json",
                        content_encoding="zstd",
                        byte_size=128,
                        retention_class="standard",
                        schema_fingerprint=str(HASH_B),
                        encryption_key_ref="kms://data/raw-key",
                        retention_until=NOW + timedelta(days=30),
                        legal_hold=False,
                        created_at=NOW,
                    )
                )
                with pytest.raises(sa.exc.DBAPIError, match="不可变事实"):
                    connection.execute(
                        sa.text(
                            "UPDATE data_platform.raw_objects "
                            "SET byte_size = 129 WHERE id = :raw_object_id"
                        ),
                        {"raw_object_id": RAW_ID},
                    )
            finally:
                transaction.rollback()
    finally:
        engine.dispose()
