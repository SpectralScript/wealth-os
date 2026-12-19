"""以受控时钟验收触发、互斥和补跑事务。"""

import json
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.application.automation_plans import AutomationPlans
from app.application.automation_scheduler import AutomationScheduler, check_automation_retry_slot
from app.application.source_control_contracts import CatalogPrincipal
from app.application.strategy_applications import StrategyApplications
from app.domain.automation_plans import AutomationAvailability, AutomationPlanSpec
from app.domain.execution_identity import canonical
from app.domain.program_run import ProgramRunTransitionError
from app.domain.strategy_applications import StrategyApplicationConflict, StrategyPreflight
from app.domain.strategy_runs import StrategyRunInput
from app.infrastructure.program_runs.automation import enqueue_occurrence
from app.infrastructure.program_runs.repository import decode
from app.models import (
    AuditLog,
    AutomationOccurrence,
    ProgramRunRecord,
    StrategyExecutionApplication,
    StrategyVersion,
)

pytest_plugins = ["tests.test_program_run_execution"]

EVIDENCE = Path(__file__).resolve().parents[3] / "docs/project/evidence/os-p05-s05"
HASH = "sha256:" + "c" * 64
ACTIVATED = datetime(2026, 9, 22, 7, tzinfo=UTC)
DUE = datetime(2026, 9, 22, 8, 15, tzinfo=UTC)
LATE = datetime(2026, 9, 22, 9, tzinfo=UTC)


@pytest.fixture
def scheduler_case(database, monkeypatch):
    past = json.loads((EVIDENCE / "strategy-application.json").read_text())
    template = StrategyPreflight.model_validate(
        {key: past[key] for key in ("plan", "snapshot", "snapshot_hash")}
    )
    receipt = template.snapshot.receipt
    with Session(database) as db, db.begin():
        db.add(
            StrategyVersion(
                id=str(template.plan.strategy_version_id),
                owner_user_id="alice",
                name=receipt.package.name,
                version=receipt.package.version,
                artifact_id=receipt.artifact_id,
                receipt=receipt.model_dump(mode="json"),
                enabled=True,
                revision=1,
                created_at=ACTIVATED,
            )
        )
        db.flush()
        db.add(
            StrategyExecutionApplication(
                id=past["id"],
                owner_user_id="alice",
                strategy_version_id=str(template.plan.strategy_version_id),
                snapshot_hash=template.snapshot_hash,
                plan_json=canonical(template.plan.model_dump(mode="json")),
                snapshot_json=canonical(template.snapshot.model_dump(mode="json")),
                created_at=ACTIVATED,
            )
        )

    clock = SimpleNamespace(
        now=ACTIVATED,
        open=True,
        available=True,
        previous="2026-09-08",
        known_at="2026-09-21T00:00:00Z",
    )
    profile = {
        "profile_id": HASH,
        "operation": "strategy.run",
        "dispatch_enabled": True,
        "adapter_hash": "a" * 64,
        "execution_environment_id": receipt.source_identity,
        "isolation": {"wall_seconds": 60, "memory_mb": 256},
    }
    catalog = SimpleNamespace(entries=lambda: [profile], resolve=lambda _: canonical(profile))
    monkeypatch.setattr(
        "app.infrastructure.program_runs.strategy.FixedEnvironmentCatalog", lambda: catalog
    )
    monkeypatch.setattr(
        "app.infrastructure.program_runs.strategy.get_settings",
        lambda: SimpleNamespace(
            program_run_dispatch_enabled=True,
            celery_research_queue="research",
            program_run_result_root=Path("/unused"),
        ),
    )
    monkeypatch.setattr("app.application.automation_plans.now_china", lambda: clock.now)
    monkeypatch.setattr(
        "app.application.automation_plans.inspection_request", lambda frozen: frozen
    )
    monkeypatch.setattr(
        "app.application.automation_plans.validate_report", lambda frozen, report: None
    )
    reference = uuid4()

    class Browser:
        def describe(self, *_):
            return {
                "reference": {"item_code": "cn_a_trade_calendar"},
                "version_id": HASH,
                "data_name": "trading_calendar",
                "kind": "standard",
            }

        def preview(self, *_, **__):
            return {
                "total_rows": 1,
                "query_hash": HASH,
                "rows": [
                    {
                        "is_open": clock.open,
                        "known_at": clock.known_at,
                        "previous_trading_date": clock.previous,
                    }
                ],
            }

    class Applications(StrategyApplications):
        def preflight(self, plan, *, lock=False):
            return StrategyPreflight.freeze(
                plan, template.snapshot.model_copy(update={"logical_time": plan.logical_time})
            )

    def readiness(_):
        if not clock.available:
            from app.application.quant_gateway import QuantDatasetNotReadyError

            raise QuantDatasetNotReadyError("验收样本输入未就绪。")
        return {}

    def plans(db, owner):
        apps = Applications(
            db,
            SimpleNamespace(
                owner=owner, can_manage=True, execution_receipt=lambda *_, **__: receipt
            ),
            SimpleNamespace(get=lambda *_, **__: {}),
            SimpleNamespace(require_dataset_ready=readiness),
            CatalogPrincipal(f"user:{owner}", frozenset({"researcher"})),
        )
        return AutomationPlans(apps, Browser(), catalog.entries)

    scheduler = AutomationScheduler(
        lambda: Session(database), plans, enqueue_occurrence, lambda: clock.now
    )
    with Session(database) as db:
        service = plans(db, "alice")
        saved = service.create(
            AutomationPlanSpec(
                name="收盘计算",
                application_id=past["id"],
                calendar_reference_id=reference,
                calendar_version_id=HASH,
                calendar_id="sse_a_share",
                frequency="trading_daily",
                scheduled_time="16:00",
                deadline="17:00",
                profile_id=HASH,
                budget={"wall_seconds": 60, "memory_mb": 256},
            )
        )
        service.set_availability(saved.id, AutomationAvailability(enabled=True, revision=1))
    return scheduler, plans, clock, saved.id


def test_重复与并发扫描只创建一个带发件箱的固定请求(database, scheduler_case):
    scheduler, plans, clock, plan_id = scheduler_case
    clock.now = DUE
    with ThreadPoolExecutor(max_workers=2) as workers:
        assert sum(workers.map(lambda _: scheduler.tick(), range(2))) == 1
    assert scheduler.tick() == 0
    with Session(database) as db:
        event = db.scalars(select(AutomationOccurrence)).one()
        row = db.scalars(select(ProgramRunRecord)).one()
        assert event.mode == "scheduled" and event.run_id == row.id
        assert row.delivery_due_at is not None and row.published_at is None
        assert decode(row).run.automation_plan_ref == str(plan_id)
        audit = db.scalars(select(AuditLog).where(AuditLog.action == "program_run.submitted")).one()
        assert audit.entity_id == row.id and audit.details["automation_plan_ref"] == str(plan_id)
        inputs = StrategyRunInput.from_json(row.input_json)
        assert inputs.snapshot.logical_time == DUE
        assert inputs.snapshot.datasets["market"].dataset_id.startswith("sha256:")
        assert inputs.snapshot.model_binding is not None
        with pytest.raises(ProgramRunTransitionError, match="已有排队或执行中的运行"):
            check_automation_retry_slot(db, str(plan_id), "alice", "another-retry")
        check_automation_retry_slot(db, str(plan_id), "alice", row.idempotency_key)
    clock.now += timedelta(days=1)
    assert scheduler.tick() == 1
    with Session(database) as db:
        event = db.scalars(
            select(AutomationOccurrence).order_by(AutomationOccurrence.scheduled_date.desc())
        ).first()
        assert event.phase == "waiting" and event.outcome == "plan_busy" and event.run_id is None


def test_错过的触发仅补跑一次并保留真实登记时间(database, scheduler_case):
    scheduler, plans, clock, plan_id = scheduler_case
    clock.now = LATE
    assert scheduler.tick() == 1
    with Session(database) as db:
        service = plans(db, "alice")
        before = scheduler.list_occurrences(service, plan_id, None).items[0]
        assert before.phase == "missed" and before.run_id is None
        assert before.missed_outcome == "deadline_passed"
    clock.now += timedelta(days=1)
    with Session(database) as db:
        service = plans(db, "alice")
        after = scheduler.backfill(service, plan_id, before.id)
        assert after.mode == "backfill" and after.phase == "submitted"
        assert after.scheduled_at == before.scheduled_at and after.missed_at == before.missed_at
        assert after.submitted_at == clock.now
        assert scheduler.backfill(service, plan_id, before.id) == after
        row = db.scalars(select(ProgramRunRecord)).one()
        assert decode(row).run.created_at == clock.now
        assert StrategyRunInput.from_json(row.input_json).plan.logical_time == clock.now


def test_排队前到达截止时间会原子回滚申请和发件箱(database, scheduler_case):
    scheduler, _, clock, _ = scheduler_case

    def staged(*args):
        identifier = enqueue_occurrence(*args)
        clock.now = LATE
        return identifier

    scheduler.stage_run = staged
    clock.now = DUE
    assert scheduler.tick() == 1
    with Session(database) as db:
        event = db.scalars(select(AutomationOccurrence)).one()
        assert event.phase == "missed" and event.run_id is None
        assert db.scalar(select(func.count()).select_from(ProgramRunRecord)) == 0
        assert db.scalar(select(func.count()).select_from(StrategyExecutionApplication)) == 1


def test_输入未就绪先等待而休市跳过且不能补跑(database, scheduler_case):
    scheduler, plans, clock, plan_id = scheduler_case
    clock.now = DUE
    clock.available = False
    assert scheduler.tick() == 1
    with Session(database) as db:
        occurrence = scheduler.list_occurrences(plans(db, "alice"), plan_id, None).items[0]
        assert occurrence.phase == "waiting" and occurrence.outcome == "input_not_ready"
    clock.now += timedelta(seconds=30)
    clock.open = False
    assert scheduler.tick() == 1
    with Session(database) as db:
        service = plans(db, "alice")
        occurrence = scheduler.list_occurrences(service, plan_id, None).items[0]
        assert occurrence.phase == "skipped" and occurrence.outcome == "market_closed"
        with pytest.raises(StrategyApplicationConflict, match="只有启用计划的错过记录"):
            scheduler.backfill(service, plan_id, occurrence.id)
        assert db.scalar(select(func.count()).select_from(ProgramRunRecord)) == 0


@pytest.mark.parametrize(
    ("availability_offset", "phase", "outcome"),
    [
        (-1, "skipped", "market_closed"),
        (0, "missed", "calendar_unavailable"),
        (1, "missed", "calendar_unavailable"),
    ],
)
def test_迟到扫描仅凭截止前已知的休市证据跳过(
    database, scheduler_case, availability_offset, phase, outcome
):
    from app.infrastructure.program_runs.automation_notices import notices

    scheduler, plans, clock, plan_id = scheduler_case
    clock.open = False
    clock.known_at = (LATE + timedelta(seconds=availability_offset)).isoformat()
    clock.now = LATE + timedelta(minutes=1)
    assert scheduler.tick() == 1 and scheduler.tick() == 0
    with Session(database) as db:
        service = plans(db, "alice")
        occurrence = scheduler.list_occurrences(service, plan_id, None).items[0]
        assert (occurrence.phase, occurrence.outcome) == (phase, outcome)
        assert occurrence.calendar_query_hash == HASH
        assert db.scalar(select(func.count()).select_from(ProgramRunRecord)) == 0
        alerts = notices(service, plan_id, None, clock.now).items
        if phase == "missed":
            assert occurrence.missed_outcome == outcome
            assert [(alert.kind, alert.reason_code) for alert in alerts] == [("missed", outcome)]
        else:
            assert alerts == []


def test_计划暂停结束等待且恢复计划不重复登记原触发(database, scheduler_case):
    scheduler, plans, clock, plan_id = scheduler_case
    clock.now = DUE
    assert scheduler.tick() == 1
    clock.now += timedelta(days=1)
    assert scheduler.tick() == 1
    with Session(database) as db:
        service = plans(db, "alice")
        waiting, submitted = scheduler.list_occurrences(service, plan_id, None).items
        assert waiting.outcome == "plan_busy"
        original = decode(db.get(ProgramRunRecord, str(submitted.run_id)))
        paused = service.set_availability(
            plan_id, AutomationAvailability(enabled=False, revision=2)
        )
        assert scheduler.tick() == 0
        skipped, same = scheduler.list_occurrences(service, plan_id, None).items
        assert (skipped.id, skipped.phase, skipped.outcome) == (waiting.id, "skipped", "disabled")
        assert same == submitted
        service.set_availability(
            plan_id, AutomationAvailability(enabled=True, revision=paused.revision)
        )
    assert scheduler.tick() == 1
    assert scheduler.tick() == 0
    with Session(database) as db:
        rows = db.scalars(select(ProgramRunRecord)).all()
        assert [decode(row) for row in rows] == [original]
        assert scheduler.list_occurrences(plans(db, "alice"), plan_id, None).items == [
            skipped,
            submitted,
        ]


def test_同一计划跨日跳过休市登记开市并保留过期错过原因(database, scheduler_case):
    from app.infrastructure.program_runs.automation_notices import notices

    scheduler, plans, clock, plan_id = scheduler_case
    clock.now, clock.open = DUE, False
    assert scheduler.tick() == 1 and scheduler.tick() == 0
    clock.now, clock.open = DUE + timedelta(days=1), True
    assert scheduler.tick() == 1 and scheduler.tick() == 0
    clock.now, clock.previous = DUE + timedelta(days=2), "2026-09-23"
    assert scheduler.tick() == 1
    clock.now = LATE + timedelta(days=2)
    assert scheduler.tick() == 1 and scheduler.tick() == 0

    with Session(database) as db:
        service = plans(db, "alice")
        missed, submitted, closed = scheduler.list_occurrences(service, plan_id, None).items
        assert closed.phase == "skipped" and closed.outcome == "market_closed"
        assert submitted.phase == "submitted" and submitted.mode == "scheduled"
        assert missed.phase == "missed" and missed.missed_outcome == "data_stale"
        assert db.scalar(select(func.count()).select_from(ProgramRunRecord)) == 1
        read = notices(service, plan_id, None, clock.now)
        assert {notice.kind for notice in read.items} == {"missed", "data_stale"}
        assert {notice.occurrence_id for notice in read.items} == {missed.id}
        with pytest.raises(StrategyApplicationConflict, match="已有排队或执行中的运行"):
            scheduler.backfill(service, plan_id, missed.id)


def test_过期和错过通知使用稳定触发身份且补跑后退出待处理列表(database, scheduler_case):
    from app.infrastructure.program_runs.automation_notices import notices

    scheduler, plans, clock, plan_id = scheduler_case
    clock.now = DUE
    clock.previous = "2026-09-21"
    scheduler.tick()
    with Session(database) as db:
        service = plans(db, "alice")
        waiting = notices(service, plan_id, None, clock.now).items
        assert [item.kind for item in waiting] == ["data_stale"]
        assert waiting == notices(service, plan_id, None, clock.now).items
    clock.now = LATE
    scheduler.tick()
    with Session(database) as db:
        service = plans(db, "alice")
        missed = notices(service, plan_id, None, clock.now).items
        assert {item.kind for item in missed} == {"data_stale", "missed"}
        assert {item.reason_code for item in missed} == {"data_stale"}
        assert {item.occurrence_id for item in missed} == {waiting[0].occurrence_id}
        assert waiting[0].id in {item.id for item in missed}
        clock.previous = "2026-09-08"
        filled = scheduler.backfill(service, plan_id, waiting[0].occurrence_id)
        read = notices(service, plan_id, None, clock.now)
        assert read.items == []
        assert read.latest_timing.run_id == filled.run_id and read.latest_timing.mode == "backfill"
        assert read.latest_timing.trigger_delay_ms == 3_600_000


def test_连续失败按触发聚合且恢复运行结果可重新验真(database, scheduler_case, monkeypatch):
    from app.application.program_run_recovery import request_retry
    from app.domain.program_run import FailureCategory, Lease, RunFailure
    from app.infrastructure.program_runs.automation_notices import notices
    from app.infrastructure.program_runs.repository import SqlExecutionRepository
    from app.infrastructure.program_runs.results import ResultUnavailable

    scheduler, plans, clock, plan_id = scheduler_case

    def finish(db, run_id, at, *, failed):
        repo = SqlExecutionRepository(db)
        record = repo.get(run_id)
        claimed = record.run.claim_current_attempt(
            lease=Lease("worker", "a" * 64, at, at + timedelta(seconds=30), at),
            occurred_at=at,
            expected_version=record.run.lock_version,
        )
        repo.save_state(claimed, expected_version=record.run.lock_version)
        end = at + timedelta(seconds=4)
        terminal = (
            claimed.fail_current_attempt(
                RunFailure(FailureCategory.TIMEOUT, "execution_timeout", "超时", True, end),
                expected_version=claimed.lock_version,
                retry=False,
            )
            if failed
            else claimed.succeed(occurred_at=end, expected_version=claimed.lock_version)
        )
        repo.save_state(terminal, expected_version=claimed.lock_version)
        db.commit()

    clock.now = DUE
    attempt_ids = []
    for _ in range(2):
        assert scheduler.tick() == 1
        with Session(database) as db:
            service = plans(db, "alice")
            event = scheduler.list_occurrences(service, plan_id, None).items[0]
            identifier = str(event.run_id)
            finish(db, identifier, clock.now + timedelta(seconds=3), failed=True)
            attempt_ids.append(identifier)
        clock.now += timedelta(days=1)

    with Session(database) as db:
        service = plans(db, "alice")
        last = notices(service, plan_id, None, clock.now)
        (failure,) = last.items
        assert failure.kind == "consecutive_failures" and failure.reason_code == "execution_timeout"
        assert str(failure.run_id) == attempt_ids[-1]
        assert last.latest_timing.queue_ms == 3000 and last.latest_timing.execution_ms == 4000
        repo = SqlExecutionRepository(db)
        parent = repo.get(attempt_ids[-1])
        retry, _ = request_retry(
            repo,
            SimpleNamespace(resolve=lambda _: parent.environment_json),
            owner="alice",
            active=True,
            run_id=parent.run.run_id,
            key="s04-retry",
            expected_version=parent.run.lock_version,
            now=clock.now,
        )
        assert notices(service, plan_id, None, clock.now).items == []
        finish(db, retry.run.run_id, clock.now + timedelta(seconds=3), failed=True)
        (repeated,) = notices(service, plan_id, None, clock.now).items
        assert repeated.id == failure.id and str(repeated.run_id) == retry.run.run_id
        assert "连续 2 次" in repeated.message
        second_retry, _ = request_retry(
            repo,
            SimpleNamespace(resolve=lambda _: parent.environment_json),
            owner="alice",
            active=True,
            run_id=retry.run.run_id,
            key="s04-retry-again",
            expected_version=repo.get(retry.run.run_id).run.lock_version,
            now=clock.now + timedelta(seconds=12),
        )
        finish(db, second_retry.run.run_id, clock.now + timedelta(seconds=15), failed=False)
        row = db.get(ProgramRunRecord, second_retry.run.run_id)
        row.result_reference = {"kind": "strategy_run_result"}
        db.commit()
        monkeypatch.setattr(
            "app.infrastructure.program_runs.automation_notices.require_strategy_access",
            lambda *_args, **_kwargs: None,
        )

        def unavailable(record, *, max_bytes):
            assert record.run.run_id == second_retry.run.run_id and max_bytes == 24 * 1024
            raise ResultUnavailable("受管结果不可读。")

        reader = SimpleNamespace(read=unavailable)
        (broken,) = notices(service, plan_id, reader, clock.now).items
        assert broken.kind == "result_unavailable" and broken.reason_code == "artifact_unavailable"
        monkeypatch.setattr(
            "app.infrastructure.program_runs.automation_notices.result_projection",
            lambda _, raw: raw,
        )
        reader.read = lambda *_args, **_kwargs: {"ready": True}
        (projection,) = notices(service, plan_id, reader, clock.now).items
        assert projection.id == broken.id and projection.reason_code == "projection_unavailable"
        row.result_projection = {"ready": True}
        db.commit()
        assert notices(service, plan_id, reader, clock.now).items == []
