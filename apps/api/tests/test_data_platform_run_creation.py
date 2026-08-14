from __future__ import annotations

import os
import socket
import sqlite3
import subprocess
import sys
from collections.abc import Callable, Iterator
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

import pytest
import sqlalchemy as sa
from test_data_platform_quality_models import check_definition, quality_policy
from test_data_platform_source_selection_models import (
    FALLBACK_DEFINITION_ID,
    FALLBACK_SOURCE_ID,
    FALLBACK_STREAM_ID,
    PRIMARY_DEFINITION_ID,
    PRIMARY_SOURCE_ID,
    PRIMARY_STREAM_ID,
    connector_model,
    data_asset,
    data_contract,
    materialization_definition,
    source,
    source_selection_policy,
    source_stream,
    stream_definition_model,
)

from app.application.data import (
    RunCreator,
    RunIdempotencyConflictError,
    RunRequest,
)
from app.domain.data import (
    AssetKey,
    ContractVersion,
    DataScope,
    DefinitionCode,
    DefinitionStatus,
    OutboxEventStatus,
    PartitionKey,
    RunTarget,
    SelectionMode,
    TimeRange,
    TriggerOrigin,
)
from app.infrastructure.data import (
    DATA_PLATFORM_SCHEMA,
    DataOutboxEventModel,
    DataPlatformBase,
    DataRunModel,
    DataRunSourceBindingModel,
    DataTaskRunModel,
    SqlAlchemyDataOutboxEventRepository,
    SqlAlchemyDataPlatformUnitOfWork,
    create_data_platform_session_factory,
)

NOW = datetime(2026, 7, 29, 20, tzinfo=UTC)
QUALITY_POLICY_ID = "7a000000-0000-0000-0000-000000000001"
API_ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def unit_of_work_factory(
    tmp_path: Path,
) -> Callable[[], SqlAlchemyDataPlatformUnitOfWork]:
    engine = sa.create_engine(f"sqlite+pysqlite:///{tmp_path / 'run-creation.db'}")
    mapped_engine = engine.execution_options(schema_translate_map={DATA_PLATFORM_SCHEMA: None})
    DataPlatformBase.metadata.create_all(mapped_engine)
    factory = create_data_platform_session_factory(engine, test_mode=True)
    _seed_control_plane(lambda: SqlAlchemyDataPlatformUnitOfWork(factory))
    return lambda: SqlAlchemyDataPlatformUnitOfWork(factory)


def _seed_control_plane(
    unit_of_work_factory: Callable[[], SqlAlchemyDataPlatformUnitOfWork],
) -> None:
    policy = source_selection_policy()
    quality = replace(
        quality_policy(status=DefinitionStatus.DRAFT),
        id=QUALITY_POLICY_ID,
        data_contract_id=data_contract().id,
        definition_hash=None,
    )
    with unit_of_work_factory() as unit_of_work:
        session = unit_of_work._active_session()
        session.add_all(
            (
                connector_model(),
                connector_model(fallback=True),
                stream_definition_model(),
                stream_definition_model(fallback=True),
            )
        )
        session.flush()
        unit_of_work.data_assets.add(data_asset())
        session.flush()
        unit_of_work.data_contracts.add_revision(data_contract())
        session.flush()
        unit_of_work.materialization_definitions.add_revision(
            materialization_definition(
                definition_id=PRIMARY_DEFINITION_ID,
                code="primary_daily",
                status=DefinitionStatus.DRAFT,
            )
        )
        unit_of_work.materialization_definitions.add_revision(
            materialization_definition(
                definition_id=FALLBACK_DEFINITION_ID,
                code="fallback_daily",
                status=DefinitionStatus.DRAFT,
            )
        )
        session.flush()
        unit_of_work.sources.add(
            replace(
                source(
                    source_id=PRIMARY_SOURCE_ID,
                    source_key="primary_market_source",
                ),
                lock_version=3,
            )
        )
        unit_of_work.sources.add(
            replace(
                source(
                    source_id=FALLBACK_SOURCE_ID,
                    source_key="fallback_market_source",
                ),
                lock_version=5,
            )
        )
        session.flush()
        unit_of_work.source_streams.add(
            replace(
                source_stream(
                    source_id=PRIMARY_SOURCE_ID,
                    source_key="primary_market_source",
                    source_stream_id=PRIMARY_STREAM_ID,
                ),
                lock_version=7,
            )
        )
        unit_of_work.source_streams.add(
            replace(
                source_stream(
                    source_id=FALLBACK_SOURCE_ID,
                    source_key="fallback_market_source",
                    source_stream_id=FALLBACK_STREAM_ID,
                ),
                lock_version=11,
            )
        )
        session.flush()
        unit_of_work.source_selection_policies.add_revision(policy)
        unit_of_work.asset_check_definitions.add_revision(check_definition())
        session.flush()
        unit_of_work.quality_policy_versions.add_revision(quality)
        unit_of_work.commit()
    with unit_of_work_factory() as unit_of_work:
        for code in ("primary_daily", "fallback_daily"):
            assert unit_of_work.materialization_definitions.transition_status(
                DefinitionCode(code),
                1,
                expected=DefinitionStatus.DRAFT,
                target=DefinitionStatus.TESTING,
            )
        assert unit_of_work.source_selection_policies.transition_status(
            data_contract().id,
            1,
            expected=DefinitionStatus.DRAFT,
            target=DefinitionStatus.VALIDATING,
        )
        assert unit_of_work.quality_policy_versions.transition_status(
            data_contract().id,
            1,
            expected=DefinitionStatus.DRAFT,
            target=DefinitionStatus.VALIDATING,
        )
        unit_of_work.commit()
    with unit_of_work_factory() as unit_of_work:
        for code in ("primary_daily", "fallback_daily"):
            assert unit_of_work.materialization_definitions.transition_status(
                DefinitionCode(code),
                1,
                expected=DefinitionStatus.TESTING,
                target=DefinitionStatus.ACTIVE,
            )
        assert unit_of_work.source_selection_policies.transition_status(
            data_contract().id,
            1,
            expected=DefinitionStatus.VALIDATING,
            target=DefinitionStatus.ACTIVE,
        )
        assert unit_of_work.quality_policy_versions.transition_status(
            data_contract().id,
            1,
            expected=DefinitionStatus.VALIDATING,
            target=DefinitionStatus.ACTIVE,
        )
        unit_of_work.commit()


def _request(**overrides: object) -> RunRequest:
    values: dict[str, object] = {
        "asset_key": AssetKey("cn_a_daily_bars"),
        "contract_version": ContractVersion(1),
        "source_selection_policy_version": 1,
        "quality_policy_version": 1,
        "trigger_origin": TriggerOrigin.MANUAL,
        "selection_mode": SelectionMode.RANGE,
        "run_target": RunTarget.END_TO_END,
        "scope": DataScope(
            time_range=TimeRange(NOW, NOW + timedelta(days=1)),
            partitions=(
                PartitionKey({"market": "CN", "trade_date": "2026-07-29"}),
            ),
        ),
        "idempotency_key": "console:cn-bars:2026-07-29",
        "requested_by": "user:data-operator",
        "trigger_context": {"requested_from": "data_console"},
        "execution_budget": {"max_requests": 500},
        "reason": "补齐当日行情",
    }
    values.update(overrides)
    return RunRequest(**values)  # type: ignore[arg-type]


def _ids() -> Iterator[str]:
    for label in ("run", "task", "event"):
        yield str(uuid5(NAMESPACE_URL, f"dm16:{label}"))


def _creator(
    unit_of_work_factory: Callable[[], SqlAlchemyDataPlatformUnitOfWork],
) -> RunCreator:
    ids = _ids()
    return RunCreator(
        unit_of_work_factory,
        clock=lambda: NOW,
        id_factory=lambda: next(ids),
    )


def test_repeated_request_reuses_exact_run_task_and_outbox(
    unit_of_work_factory: Callable[[], SqlAlchemyDataPlatformUnitOfWork],
) -> None:
    creator = _creator(unit_of_work_factory)

    first = creator.create(_request())
    second = creator.create(_request())

    assert first.reused is False
    assert second.reused is True
    assert second.run == first.run
    assert second.initial_task == first.initial_task
    assert second.outbox_event == first.outbox_event
    assert first.outbox_event.status is OutboxEventStatus.PENDING
    assert first.outbox_event.payload == {
        "run_id": first.run.id,
        "data_asset_id": first.run.data_asset_id,
        "request_hash": str(first.run.request_hash),
        "scope_hash": str(first.run.scope_hash),
        "initial_task_ids": (first.initial_task.id,),
    }

    with unit_of_work_factory() as unit_of_work:
        assert len(unit_of_work.data_task_runs.list_for_run(first.run.id)) == 1
        assert (
            unit_of_work.outbox_events.get_for_aggregate(
                first.run.id,
                "data_run.queued",
                1,
            )
            == first.outbox_event
        )


def test_same_idempotency_key_rejects_different_request(
    unit_of_work_factory: Callable[[], SqlAlchemyDataPlatformUnitOfWork],
) -> None:
    creator = _creator(unit_of_work_factory)
    creator.create(_request())

    with pytest.raises(RunIdempotencyConflictError, match="不同 RunRequest"):
        creator.create(
            _request(
                execution_budget={"max_requests": 501},
            )
        )


def test_run_freezes_source_and_stream_lock_versions_without_network_access(
    unit_of_work_factory: Callable[[], SqlAlchemyDataPlatformUnitOfWork],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def reject_network(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("CreateRun 不得访问网络。")

    monkeypatch.setattr(socket.socket, "connect", reject_network)
    result = _creator(unit_of_work_factory).create(
        _request(source_id=PRIMARY_SOURCE_ID)
    )

    assert result.run.frozen_source_bindings == (
        result.run.frozen_source_bindings[0],
    )
    binding = result.run.frozen_source_bindings[0]
    assert binding.source_id == PRIMARY_SOURCE_ID
    assert binding.source_lock_version == 1
    assert binding.source_stream_id == PRIMARY_STREAM_ID
    assert binding.source_stream_lock_version == 1

    with unit_of_work_factory() as unit_of_work:
        current = unit_of_work.sources.get(PRIMARY_SOURCE_ID)
        assert current is not None
        updated = replace(
            current,
            name="已修改的来源名称",
            updated_by="user:data-operator",
            lock_version=current.lock_version + 1,
        )
        assert unit_of_work.sources.update(
            updated,
            expected_lock_version=current.lock_version,
        )
        unit_of_work.commit()
    with unit_of_work_factory() as unit_of_work:
        stored = unit_of_work.data_runs.get(result.run.id)
        assert stored is not None
        assert stored.frozen_source_bindings[0].source_lock_version == 1


def test_outbox_append_failure_rolls_back_run_task_and_source_bindings(
    unit_of_work_factory: Callable[[], SqlAlchemyDataPlatformUnitOfWork],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fail_append(
        _repository: SqlAlchemyDataOutboxEventRepository,
        _event: object,
    ) -> None:
        raise RuntimeError("模拟 outbox 写入失败")

    monkeypatch.setattr(
        SqlAlchemyDataOutboxEventRepository,
        "append",
        fail_append,
    )
    with pytest.raises(RuntimeError, match="outbox 写入失败"):
        _creator(unit_of_work_factory).create(_request())

    with unit_of_work_factory() as unit_of_work:
        session = unit_of_work._active_session()
        counts = tuple(
            session.scalar(sa.select(sa.func.count()).select_from(model))
            for model in (
                DataRunModel,
                DataRunSourceBindingModel,
                DataTaskRunModel,
                DataOutboxEventModel,
            )
        )
    assert counts == (0, 0, 0, 0)


def test_run_source_binding_and_outbox_payload_are_database_immutable(
    unit_of_work_factory: Callable[[], SqlAlchemyDataPlatformUnitOfWork],
) -> None:
    result = _creator(unit_of_work_factory).create(_request())
    with unit_of_work_factory() as unit_of_work:
        session = unit_of_work._active_session()
        binding = session.get(
            DataRunSourceBindingModel,
            (result.run.id, 1),
        )
        event = session.get(DataOutboxEventModel, result.outbox_event.id)
        assert binding is not None
        assert event is not None
        binding.source_lock_version += 1
        with pytest.raises(ValueError, match="来源版本快照"):
            session.flush()
        session.rollback()

    with unit_of_work_factory() as unit_of_work:
        session = unit_of_work._active_session()
        event = session.get(DataOutboxEventModel, result.outbox_event.id)
        assert event is not None
        event.payload = {"run_id": result.run.id}
        with pytest.raises(ValueError, match="业务身份"):
            session.flush()


def test_migration_defines_isolated_tables_and_guards(tmp_path: Path) -> None:
    database_path = tmp_path / "run-creation-migration.sqlite"
    environment = os.environ.copy()
    environment["DATABASE_URL"] = f"sqlite:///{database_path}"
    environment["DATA_PLATFORM_SCHEMA_TRANSLATE_FOR_TESTS"] = "1"
    upgrade = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=API_ROOT,
        env=environment,
        capture_output=True,
        check=False,
        text=True,
    )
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

    source = (
        API_ROOT / "alembic/versions/20260729_0106_run_creation_outbox.py"
    ).read_text()

    assert revision == ("20260814_0124",)
    assert {"data_run_source_bindings", "outbox_events"} <= tables
    assert {
        "trg_data_run_source_bindings_no_update",
        "trg_data_run_source_bindings_no_delete",
        "trg_outbox_events_protect_identity",
        "trg_outbox_events_protect_transition",
        "trg_outbox_events_no_delete",
    } <= triggers
    assert '"data_run_source_bindings"' in source
    assert '"outbox_events"' in source
    assert '"data_outbox_events"' not in source
    assert "source_lock_version" in source
    assert "source_stream_lock_version" in source
    assert "protect_outbox_event_identity" in source
    assert "reject_run_source_binding_mutation" in source
