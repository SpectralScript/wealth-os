from __future__ import annotations

import os
import sqlite3
import subprocess
import sys
import threading
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

import pytest
import sqlalchemy as sa
from test_data_platform_run_creation import (
    QUALITY_POLICY_ID,
    _seed_control_plane,
)
from test_data_platform_source_selection_models import (
    ASSET_ID,
    CONTRACT_ID,
)
from test_data_platform_source_selection_models import (
    POLICY_ID as SOURCE_POLICY_ID,
)

from app.application.data import (
    AssetReleaseSignal,
    AutomationOccurrence,
    AutomationPolicyEvaluator,
    AutomationScheduleCalculator,
    MarketCalendarReader,
)
from app.domain.data import (
    AutomationCatchupMode,
    AutomationCatchupPolicy,
    AutomationFiringOutcome,
    AutomationOverlapPolicy,
    AutomationPolicy,
    AutomationPolicyKey,
    AutomationPolicyStatus,
    AutomationTrigger,
    AutomationTriggerType,
    ReleaseChannel,
    RunStatus,
    RunTarget,
    SelectionMode,
)
from app.infrastructure.data import (
    DATA_PLATFORM_SCHEMA,
    DataPlatformBase,
    SqlAlchemyDataPlatformUnitOfWork,
    create_data_platform_session_factory,
)

CREATED_AT = datetime(2026, 7, 29, 20, tzinfo=UTC)
FIRE_AT = datetime(2026, 7, 29, 21, tzinfo=UTC)
UPSTREAM_ASSET_ID = "71000000-0000-0000-0000-000000000009"
RELEASE_ID = "71000000-0000-0000-0000-000000000010"
API_ROOT = Path(__file__).resolve().parents[1]


class PublishedMarketCalendar(MarketCalendarReader):
    def __init__(self, occurrences: Sequence[AutomationOccurrence]) -> None:
        self._occurrences = tuple(occurrences)

    def list_occurrences(
        self,
        policy: AutomationPolicy,
        *,
        scheduled_from: datetime,
        scheduled_through: datetime,
        limit: int,
    ) -> Sequence[AutomationOccurrence]:
        del policy
        return tuple(
            occurrence
            for occurrence in self._occurrences
            if scheduled_from <= occurrence.scheduled_for <= scheduled_through
        )[:limit]

    def next_occurrence(
        self,
        policy: AutomationPolicy,
        *,
        after: datetime,
    ) -> AutomationOccurrence | None:
        del policy
        return next(
            (
                occurrence
                for occurrence in self._occurrences
                if occurrence.scheduled_for > after
            ),
            None,
        )


@pytest.fixture
def unit_of_work_factory(
    tmp_path: Path,
) -> Callable[[], SqlAlchemyDataPlatformUnitOfWork]:
    engine = sa.create_engine(
        f"sqlite+pysqlite:///{tmp_path / 'automation-evaluator.db'}",
        connect_args={"timeout": 10},
    )
    with engine.begin() as connection:
        connection.exec_driver_sql("PRAGMA journal_mode=WAL")
    mapped_engine = engine.execution_options(
        schema_translate_map={DATA_PLATFORM_SCHEMA: None}
    )
    DataPlatformBase.metadata.create_all(mapped_engine)
    session_factory = create_data_platform_session_factory(engine, test_mode=True)

    def factory() -> SqlAlchemyDataPlatformUnitOfWork:
        return SqlAlchemyDataPlatformUnitOfWork(session_factory)

    _seed_control_plane(factory)
    return factory


def _policy(
    trigger_type: AutomationTriggerType,
    *,
    revision: int = 1,
    status: AutomationPolicyStatus = AutomationPolicyStatus.ENABLED,
    overlap: AutomationOverlapPolicy = AutomationOverlapPolicy.SKIP,
    catchup: AutomationCatchupPolicy | None = None,
    name: str = "A 股日行情自动化",
) -> AutomationPolicy:
    configs: dict[AutomationTriggerType, dict[str, object]] = {
        AutomationTriggerType.ONCE: {"scheduled_at": FIRE_AT.isoformat()},
        AutomationTriggerType.CRON: {
            "expression": "0 21 * * *",
            "timezone": "UTC",
        },
        AutomationTriggerType.INTERVAL: {
            "interval_seconds": 3600,
            "anchor_at": FIRE_AT.isoformat(),
        },
        AutomationTriggerType.MARKET_CALENDAR: {
            "calendar_asset_id": ASSET_ID,
            "release_channel": "production",
            "session_event": "close",
            "offset_seconds": 0,
        },
        AutomationTriggerType.ASSET_RELEASE: {
            "upstream_data_asset_id": UPSTREAM_ASSET_ID,
            "release_channel": "production",
        },
    }
    event_driven = trigger_type is AutomationTriggerType.ASSET_RELEASE
    policy_key = AutomationPolicyKey(f"dm17_{trigger_type.value}")
    return AutomationPolicy(
        id=str(uuid5(NAMESPACE_URL, f"dm17:{policy_key.value}")),
        policy_key=policy_key,
        revision=revision,
        data_asset_id=ASSET_ID,
        data_contract_id=CONTRACT_ID,
        source_selection_policy_id=SOURCE_POLICY_ID,
        quality_policy_version_id=QUALITY_POLICY_ID,
        name=name,
        status=status,
        trigger=AutomationTrigger(trigger_type, configs[trigger_type]),
        selection_mode=SelectionMode.RANGE,
        run_target=RunTarget.END_TO_END,
        scope_template={
            "time_range": {
                "start": "policy_created_at",
                "end": "scheduled_for",
            }
        },
        release_channel=ReleaseChannel.PRODUCTION,
        priority=20,
        overlap_policy=overlap,
        catchup_policy=catchup
        or AutomationCatchupPolicy(
            mode=AutomationCatchupMode.LATEST,
            max_catchup_runs=1,
            max_lookback_seconds=86_400,
        ),
        max_concurrent_runs=1,
        created_by="system:scheduler",
        created_at=CREATED_AT,
        updated_at=CREATED_AT,
        next_fire_at=(
            None
            if event_driven or status is not AutomationPolicyStatus.ENABLED
            else FIRE_AT
        ),
        last_fire_at=None,
        lock_version=1,
    )


def _store_policy(
    unit_of_work_factory: Callable[[], SqlAlchemyDataPlatformUnitOfWork],
    policy: AutomationPolicy,
) -> None:
    with unit_of_work_factory() as unit_of_work:
        unit_of_work.automation_policies.add_revision(policy)
        unit_of_work.commit()


def _market_calendar() -> PublishedMarketCalendar:
    return PublishedMarketCalendar(
        (
            AutomationOccurrence(
                FIRE_AT,
                {
                    "calendar_release_id": RELEASE_ID,
                    "session_date": "2026-07-29",
                    "session_event": "close",
                },
            ),
            AutomationOccurrence(
                FIRE_AT + timedelta(days=1),
                {
                    "calendar_release_id": RELEASE_ID,
                    "session_date": "2026-07-30",
                    "session_event": "close",
                },
            ),
        )
    )


@pytest.mark.parametrize(
    ("trigger_type", "expected_status", "expected_next_fire"),
    (
        (
            AutomationTriggerType.ONCE,
            AutomationPolicyStatus.DISABLED,
            None,
        ),
        (
            AutomationTriggerType.CRON,
            AutomationPolicyStatus.ENABLED,
            FIRE_AT + timedelta(days=1),
        ),
        (
            AutomationTriggerType.INTERVAL,
            AutomationPolicyStatus.ENABLED,
            FIRE_AT + timedelta(hours=1),
        ),
        (
            AutomationTriggerType.MARKET_CALENDAR,
            AutomationPolicyStatus.ENABLED,
            FIRE_AT + timedelta(days=1),
        ),
        (
            AutomationTriggerType.ASSET_RELEASE,
            AutomationPolicyStatus.ENABLED,
            None,
        ),
    ),
)
def test_five_trigger_types_create_one_audited_run_and_advance_cursor(
    unit_of_work_factory: Callable[[], SqlAlchemyDataPlatformUnitOfWork],
    trigger_type: AutomationTriggerType,
    expected_status: AutomationPolicyStatus,
    expected_next_fire: datetime | None,
) -> None:
    policy = _policy(trigger_type)
    _store_policy(unit_of_work_factory, policy)
    evaluator = AutomationPolicyEvaluator(
        unit_of_work_factory,
        market_calendar_reader=_market_calendar(),
        clock=lambda: FIRE_AT,
    )

    if trigger_type is AutomationTriggerType.ASSET_RELEASE:
        (result,) = evaluator.evaluate_asset_release(
            AssetReleaseSignal(
                data_asset_id=UPSTREAM_ASSET_ID,
                release_channel=ReleaseChannel.PRODUCTION,
                release_id=RELEASE_ID,
                generation=1,
                published_at=FIRE_AT,
            )
        )
    else:
        result = evaluator.evaluate_revision(
            policy.policy_key,
            policy.revision,
            observed_at=FIRE_AT,
        )

    assert result.changed
    assert len(result.runs) == 1
    assert len(result.firings) == 1
    assert result.firings[0].outcome is AutomationFiringOutcome.RUN_CREATED
    assert result.firings[0].run_id == result.runs[0].id
    assert result.policy.status is expected_status
    assert result.policy.next_fire_at == expected_next_fire
    assert result.policy.last_fire_at == FIRE_AT
    assert result.runs[0].automation_policy_revision == 1
    assert result.runs[0].firing_key == result.firings[0].firing_key


@pytest.mark.parametrize(
    ("overlap", "expected_outcome", "expected_run_count", "first_status"),
    (
        (
            AutomationOverlapPolicy.SKIP,
            AutomationFiringOutcome.SKIPPED,
            1,
            RunStatus.QUEUED,
        ),
        (
            AutomationOverlapPolicy.QUEUE,
            AutomationFiringOutcome.RUN_CREATED,
            2,
            RunStatus.QUEUED,
        ),
        (
            AutomationOverlapPolicy.COALESCE,
            AutomationFiringOutcome.COALESCED,
            1,
            RunStatus.QUEUED,
        ),
        (
            AutomationOverlapPolicy.CANCEL_PREVIOUS,
            AutomationFiringOutcome.RUN_CREATED,
            2,
            RunStatus.CANCELLED,
        ),
    ),
)
def test_overlap_policy_records_explicit_decision(
    unit_of_work_factory: Callable[[], SqlAlchemyDataPlatformUnitOfWork],
    overlap: AutomationOverlapPolicy,
    expected_outcome: AutomationFiringOutcome,
    expected_run_count: int,
    first_status: RunStatus,
) -> None:
    policy = _policy(AutomationTriggerType.INTERVAL, overlap=overlap)
    _store_policy(unit_of_work_factory, policy)
    evaluator = AutomationPolicyEvaluator(
        unit_of_work_factory,
        clock=lambda: FIRE_AT,
    )
    first = evaluator.evaluate_revision(policy.policy_key, 1, observed_at=FIRE_AT)
    second = evaluator.evaluate_revision(
        policy.policy_key,
        1,
        observed_at=FIRE_AT + timedelta(hours=1),
    )

    assert second.firings[0].outcome is expected_outcome
    with unit_of_work_factory() as unit_of_work:
        runs = tuple(unit_of_work.data_runs.list_for_asset(ASSET_ID, limit=10))
    assert len(runs) == expected_run_count
    first_run = next(run for run in runs if run.id == first.runs[0].id)
    assert first_run.status is first_status
    if overlap is AutomationOverlapPolicy.COALESCE:
        assert second.firings[0].run_id == first.runs[0].id


@pytest.mark.parametrize(
    ("catchup", "expected_schedules", "expected_next"),
    (
        (
            AutomationCatchupPolicy(
                mode=AutomationCatchupMode.SKIP,
                max_catchup_runs=0,
                max_lookback_seconds=0,
            ),
            (FIRE_AT + timedelta(hours=3),),
            FIRE_AT + timedelta(hours=4),
        ),
        (
            AutomationCatchupPolicy(
                mode=AutomationCatchupMode.LATEST,
                max_catchup_runs=1,
                max_lookback_seconds=86_400,
            ),
            (FIRE_AT + timedelta(hours=3),),
            FIRE_AT + timedelta(hours=4),
        ),
        (
            AutomationCatchupPolicy(
                mode=AutomationCatchupMode.ALL,
                max_catchup_runs=2,
                max_lookback_seconds=86_400,
            ),
            (FIRE_AT, FIRE_AT + timedelta(hours=1)),
            FIRE_AT + timedelta(hours=2),
        ),
    ),
)
def test_catchup_policy_is_bounded_and_audited(
    unit_of_work_factory: Callable[[], SqlAlchemyDataPlatformUnitOfWork],
    catchup: AutomationCatchupPolicy,
    expected_schedules: tuple[datetime, ...],
    expected_next: datetime,
) -> None:
    policy = _policy(
        AutomationTriggerType.INTERVAL,
        overlap=AutomationOverlapPolicy.QUEUE,
        catchup=catchup,
    )
    _store_policy(unit_of_work_factory, policy)
    result = AutomationPolicyEvaluator(
        unit_of_work_factory,
        clock=lambda: FIRE_AT + timedelta(hours=3),
    ).evaluate_revision(
        policy.policy_key,
        1,
        observed_at=FIRE_AT + timedelta(hours=3),
    )

    assert tuple(firing.scheduled_for for firing in result.firings) == expected_schedules
    assert result.policy.next_fire_at == expected_next
    assert all("catchup_mode" in firing.details for firing in result.firings)
    assert len(result.runs) == len(expected_schedules)


def test_paused_policy_never_creates_firing_or_run(
    unit_of_work_factory: Callable[[], SqlAlchemyDataPlatformUnitOfWork],
) -> None:
    policy = _policy(
        AutomationTriggerType.INTERVAL,
        status=AutomationPolicyStatus.PAUSED,
    )
    _store_policy(unit_of_work_factory, policy)

    result = AutomationPolicyEvaluator(
        unit_of_work_factory,
        clock=lambda: FIRE_AT,
    ).evaluate_revision(policy.policy_key, 1)

    assert not result.changed
    assert result.firings == ()
    assert result.runs == ()
    assert result.policy.status is AutomationPolicyStatus.PAUSED


def test_stale_once_firing_is_audited_and_disabled_without_creating_run(
    unit_of_work_factory: Callable[[], SqlAlchemyDataPlatformUnitOfWork],
) -> None:
    policy = _policy(
        AutomationTriggerType.ONCE,
        catchup=AutomationCatchupPolicy(
            mode=AutomationCatchupMode.LATEST,
            max_catchup_runs=1,
            max_lookback_seconds=3600,
        ),
    )
    _store_policy(unit_of_work_factory, policy)

    result = AutomationPolicyEvaluator(
        unit_of_work_factory,
        clock=lambda: FIRE_AT + timedelta(days=1),
    ).evaluate_revision(
        policy.policy_key,
        1,
        observed_at=FIRE_AT + timedelta(days=1),
    )

    assert result.runs == ()
    assert result.firings[0].outcome is AutomationFiringOutcome.SKIPPED
    assert result.firings[0].reason_code == "stale_outside_catchup_window"
    assert result.policy.status is AutomationPolicyStatus.DISABLED


def test_distinct_asset_releases_with_same_publish_time_have_distinct_firings(
    unit_of_work_factory: Callable[[], SqlAlchemyDataPlatformUnitOfWork],
) -> None:
    policy = _policy(
        AutomationTriggerType.ASSET_RELEASE,
        overlap=AutomationOverlapPolicy.QUEUE,
    )
    _store_policy(unit_of_work_factory, policy)
    evaluator = AutomationPolicyEvaluator(
        unit_of_work_factory,
        clock=lambda: FIRE_AT,
    )
    signals = (
        AssetReleaseSignal(
            data_asset_id=UPSTREAM_ASSET_ID,
            release_channel=ReleaseChannel.PRODUCTION,
            release_id=RELEASE_ID,
            generation=1,
            published_at=FIRE_AT,
        ),
        AssetReleaseSignal(
            data_asset_id=UPSTREAM_ASSET_ID,
            release_channel=ReleaseChannel.PRODUCTION,
            release_id="71000000-0000-0000-0000-000000000011",
            generation=2,
            published_at=FIRE_AT,
        ),
    )

    results = tuple(
        evaluator.evaluate_asset_release(signal)[0] for signal in signals
    )

    assert len({result.firings[0].firing_key for result in results}) == 2
    assert all(
        result.firings[0].outcome is AutomationFiringOutcome.RUN_CREATED
        for result in results
    )
    assert results[-1].policy.last_fire_at == FIRE_AT


def test_two_evaluators_competing_for_same_firing_create_only_one_run(
    unit_of_work_factory: Callable[[], SqlAlchemyDataPlatformUnitOfWork],
) -> None:
    policy = _policy(AutomationTriggerType.ONCE)
    _store_policy(unit_of_work_factory, policy)
    barrier = threading.Barrier(2)
    evaluators = (
        AutomationPolicyEvaluator(unit_of_work_factory, clock=lambda: FIRE_AT),
        AutomationPolicyEvaluator(unit_of_work_factory, clock=lambda: FIRE_AT),
    )
    for evaluator in evaluators:
        original = evaluator._schedule.plan_due

        def synchronized_plan(
            selected_policy: AutomationPolicy,
            *,
            observed_at: datetime,
            original_plan: Callable[..., object] = original,
        ) -> object:
            planned = original_plan(selected_policy, observed_at=observed_at)
            barrier.wait(timeout=10)
            return planned

        evaluator._schedule.plan_due = synchronized_plan  # type: ignore[method-assign]

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = tuple(
            executor.map(
                lambda evaluator: evaluator.evaluate_revision(
                    policy.policy_key,
                    1,
                    observed_at=FIRE_AT,
                ),
                evaluators,
            )
        )

    with unit_of_work_factory() as unit_of_work:
        runs = tuple(unit_of_work.data_runs.list_for_asset(ASSET_ID, limit=10))
        firings = tuple(
            unit_of_work.automation_firings.list_for_policy(policy.id, 1, limit=10)
        )
    assert len(runs) == 1
    assert len(firings) == 1
    assert {result.runs[0].id for result in results} == {runs[0].id}


def test_postgresql_competing_evaluators_use_cas_and_unique_firing_fact() -> None:
    database_url = os.environ.get("DATABASE_URL", "")
    if os.environ.get("APP_ENV") != "test" or not database_url.startswith(
        "postgresql"
    ):
        pytest.skip("仅在隔离 PostgreSQL 测试环境验证真实 evaluator 竞争。")
    upgrade = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=API_ROOT,
        env=os.environ.copy(),
        capture_output=True,
        check=False,
        text=True,
    )
    assert upgrade.returncode == 0, upgrade.stdout + upgrade.stderr
    engine = sa.create_engine(database_url)
    session_factory = create_data_platform_session_factory(engine)

    def unit_of_work_factory() -> SqlAlchemyDataPlatformUnitOfWork:
        return SqlAlchemyDataPlatformUnitOfWork(session_factory)

    try:
        _seed_control_plane(unit_of_work_factory)
        policy = _policy(AutomationTriggerType.ONCE)
        _store_policy(unit_of_work_factory, policy)
        barrier = threading.Barrier(2)
        evaluators = (
            AutomationPolicyEvaluator(unit_of_work_factory, clock=lambda: FIRE_AT),
            AutomationPolicyEvaluator(unit_of_work_factory, clock=lambda: FIRE_AT),
        )
        for evaluator in evaluators:
            original = evaluator._schedule.plan_due

            def synchronized_plan(
                selected_policy: AutomationPolicy,
                *,
                observed_at: datetime,
                original_plan: Callable[..., object] = original,
            ) -> object:
                planned = original_plan(selected_policy, observed_at=observed_at)
                barrier.wait(timeout=10)
                return planned

            evaluator._schedule.plan_due = synchronized_plan  # type: ignore[assignment]

        with ThreadPoolExecutor(max_workers=2) as executor:
            results = tuple(
                executor.map(
                    lambda evaluator: evaluator.evaluate_revision(
                        policy.policy_key,
                        1,
                        observed_at=FIRE_AT,
                    ),
                    evaluators,
                )
            )

        with unit_of_work_factory() as unit_of_work:
            runs = tuple(unit_of_work.data_runs.list_for_asset(ASSET_ID, limit=10))
            firings = tuple(
                unit_of_work.automation_firings.list_for_policy(
                    policy.id,
                    1,
                    limit=10,
                )
            )
        inspector = sa.inspect(engine)
        assert "automation_firings" in inspector.get_table_names(
            schema=DATA_PLATFORM_SCHEMA
        )
        assert len(runs) == 1
        assert len(firings) == 1
        assert {result.runs[0].id for result in results} == {runs[0].id}
        assert any(result.concurrent_reuse for result in results)
    finally:
        engine.dispose()


def test_new_policy_revision_does_not_change_existing_run_context(
    unit_of_work_factory: Callable[[], SqlAlchemyDataPlatformUnitOfWork],
) -> None:
    revision_one = _policy(AutomationTriggerType.ONCE)
    _store_policy(unit_of_work_factory, revision_one)
    first = AutomationPolicyEvaluator(
        unit_of_work_factory,
        clock=lambda: FIRE_AT,
    ).evaluate_revision(revision_one.policy_key, 1)
    revision_two = replace(
        revision_one,
        revision=2,
        name="修改后的自动化定义",
        status=AutomationPolicyStatus.ENABLED,
        trigger=AutomationTrigger(
            AutomationTriggerType.ONCE,
            {"scheduled_at": (FIRE_AT + timedelta(days=1)).isoformat()},
        ),
        created_at=FIRE_AT + timedelta(minutes=1),
        updated_at=FIRE_AT + timedelta(minutes=1),
        next_fire_at=FIRE_AT + timedelta(days=1),
        last_fire_at=None,
        lock_version=1,
        definition_hash=None,
    )
    _store_policy(unit_of_work_factory, revision_two)

    with unit_of_work_factory() as unit_of_work:
        stored = unit_of_work.data_runs.get(first.runs[0].id)

    assert stored is not None
    assert stored.automation_policy_id == revision_one.id
    assert stored.automation_policy_revision == 1
    assert stored.firing_key == first.firings[0].firing_key
    scheduled_for = stored.trigger_context["scheduled_for"]
    assert isinstance(scheduled_for, str)
    assert datetime.fromisoformat(scheduled_for.replace("Z", "+00:00")) == FIRE_AT


def test_cron_uses_iana_timezone_and_skips_nonexistent_dst_time() -> None:
    trigger = AutomationTrigger(
        AutomationTriggerType.CRON,
        {
            "expression": "30 2 * * *",
            "timezone": "America/New_York",
        },
    )
    calculator = AutomationScheduleCalculator()

    next_fire = calculator.initial_fire_at(
        trigger,
        after=datetime(2026, 3, 8, 6, 31, tzinfo=UTC),
    )

    assert next_fire == datetime(2026, 3, 9, 6, 30, tzinfo=UTC)


@pytest.mark.parametrize(
    "expression",
    (
        "60 * * * *",
        "*/0 * * * *",
        "1--2 * * * *",
        "1,,2 * * * *",
    ),
)
def test_cron_rejects_out_of_range_or_ambiguous_fields(expression: str) -> None:
    with pytest.raises(ValueError, match="cron"):
        AutomationTrigger(
            AutomationTriggerType.CRON,
            {
                "expression": expression,
                "timezone": "UTC",
            },
        )


def test_migration_creates_immutable_firing_fact_table(tmp_path: Path) -> None:
    database_path = tmp_path / "automation-firings.sqlite"
    environment = os.environ.copy()
    environment["APP_ENV"] = "test"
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
        revision = connection.execute(
            "SELECT version_num FROM alembic_version"
        ).fetchone()
        triggers = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'trigger'"
            )
        }
        connection.execute(
            """
            INSERT INTO automation_firings (
                id, automation_policy_id, automation_policy_revision,
                policy_key, firing_key, trigger_type, scheduled_for,
                evaluated_at, outcome, reason_code, run_id,
                trigger_reference, details, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                "71000000-0000-0000-0000-000000000020",
                "71000000-0000-0000-0000-000000000021",
                1,
                "dm17_migration_probe",
                "firing:migration-probe",
                "once",
                FIRE_AT.isoformat(),
                FIRE_AT.isoformat(),
                "skipped",
                "migration_probe",
                None,
                "{}",
                "{}",
                FIRE_AT.isoformat(),
            ),
        )
        with pytest.raises(sqlite3.IntegrityError, match="不可变决策事实"):
            connection.execute(
                "UPDATE automation_firings SET reason_code = ? WHERE id = ?",
                (
                    "mutated",
                    "71000000-0000-0000-0000-000000000020",
                ),
            )

    assert revision == ("20260814_0124",)
    assert {
        "trg_automation_firings_no_update",
        "trg_automation_firings_no_delete",
    } <= triggers
