"""不启动 HTTP 或数据库的宿主执行规格测试。"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from app.application.program_runs import ExecutionForbiddenError, submit_execution
from app.domain.program_run import IdempotencyConflictError
from app.domain.risk_execution import (
    ExecutionSubmission,
    canonical,
    content_hash,
    freeze_risk_input,
)


class MemoryRepository:
    def __init__(self):
        self.records = {}
        self.commits = 0

    def by_key(self, owner, key):
        return self.records.get((owner, key))

    def owned(self, owner, run_id):
        return next(
            (r for (o, _), r in self.records.items() if o == owner and r.run.run_id == run_id), None
        )

    def insert(self, record):
        self.records[(record.run.owner_ref, record.run.idempotency_key)] = record
        return record

    def commit(self):
        self.commits += 1


class Catalog:
    def __init__(self):
        self.calls = 0

    def resolve(self, profile_id):
        self.calls += 1
        return canonical({"profile_id": profile_id, "adapter_hash": "a" * 64})


def test_use_case_freezes_once_and_replays_without_reinterpreting_environment() -> None:
    repo, catalog = MemoryRepository(), Catalog()
    source = {"A": {"A": 0.0004}}
    command = ExecutionSubmission(
        freeze_risk_input(source, {"A": 1}, 252), "sha256:" + "b" * 64, "fixed"
    )
    args = dict(
        owner="alice",
        active=True,
        command=command,
        now=datetime(2026, 9, 21, tzinfo=UTC),
        queue="research",
    )
    first, reused = submit_execution(repo, catalog, **args)
    assert not reused and repo.commits == 1
    source["A"]["A"] = 100
    second, reused = submit_execution(repo, catalog, **args)
    assert reused and first is second and catalog.calls == 1 and repo.commits == 1
    assert first.run.input_snapshots[0].owner == "wealth-os"
    assert first.run.configuration_hash != first.run.environment_hash
    changed = ExecutionSubmission(
        freeze_risk_input(source, {"A": 1}, 252), command.environment_profile_id, "fixed"
    )
    with pytest.raises(IdempotencyConflictError):
        submit_execution(repo, catalog, **{**args, "command": changed})
    with pytest.raises(ExecutionForbiddenError):
        submit_execution(repo, catalog, **{**args, "active": False})


def test_request_order_and_integer_float_notation_do_not_change_identity() -> None:
    left = freeze_risk_input(
        {"A": {"A": 1, "B": 0}, "B": {"A": 0, "B": 1}}, {"A": 0.6, "B": 0.4}, 252
    )
    right = freeze_risk_input(
        {"B": {"B": 1.0, "A": 0.0}, "A": {"B": 0.0, "A": 1.0}}, {"B": 0.4, "A": 0.6}, 252
    )
    assert left == right and content_hash(left) == content_hash(right)


@pytest.mark.parametrize("value", [float("nan"), float("inf"), True])
def test_invalid_numbers_are_rejected_before_snapshot(value) -> None:
    with pytest.raises(ValueError):
        freeze_risk_input({"A": {"A": value}}, {"A": 1.0}, 252)
