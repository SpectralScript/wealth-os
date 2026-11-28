"""固定比较的复核版本、权限与审计契约。"""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from types import SimpleNamespace

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.application.program_runs import ExecutionForbiddenError, submit_execution
from app.application.strategy_comparison import (
    CONDITION_LABELS,
    StrategyComparisonConflict,
    StrategyComparisons,
)
from app.domain.strategy_comparison import StrategyRelativeReturns
from app.infrastructure.program_runs.catalog import FixedEnvironmentCatalog
from app.infrastructure.program_runs.repository import SqlExecutionRepository
from app.models import AuditLog, User
from app.models.auth import Role
from app.models.strategy_comparison import StrategyComparisonReview
from app.schemas.strategy_comparison import (
    StrategyComparisonMetrics,
    StrategyComparisonSide,
    StrategyReviewSave,
)
from tests.test_program_run_execution import NOW, command
from tests.test_program_run_execution import database as database

DIGEST = "sha256:" + "a" * 64


@pytest.fixture
def pair(database):
    with Session(database) as db:
        actor = db.get(User, "alice")
        actor.roles = [Role(code="researcher", name="研究员")]
        db.commit()
        return tuple(
            submit_execution(
                SqlExecutionRepository(db),
                FixedEnvironmentCatalog(),
                owner="alice",
                active=True,
                command=command(key=key),
                now=NOW,
                queue="research",
            )[0].run.run_id
            for key in ("baseline", "variant")
        )


def comparisons(db, *, different=None, owner="alice"):
    def compare_returns(baseline, variant):
        assert baseline != variant
        return StrategyRelativeReturns(
            observations=2,
            mean_net_return="0.01",
            mean_baseline_return="0.02",
            mean_excess_return="-0.01",
        )

    gateway = SimpleNamespace(compare_fixed_backtest_returns=compare_returns)
    service = StrategyComparisons(db, None, gateway, user=db.get(User, owner))
    calls = []

    def read(run_id):
        calls.append(run_id)
        conditions = dict.fromkeys(CONDITION_LABELS, DIGEST)
        if different and len(calls) % 2 == 0:
            conditions[different] = "不同条件"
        return (
            StrategyComparisonSide(
                run_id=run_id,
                source_run_id="source",
                strategy_name="comparison_sample",
                strategy_version="1.0.0",
                implementation_hash=DIGEST,
                parameters={},
                request_hash=DIGEST,
                result_hash=DIGEST,
                artifact_hash=DIGEST,
                manifest_hash=DIGEST,
            ),
            conditions,
            StrategyComparisonMetrics(
                final_equity=10000,
                total_return=0,
                maximum_drawdown=0,
                total_direct_cost=0,
                fill_count=0,
                blocked_count=0,
            ),
            {"run_id": run_id},
        )

    service._read = read
    return service


def review(comparison, *, decision="watch", reason="  待核对出样本表现  ", revision=0):
    return StrategyReviewSave.model_validate(
        {
            "expected_comparison_hash": comparison.comparison_hash,
            "expected_revision": revision,
            "decision": decision,
            "reason": reason,
        }
    )


def audit_count(db):
    return db.scalar(
        select(func.count())
        .select_from(AuditLog)
        .where(AuditLog.action == "strategy_comparison.review_saved")
    )


def test_review_is_versioned_audited_and_idempotent(database, pair):
    with Session(database) as db:
        service = comparisons(db)
        result = service.compare(*pair)
        assert result.comparable and result.review is None
        assert (
            result.relative_returns is not None and result.relative_returns.mean_excess_return < 0
        )
        payload = review(result)
        saved = service.save(*pair, payload)
        assert saved.revision == 1 and saved.reason == "待核对出样本表现"
        assert service.save(*pair, payload) == saved
        assert audit_count(db) == 1
        with pytest.raises(StrategyComparisonConflict, match="已被更新"):
            service.save(*pair, review(result, decision="reject"))
        updated = service.save(*pair, review(result, decision="adopt", revision=1))
        assert updated.revision == 2 and updated.decision == "adopt"
        assert audit_count(db) == 2


def test_incompatible_comparison_exposes_conditions_and_blocks_review(database, pair):
    with Session(database) as db:
        service = comparisons(db, different="market")
        result = service.compare(*pair)
        assert (
            not result.comparable
            and result.baseline_metrics is None
            and result.relative_returns is None
        )
        assert [item.key for item in result.conditions if not item.matches] == ["market"]
        with pytest.raises(StrategyComparisonConflict, match="条件不一致"):
            service.save(*pair, review(result))
        assert audit_count(db) == 0


def test_review_requires_role_and_exact_evidence(database, pair):
    with Session(database) as db:
        service = comparisons(db)
        result = service.compare(*pair)
        wrong = review(result).model_copy(update={"expected_comparison_hash": DIGEST})
        with pytest.raises(StrategyComparisonConflict, match="已变化"):
            service.save(*pair, wrong)
        read_only = comparisons(db, owner="bob")
        assert not read_only.compare(*pair).can_review
        with pytest.raises(ExecutionForbiddenError):
            read_only.save(*pair, review(result))
        assert audit_count(db) == 0


def test_concurrent_duplicate_has_one_revision_and_one_audit(database, pair):
    with Session(database) as db:
        payload = review(comparisons(db).compare(*pair))
    barrier = Barrier(2)

    def submit():
        with Session(database) as db:
            service = comparisons(db)
            compare = service.compare

            def synchronized(*ids):
                result = compare(*ids)
                barrier.wait(timeout=10)
                return result

            service.compare = synchronized
            return service.save(*pair, payload)

    with ThreadPoolExecutor(2) as pool:
        pending = [pool.submit(submit) for _ in range(2)]
        revisions = [job.result(timeout=15).revision for job in pending]
    with Session(database) as db:
        assert revisions == [1, 1]
        assert audit_count(db) == 1
        assert db.get(StrategyComparisonReview, ("alice", *pair)).revision == 1
