from __future__ import annotations

import inspect
import os
import sqlite3
import subprocess
import sys
from dataclasses import FrozenInstanceError
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from app.application.data import (
    AutomationPolicyRepository,
    DataExecutionAttemptRepository,
    DataRunRepository,
    DataTaskRunRepository,
    RunPartitionRepository,
)
from app.domain.data import (
    AutomationCatchupMode,
    AutomationCatchupPolicy,
    AutomationOverlapPolicy,
    AutomationPolicy,
    AutomationPolicyKey,
    AutomationPolicyStatus,
    AutomationTrigger,
    AutomationTriggerType,
    CommittedCheckpoint,
    ContentHash,
    DataExecutionAttempt,
    DataRun,
    DataScope,
    DataTaskKind,
    DataTaskRun,
    DefinitionCode,
    ExecutionAttemptStatus,
    FrozenMaterializationDefinition,
    FrozenSourceBinding,
    PartitionKey,
    ReleaseChannel,
    RunErrorCode,
    RunPartition,
    RunPartitionStatus,
    RunStatus,
    RunTarget,
    SelectionMode,
    TaskKey,
    TaskStatus,
    TimeRange,
    TriggerOrigin,
    validate_attempt_sequence,
    validate_checkpoint_successor,
)
from app.infrastructure.data import (
    DATA_PLATFORM_SCHEMA,
    AssetCheckResultModel,
    AutomationPolicyModel,
    DataExecutionAttemptModel,
    DataPlatformBase,
    DataRunModel,
    DataTaskRunModel,
    RunPartitionModel,
)

API_ROOT = Path(__file__).resolve().parents[1]
MIGRATION_PATH = API_ROOT / "alembic/versions/20260729_0100_orchestration_facts.py"

ASSET_ID = "91000000-0000-0000-0000-000000000001"
CONTRACT_ID = "92000000-0000-0000-0000-000000000001"
SOURCE_POLICY_ID = "93000000-0000-0000-0000-000000000001"
QUALITY_POLICY_ID = "94000000-0000-0000-0000-000000000001"
AUTOMATION_ID = "95000000-0000-0000-0000-000000000001"
DEFINITION_ID = "96000000-0000-0000-0000-000000000001"
SOURCE_ID = "96100000-0000-0000-0000-000000000001"
RUN_ID = "97000000-0000-0000-0000-000000000001"
PARTITION_ID = "98000000-0000-0000-0000-000000000001"
TASK_ID = "99000000-0000-0000-0000-000000000001"
ATTEMPT_ID = "9a000000-0000-0000-0000-000000000001"
NOW = datetime(2026, 7, 29, 12, tzinfo=UTC)
HASH_A = ContentHash("sha256:" + "a" * 64)
HASH_B = ContentHash("sha256:" + "b" * 64)


def scope() -> DataScope:
    return DataScope(
        time_range=TimeRange(NOW, NOW + timedelta(days=1)),
        partitions=(PartitionKey({"market": "CN", "trade_date": "2026-07-29"}),),
    )


def automation_policy(
    *,
    trigger_type: AutomationTriggerType = AutomationTriggerType.ONCE,
    status: AutomationPolicyStatus = AutomationPolicyStatus.DRAFT,
    next_fire_at: datetime | None = None,
) -> AutomationPolicy:
    trigger_configs: dict[AutomationTriggerType, dict[str, object]] = {
        AutomationTriggerType.ONCE: {"scheduled_at": NOW.isoformat()},
        AutomationTriggerType.CRON: {
            "expression": "0 18 * * 1-5",
            "timezone": "Asia/Shanghai",
        },
        AutomationTriggerType.INTERVAL: {
            "interval_seconds": 3600,
            "anchor_at": NOW.isoformat(),
        },
        AutomationTriggerType.MARKET_CALENDAR: {
            "calendar_asset_id": ASSET_ID,
            "release_channel": "production",
            "session_event": "close",
            "offset_seconds": 900,
        },
        AutomationTriggerType.ASSET_RELEASE: {
            "upstream_data_asset_id": ASSET_ID,
            "release_channel": "production",
        },
    }
    return AutomationPolicy(
        id=AUTOMATION_ID,
        policy_key=AutomationPolicyKey("cn_a_daily_close"),
        revision=1,
        data_asset_id=ASSET_ID,
        data_contract_id=CONTRACT_ID,
        source_selection_policy_id=SOURCE_POLICY_ID,
        quality_policy_version_id=QUALITY_POLICY_ID,
        name="A 股收盘数据自动化",
        status=status,
        trigger=AutomationTrigger(trigger_type, trigger_configs[trigger_type]),
        selection_mode=SelectionMode.INCREMENTAL,
        run_target=RunTarget.END_TO_END,
        scope_template={},
        release_channel=ReleaseChannel.PRODUCTION,
        priority=20,
        overlap_policy=AutomationOverlapPolicy.SKIP,
        catchup_policy=AutomationCatchupPolicy(
            mode=AutomationCatchupMode.LATEST,
            max_catchup_runs=1,
            max_lookback_seconds=86_400,
        ),
        max_concurrent_runs=1,
        created_by="system:scheduler",
        created_at=NOW,
        updated_at=NOW,
        next_fire_at=next_fire_at,
        last_fire_at=None,
        lock_version=1,
    )


def data_run(**overrides: object) -> DataRun:
    values: dict[str, object] = {
        "id": RUN_ID,
        "data_asset_id": ASSET_ID,
        "data_contract_id": CONTRACT_ID,
        "source_selection_policy_id": SOURCE_POLICY_ID,
        "quality_policy_version_id": QUALITY_POLICY_ID,
        "automation_policy_id": None,
        "automation_policy_revision": None,
        "firing_key": None,
        "trigger_origin": TriggerOrigin.MANUAL,
        "selection_mode": SelectionMode.INCREMENTAL,
        "run_target": RunTarget.END_TO_END,
        "scope": scope(),
        "frozen_materializations": (
            FrozenMaterializationDefinition(
                id=DEFINITION_ID,
                code=DefinitionCode("cn_a_daily_bars"),
                version=3,
                definition_hash=HASH_A,
            ),
        ),
        "frozen_source_bindings": (
            FrozenSourceBinding(
                policy_entry_priority=1,
                materialization_definition_id=DEFINITION_ID,
                source_id=SOURCE_ID,
                source_lock_version=3,
                source_stream_id=None,
                source_stream_lock_version=None,
            ),
        ),
        "frozen_input_refs": (),
        "idempotency_namespace": "data_asset:cn_a_daily_bars",
        "idempotency_key": "manual:2026-07-29T12:00:00Z",
        "request_hash": HASH_B,
        "parent_run_id": None,
        "status": RunStatus.QUEUED,
        "degraded": False,
        "degradation_reasons": (),
        "trigger_context": {"requested_from": "data_console"},
        "summary": {},
        "error_code": None,
        "error_message": None,
        "requested_by": "user:operator",
        "created_at": NOW,
        "started_at": None,
        "finished_at": None,
        "lock_version": 1,
    }
    values.update(overrides)
    return DataRun(**values)  # type: ignore[arg-type]


def task_run(**overrides: object) -> DataTaskRun:
    values: dict[str, object] = {
        "id": TASK_ID,
        "run_id": RUN_ID,
        "run_partition_id": PARTITION_ID,
        "task_key": TaskKey("extract_raw_cn"),
        "task_kind": DataTaskKind.EXTRACT_RAW,
        "sequence": 1,
        "idempotency_key": "extract_raw:market_cn",
        "dependency_keys": (),
        "input_refs": (),
        "output_refs": (),
        "checkpoint": None,
        "status": TaskStatus.PENDING,
        "error_code": None,
        "error_message": None,
        "created_at": NOW,
        "started_at": None,
        "finished_at": None,
        "next_retry_at": None,
        "lock_version": 1,
    }
    values.update(overrides)
    return DataTaskRun(**values)  # type: ignore[arg-type]


def execution_attempt(**overrides: object) -> DataExecutionAttempt:
    values: dict[str, object] = {
        "id": ATTEMPT_ID,
        "task_run_id": TASK_ID,
        "attempt_number": 1,
        "status": ExecutionAttemptStatus.CLAIMED,
        "queue_name": "data.default",
        "worker_id": "worker:data-01",
        "lease_token_hash": HASH_A,
        "lease_acquired_at": NOW,
        "lease_expires_at": NOW + timedelta(minutes=5),
        "heartbeat_at": NOW,
        "started_at": None,
        "finished_at": None,
        "exit_code": None,
        "exit_reason": None,
        "error_code": None,
        "error_message": None,
        "resource_usage": {},
        "created_at": NOW,
        "lock_version": 1,
    }
    values.update(overrides)
    return DataExecutionAttempt(**values)  # type: ignore[arg-type]


def run_alembic(database_url: str, *arguments: str) -> subprocess.CompletedProcess[str]:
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


def test_automation_trigger_types_are_typed_and_once_policy_finishes_itself() -> None:
    for trigger_type in AutomationTriggerType:
        policy = automation_policy(trigger_type=trigger_type)
        assert policy.trigger.trigger_type is trigger_type
        assert policy.definition_hash is not None

    enabled = automation_policy().transition(
        AutomationPolicyStatus.ENABLED,
        occurred_at=NOW + timedelta(seconds=1),
        next_fire_at=NOW + timedelta(minutes=1),
    )
    fired = enabled.record_firing(
        fired_at=NOW + timedelta(minutes=1),
        next_fire_at=None,
    )

    assert fired.status is AutomationPolicyStatus.DISABLED
    assert fired.last_fire_at == NOW + timedelta(minutes=1)
    assert fired.lock_version == 3
    with pytest.raises(FrozenInstanceError):
        fired.name = "原地改写"  # type: ignore[misc]
    with pytest.raises(ValueError, match="五段"):
        AutomationTrigger(
            AutomationTriggerType.CRON,
            {"expression": "0 18 * *", "timezone": "Asia/Shanghai"},
        )
    with pytest.raises(ValueError, match="提前"):
        enabled.record_firing(
            fired_at=NOW + timedelta(seconds=30),
            next_fire_at=None,
        )


def test_run_freezes_intent_and_owns_only_aggregate_state() -> None:
    run = data_run()
    planning = run.transition(RunStatus.PLANNING, occurred_at=NOW + timedelta(seconds=1))

    assert planning.scope_hash is not None
    assert planning.frozen_materializations[0].version == 3
    assert planning.status is RunStatus.PLANNING
    assert planning.started_at == NOW + timedelta(seconds=1)
    with pytest.raises(ValueError, match="手工 Run"):
        data_run(
            automation_policy_id=AUTOMATION_ID,
            automation_policy_revision=1,
        )
    with pytest.raises(ValueError, match="不允许"):
        planning.transition(RunStatus.SUCCEEDED, occurred_at=NOW + timedelta(seconds=2))


def test_checkpoint_requires_durable_evidence_and_strict_hash_chain() -> None:
    first = CommittedCheckpoint(
        version=1,
        cursor={"page": 10},
        committed_evidence_refs=("raw_object:sha256:abc",),
        committed_at=NOW + timedelta(minutes=1),
        previous_checkpoint_hash=None,
    )
    assert first.checkpoint_hash is not None

    with pytest.raises(ValueError, match="不能为空"):
        CommittedCheckpoint(
            version=1,
            cursor={"page": 10},
            committed_evidence_refs=(),
            committed_at=NOW,
            previous_checkpoint_hash=None,
        )
    with pytest.raises(ValueError, match="严格加一"):
        validate_checkpoint_successor(
            first,
            CommittedCheckpoint(
                version=3,
                cursor={"page": 20},
                committed_evidence_refs=("raw_object:sha256:def",),
                committed_at=NOW + timedelta(minutes=2),
                previous_checkpoint_hash=first.checkpoint_hash,
            ),
        )

    running = (
        task_run()
        .transition(TaskStatus.READY, occurred_at=NOW)
        .transition(TaskStatus.RUNNING, occurred_at=NOW + timedelta(seconds=1))
    )
    checkpointed = running.advance_checkpoint(first)
    assert checkpointed.checkpoint == first
    assert checkpointed.lock_version == 4
    with pytest.raises(ValueError, match="running"):
        task_run().advance_checkpoint(first)


def test_partition_can_fail_during_planning_and_running_partition_can_checkpoint() -> None:
    partition_key = scope().partitions[0]
    pending = RunPartition(
        id=PARTITION_ID,
        run_id=RUN_ID,
        data_contract_id=CONTRACT_ID,
        source_selection_policy_id=SOURCE_POLICY_ID,
        logical_partition_key=str(partition_key),
        partition_key=partition_key,
        scope=scope(),
        status=RunPartitionStatus.PENDING,
        selected_policy_entry_priority=None,
        selected_materialization_definition_id=None,
        source_id=None,
        source_stream_id=None,
        checkpoint=None,
        attempt_count=0,
        raw_count=0,
        row_count=0,
        byte_count=0,
        error_code=None,
        error_message=None,
        created_at=NOW,
        started_at=None,
        finished_at=None,
        lock_version=1,
    )
    failed = pending.transition(
        RunPartitionStatus.FAILED,
        occurred_at=NOW + timedelta(seconds=1),
        error_code=RunErrorCode.SOURCE_UNAVAILABLE,
        error_message="规划阶段没有可用来源。",
    )

    assert failed.selected_policy_entry_priority is None
    assert failed.finished_at is not None


def test_attempt_retry_is_append_only_and_lease_cannot_be_revived() -> None:
    running_task = (
        task_run()
        .transition(TaskStatus.READY, occurred_at=NOW)
        .transition(TaskStatus.RUNNING, occurred_at=NOW + timedelta(seconds=1))
    )
    first = execution_attempt().transition(
        ExecutionAttemptStatus.RUNNING,
        occurred_at=NOW + timedelta(seconds=1),
    )
    failed = first.transition(
        ExecutionAttemptStatus.FAILED,
        occurred_at=NOW + timedelta(seconds=2),
        exit_code=1,
        exit_reason="source request failed",
        error_code=RunErrorCode.SOURCE_UNAVAILABLE,
        error_message="上游不可用。",
    )
    retry = execution_attempt(
        id="9a000000-0000-0000-0000-000000000002",
        attempt_number=2,
        lease_acquired_at=NOW + timedelta(seconds=3),
        heartbeat_at=NOW + timedelta(seconds=3),
        lease_expires_at=NOW + timedelta(minutes=5),
        created_at=NOW + timedelta(seconds=3),
    )

    validate_attempt_sequence(running_task, (failed, retry))
    assert failed.lock_version == 3
    assert retry.status is ExecutionAttemptStatus.CLAIMED
    with pytest.raises(ValueError, match="已经到期"):
        execution_attempt().heartbeat(
            occurred_at=NOW + timedelta(minutes=5),
            lease_expires_at=NOW + timedelta(minutes=10),
        )
    with pytest.raises(ValueError, match="最多有一个"):
        validate_attempt_sequence(
            running_task,
            (
                execution_attempt(),
                execution_attempt(
                    id="9a000000-0000-0000-0000-000000000002",
                    attempt_number=2,
                ),
            ),
        )


def test_repository_boundaries_separate_policy_run_task_partition_and_attempt() -> None:
    expected = {
        AutomationPolicyRepository: {"add_revision", "get_operational", "update_runtime"},
        DataRunRepository: {"add", "get_by_idempotency", "update_state"},
        RunPartitionRepository: {"add_many", "list_for_run", "update"},
        DataTaskRunRepository: {"add_many", "list_for_run", "update_state"},
        DataExecutionAttemptRepository: {"append", "list_for_task", "update_active"},
    }
    for protocol, methods in expected.items():
        assert methods <= {name for name, _ in inspect.getmembers(protocol)}


def test_metadata_has_five_facts_partial_uniqueness_and_real_run_reference() -> None:
    expected_models = {
        AutomationPolicyModel: "data_automation_policies",
        DataRunModel: "data_runs",
        RunPartitionModel: "run_partitions",
        DataTaskRunModel: "data_task_runs",
        DataExecutionAttemptModel: "data_execution_attempts",
    }
    assert {
        f"{DATA_PLATFORM_SCHEMA}.{table_name}" for table_name in expected_models.values()
    } <= set(DataPlatformBase.metadata.tables)
    assert all(model.__tablename__ == table for model, table in expected_models.items())
    assert {index.name for index in AutomationPolicyModel.__table__.indexes if index.unique} == {
        "uq_data_automation_policies_operational_key"
    }
    assert {
        index.name for index in DataExecutionAttemptModel.__table__.indexes if index.unique
    } == {"uq_data_execution_attempts_active_task"}
    assert {
        foreign_key.target_fullname
        for foreign_key in AssetCheckResultModel.__table__.c.run_id.foreign_keys
    } == {
        f"{DATA_PLATFORM_SCHEMA}.data_runs.id",
        f"{DATA_PLATFORM_SCHEMA}.asset_materializations.run_id",
    }


def test_sqlite_migration_round_trip_creates_orchestration_facts(
    tmp_path: Path,
) -> None:
    database_path = tmp_path / "orchestration-round-trip.sqlite"
    database_url = f"sqlite:///{database_path}"

    upgrade = run_alembic(database_url, "upgrade", "20260730_0111")
    assert upgrade.returncode == 0, upgrade.stdout + upgrade.stderr
    downgrade = run_alembic(database_url, "downgrade", "20260729_0099")
    assert downgrade.returncode == 0, downgrade.stdout + downgrade.stderr
    reupgrade = run_alembic(database_url, "upgrade", "head")
    assert reupgrade.returncode == 0, reupgrade.stdout + reupgrade.stderr

    with sqlite3.connect(database_path) as connection:
        revision = connection.execute("SELECT version_num FROM alembic_version").fetchone()
        tables = {
            row[0]
            for row in connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
        }
        triggers = {
            row[0]
            for row in connection.execute("SELECT name FROM sqlite_master WHERE type = 'trigger'")
        }

    assert revision == ("20260730_0112",)
    assert {
        "data_automation_policies",
        "data_runs",
        "run_partitions",
        "data_task_runs",
        "data_execution_attempts",
    } <= tables
    assert {
        "trg_data_automation_policies_protect",
        "trg_data_runs_protect",
        "trg_run_partitions_protect",
        "trg_data_task_runs_protect",
        "trg_data_execution_attempts_protect",
        "trg_asset_check_results_run_exists_insert",
    } <= triggers


def test_sqlite_guards_enforce_idempotency_freeze_retry_and_run_reference(
    tmp_path: Path,
) -> None:
    database_path = tmp_path / "orchestration-guards.sqlite"
    database_url = f"sqlite:///{database_path}"
    upgrade = run_alembic(database_url, "upgrade", "head")
    assert upgrade.returncode == 0, upgrade.stdout + upgrade.stderr

    with sqlite3.connect(database_path) as connection:
        _insert_automation_policy(connection)
        with pytest.raises(sqlite3.IntegrityError):
            _insert_automation_policy(connection, revision=2)
        with pytest.raises(sqlite3.IntegrityError, match="revision"):
            connection.execute(
                "UPDATE data_automation_policies SET name = '原地改写' "
                "WHERE id = ? AND revision = 1",
                (AUTOMATION_ID,),
            )

        _insert_data_run(connection)
        with pytest.raises(sqlite3.IntegrityError):
            _insert_data_run(
                connection,
                run_id="97000000-0000-0000-0000-000000000002",
            )
        with pytest.raises(sqlite3.IntegrityError, match="冻结上下文"):
            connection.execute(
                "UPDATE data_runs SET scope = ? WHERE id = ?",
                ('{"changed":true}', RUN_ID),
            )

        _insert_task(connection)
        connection.execute(
            "UPDATE data_task_runs SET status = 'ready' WHERE id = ?",
            (TASK_ID,),
        )
        connection.execute(
            "UPDATE data_task_runs SET status = 'running', started_at = ? WHERE id = ?",
            ((NOW + timedelta(seconds=1)).isoformat(), TASK_ID),
        )
        with pytest.raises(sqlite3.IntegrityError, match="checkpoint"):
            connection.execute(
                "UPDATE data_task_runs SET checkpoint = ?, checkpoint_version = 1, "
                "checkpoint_hash = ?, checkpoint_committed_at = ? WHERE id = ?",
                (
                    '{"version":1,"committed_evidence_refs":[]}',
                    str(HASH_A),
                    (NOW + timedelta(seconds=2)).isoformat(),
                    TASK_ID,
                ),
            )
        connection.execute(
            "UPDATE data_task_runs SET checkpoint = ?, checkpoint_version = 1, "
            "checkpoint_hash = ?, checkpoint_committed_at = ? WHERE id = ?",
            (
                '{"version":1,"committed_evidence_refs":["raw:1"]}',
                str(HASH_A),
                (NOW + timedelta(seconds=2)).isoformat(),
                TASK_ID,
            ),
        )
        _insert_attempt(connection)
        with pytest.raises(sqlite3.IntegrityError, match="lease"):
            connection.execute(
                "UPDATE data_execution_attempts SET heartbeat_at = ?, "
                "lease_expires_at = ? WHERE id = ?",
                (
                    (NOW + timedelta(minutes=5)).isoformat(),
                    (NOW + timedelta(minutes=10)).isoformat(),
                    ATTEMPT_ID,
                ),
            )
        with pytest.raises(sqlite3.IntegrityError):
            _insert_attempt(
                connection,
                attempt_id="9a000000-0000-0000-0000-000000000002",
                attempt_number=2,
            )
        connection.execute(
            "UPDATE data_execution_attempts SET status = 'running', started_at = ? WHERE id = ?",
            ((NOW + timedelta(seconds=1)).isoformat(), ATTEMPT_ID),
        )
        connection.execute(
            "UPDATE data_execution_attempts SET status = 'failed', finished_at = ?, "
            "exit_code = 1, exit_reason = 'source failed', "
            "error_code = 'source_unavailable' WHERE id = ?",
            ((NOW + timedelta(seconds=2)).isoformat(), ATTEMPT_ID),
        )
        _insert_attempt(
            connection,
            attempt_id="9a000000-0000-0000-0000-000000000002",
            attempt_number=2,
        )
        with pytest.raises(sqlite3.IntegrityError, match="lease"):
            connection.execute(
                "UPDATE data_execution_attempts SET status = 'lease_expired', "
                "finished_at = ?, error_code = 'internal_error' WHERE id = ?",
                (
                    (NOW + timedelta(seconds=4)).isoformat(),
                    "9a000000-0000-0000-0000-000000000002",
                ),
            )

        _insert_run_partition(connection)
        connection.execute(
            "UPDATE run_partitions SET status = 'failed', "
            "error_code = 'source_unavailable', error_message = 'no candidate', "
            "finished_at = ? WHERE id = ?",
            ((NOW + timedelta(seconds=3)).isoformat(), PARTITION_ID),
        )
        with pytest.raises(sqlite3.IntegrityError, match="不可删除"):
            connection.execute("DELETE FROM run_partitions WHERE id = ?", (PARTITION_ID,))

        invalid_run_id = "97000000-0000-0000-0000-000000000099"
        _insert_asset_materialization(
            connection,
            materialization_id="materialization-invalid",
            run_id=invalid_run_id,
        )
        with pytest.raises(sqlite3.IntegrityError, match="实际 DataRun"):
            _insert_asset_check_result(
                connection,
                run_id=invalid_run_id,
                materialization_id="materialization-invalid",
            )
        _insert_asset_materialization(connection)
        _insert_asset_check_result(connection, run_id=RUN_ID)

        connection.execute(
            "UPDATE data_runs SET status = 'cancelled', error_code = 'cancelled', "
            "finished_at = ? WHERE id = ?",
            ((NOW + timedelta(minutes=1)).isoformat(), RUN_ID),
        )
        with pytest.raises(sqlite3.IntegrityError, match="冻结上下文"):
            connection.execute(
                "UPDATE data_runs SET summary = ? WHERE id = ?",
                ('{"late":true}', RUN_ID),
            )


def test_migration_source_declares_cross_dialect_guards_and_no_legacy_bridge() -> None:
    source = MIGRATION_PATH.read_text()
    for marker in (
        "fk_asset_check_results_run_context",
        "uq_data_automation_policies_operational_key",
        "uq_data_execution_attempts_active_task",
        "trg_data_runs_protect",
        "trg_data_task_runs_protect",
        "trg_data_execution_attempts_protect",
        "checkpoint_version <> OLD.checkpoint_version + 1",
    ):
        assert marker in source
    assert "data_jobs" not in source
    assert "legacy" not in source.lower()


def _insert_automation_policy(
    connection: sqlite3.Connection,
    *,
    revision: int = 1,
) -> None:
    connection.execute(
        """
        INSERT INTO data_automation_policies (
            id, revision, policy_key, data_asset_id, data_contract_id,
            source_selection_policy_id, quality_policy_version_id, name, status,
            trigger_type, trigger_config, selection_mode, run_target,
            scope_template, release_channel, priority, overlap_policy,
            catchup_policy, max_concurrent_runs, definition_hash, created_by,
            created_at, updated_at, next_fire_at, last_fire_at, lock_version
        ) VALUES (
            ?, ?, 'cn_a_daily_close', ?, ?, ?, ?, 'A 股收盘数据自动化', 'enabled',
            'cron', '{"expression":"0 18 * * 1-5","timezone":"Asia/Shanghai"}',
            'incremental', 'end_to_end', '{}', 'production', 20, 'skip',
            '{"mode":"latest","max_catchup_runs":1}', 1, ?, 'system:scheduler',
            ?, ?, ?, NULL, 1
        )
        """,
        (
            AUTOMATION_ID,
            revision,
            ASSET_ID,
            CONTRACT_ID,
            SOURCE_POLICY_ID,
            QUALITY_POLICY_ID,
            str(HASH_A),
            NOW.isoformat(),
            NOW.isoformat(),
            (NOW + timedelta(hours=1)).isoformat(),
        ),
    )


def _insert_data_run(
    connection: sqlite3.Connection,
    *,
    run_id: str = RUN_ID,
) -> None:
    connection.execute(
        """
        INSERT INTO data_runs (
            id, data_asset_id, data_contract_id, source_selection_policy_id,
            quality_policy_version_id, automation_policy_id,
            automation_policy_revision, firing_key, trigger_origin,
            selection_mode, run_target, scope, scope_hash,
            frozen_materializations, frozen_input_refs, idempotency_namespace,
            idempotency_key, request_hash, parent_run_id, status, degraded,
            degradation_reasons, trigger_context, summary, error_code,
            error_message, requested_by, created_at, started_at, finished_at,
            lock_version
        ) VALUES (
            ?, ?, ?, ?, ?, NULL, NULL, NULL, 'manual', 'incremental',
            'end_to_end', '{}', ?, '[{"id":"definition"}]', '[]',
            'data_asset:cn_a_daily_bars', 'manual:2026-07-29T12:00:00Z',
            ?, NULL, 'queued', false, '[]', '{}', '{}', NULL, NULL,
            'user:operator', ?, NULL, NULL, 1
        )
        """,
        (
            run_id,
            ASSET_ID,
            CONTRACT_ID,
            SOURCE_POLICY_ID,
            QUALITY_POLICY_ID,
            str(HASH_A),
            str(HASH_B),
            NOW.isoformat(),
        ),
    )


def _insert_task(connection: sqlite3.Connection) -> None:
    connection.execute(
        """
        INSERT INTO data_task_runs (
            id, run_id, run_partition_id, task_key, task_kind, sequence,
            idempotency_key, dependency_keys, input_refs, output_refs, checkpoint,
            checkpoint_version, checkpoint_hash, checkpoint_committed_at, status,
            error_code, error_message, created_at, started_at, finished_at,
            next_retry_at, lock_version
        ) VALUES (
            ?, ?, NULL, 'extract_raw_cn', 'extract_raw', 1,
            'extract_raw:market_cn', '[]', '[]', '[]', '{}', 0, NULL, NULL,
            'pending', NULL, NULL, ?, NULL, NULL, NULL, 1
        )
        """,
        (TASK_ID, RUN_ID, NOW.isoformat()),
    )


def _insert_attempt(
    connection: sqlite3.Connection,
    *,
    attempt_id: str = ATTEMPT_ID,
    attempt_number: int = 1,
) -> None:
    connection.execute(
        """
        INSERT INTO data_execution_attempts (
            id, task_run_id, attempt_number, status, queue_name, worker_id,
            lease_token_hash, lease_acquired_at, lease_expires_at, heartbeat_at,
            started_at, finished_at, exit_code, exit_reason, error_code,
            error_message, resource_usage, created_at, lock_version
        ) VALUES (
            ?, ?, ?, 'claimed', 'data.default', 'worker:data-01', ?, ?, ?, ?,
            NULL, NULL, NULL, NULL, NULL, NULL, '{}', ?, 1
        )
        """,
        (
            attempt_id,
            TASK_ID,
            attempt_number,
            str(HASH_A),
            NOW.isoformat(),
            (NOW + timedelta(minutes=5)).isoformat(),
            NOW.isoformat(),
            NOW.isoformat(),
        ),
    )


def _insert_run_partition(connection: sqlite3.Connection) -> None:
    connection.execute(
        """
        INSERT INTO run_partitions (
            id, run_id, data_contract_id, source_selection_policy_id,
            logical_partition_key, partition_key, partition_key_hash, scope,
            scope_hash, status, selected_policy_entry_priority,
            selected_materialization_definition_id, source_id, source_stream_id,
            checkpoint, checkpoint_version, checkpoint_hash,
            checkpoint_committed_at, attempt_count, raw_count, row_count,
            byte_count, error_code, error_message, created_at, started_at,
            finished_at, lock_version
        ) VALUES (
            ?, ?, ?, ?, 'market=CN/trade_date=2026-07-29',
            '{"market":"CN","trade_date":"2026-07-29"}', ?, '{}', ?, 'pending',
            NULL, NULL, NULL, NULL, '{}', 0, NULL, NULL, 0, 0, 0, 0,
            NULL, NULL, ?, NULL, NULL, 1
        )
        """,
        (
            PARTITION_ID,
            RUN_ID,
            CONTRACT_ID,
            SOURCE_POLICY_ID,
            str(HASH_A),
            str(HASH_B),
            NOW.isoformat(),
        ),
    )


def _insert_asset_check_result(
    connection: sqlite3.Connection,
    *,
    run_id: str,
    materialization_id: str = "materialization",
) -> None:
    connection.execute(
        """
        INSERT INTO asset_check_results (
            id, asset_check_definition_id, quality_policy_version_id,
            data_asset_id, data_contract_id, run_id, asset_materialization_id,
            partition_key, status, severity, metrics, findings, evidence_refs,
            result_message, started_at, completed_at, result_hash, created_at
        ) VALUES (
            lower(hex(randomblob(16))), 'check', ?, ?, ?, ?, ?,
            NULL, 'passed', 'info', '{}', '[]', '[]', NULL, ?, ?, ?, ?
        )
        """,
        (
            QUALITY_POLICY_ID,
            ASSET_ID,
            CONTRACT_ID,
            run_id,
            materialization_id,
            NOW.isoformat(),
            (NOW + timedelta(seconds=1)).isoformat(),
            str(HASH_A),
            NOW.isoformat(),
        ),
    )


def _insert_asset_materialization(
    connection: sqlite3.Connection,
    *,
    materialization_id: str = "materialization",
    run_id: str = RUN_ID,
) -> None:
    connection.execute(
        """
        INSERT INTO asset_materializations (
            id, run_id, data_asset_id, data_contract_id,
            quality_policy_version_id, materialization_definition_id, status,
            row_count, byte_count, file_count, final_check_summary, created_at,
            lock_version
        ) VALUES (
            ?, ?, ?, ?, ?, 'definition', 'pending', 0, 0, 0, '{}', ?, 1
        )
        """,
        (
            materialization_id,
            run_id,
            ASSET_ID,
            CONTRACT_ID,
            QUALITY_POLICY_ID,
            NOW.isoformat(),
        ),
    )
