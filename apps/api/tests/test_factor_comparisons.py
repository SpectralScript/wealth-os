"""固定因子比较的逐项门禁、制品权限与本人视图保存。"""

from copy import deepcopy
from datetime import timedelta
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.api.v1.auth import get_current_user
from app.api.v1.factor_comparisons import router
from app.application.program_runs import ExecutionForbiddenError, submit_execution
from app.core.time import now_china
from app.db.session import get_db
from app.domain.dataset_readiness import freeze_check_input, freeze_policy
from app.domain.factor_comparison import compatibility_differences
from app.domain.factor_execution import FactorEvaluationSubmission, freeze_factor_input
from app.domain.program_run import Lease
from app.infrastructure.program_runs.catalog import FixedEnvironmentCatalog
from app.infrastructure.program_runs.repository import SqlExecutionRepository, encode
from app.infrastructure.program_runs.results import MAX_BYTES, ManagedResults, ResultUnavailable
from app.models import User
from app.models.program_run import ProgramRunRecord
from tests.test_program_run_console import seed

pytest_plugins = ["tests.test_program_run_execution"]
HASH = "sha256:" + "a" * 64
CHANGED = "sha256:" + "b" * 64


def result(factor="book_to_price"):
    return {
        "input": {
            "factor": factor,
            "feature_definition_hash": HASH,
            "dataset_id": HASH,
            "snapshot_id": HASH,
            "standard_inputs": [{"data_name": "daily_prices", "version_id": HASH, "plan_id": HASH}],
            "selection": {
                "universe": "explicit",
                "symbols": ["000001.SZ", "600000.SH"],
                "start": "2026-09-01",
                "end": "2026-09-05",
            },
            "parameters": {"direction": 1, "horizon": 1, "groups": 2},
            "label": "forward_adjusted_return_1d",
            "label_definition_hash": HASH,
            "history_mode": "current_restated",
            "policy_hash": HASH,
            "source_identity": HASH,
        },
        "summary": {
            "ic": 0.0,
            "rank_ic": -0.1,
            "icir": None,
            "rank_icir": None,
            "paired_count": 4,
            "ic_section_count": 2,
            "long_short_return": 0.01,
            "monotonicity": 0.0,
            "group_section_count": 2,
            "monotonicity_section_count": 2,
        },
        "ic_series": [
            {"cross_section": day, "observation_count": 2} for day in ("2026-09-01", "2026-09-02")
        ],
        "group_series": [{"cross_section": "2026-09-01"}],
        "excluded_sections": {},
    }


def test逐项检查收益口径及实际报告覆盖():
    left = result()
    right = result("total_return_1d")
    right["input"]["feature_definition_hash"] = CHANGED
    assert not compatibility_differences(left, right)
    right["input"]["selection"]["symbols"] = ["000001.SZ", "000002.SZ"]
    right["input"]["parameters"] = {"direction": -1, "horizon": 5, "groups": 3}
    right["input"]["policy_hash"] = CHANGED
    right["input"]["standard_inputs"][0]["plan_id"] = CHANGED
    right["ic_series"].pop()
    right["group_series"].clear()
    right["excluded_sections"]["2026-09-02"] = "不可用"
    assert compatibility_differences(left, right) == [
        "证券范围",
        "收益周期",
        "因子方向",
        "分组数",
        "就绪策略",
        "固定标准数据版本或读取计划",
        "IC 的有效截面或观测数",
        "分组收益的有效截面",
        "库报告的排除截面",
    ]


def saved_run(engine, owner, factor):
    catalog = FixedEnvironmentCatalog()
    profile = next(item for item in catalog.entries() if item["operation"] == "factor.evaluate")
    values = result(factor)["input"]
    label = values["label"]
    snapshot = {
        "contract": "wealth-os.input-configuration/v3",
        "selection": {**values["selection"], "features": [factor], "labels": [label]},
        "definitions": [
            {"kind": "features", "name": factor, "definition_hash": HASH},
            {"kind": "labels", "name": label, "definition_hash": HASH},
        ],
        "readiness_policy": freeze_policy(
            "standard",
            {
                "minimum_coverage": 0.95,
                "minimum_eligible_samples_per_year": 1,
                "require_complete_history": False,
            },
        ),
    }
    check = freeze_check_input("configuration", HASH, snapshot, HASH, "b" * 64)
    command = FactorEvaluationSubmission(
        freeze_factor_input(check, snapshot_id=HASH, factor=factor, horizon=1, direction=1),
        profile["profile_id"],
        factor,
    )
    now = now_china()
    with Session(engine) as db:
        record, _ = submit_execution(
            SqlExecutionRepository(db),
            catalog,
            owner=owner,
            active=True,
            command=command,
            queue="research",
            now=now,
        )
        running = record.run.claim_current_attempt(
            lease=Lease("test-worker", "a" * 64, now, now + timedelta(minutes=1), now),
            occurred_at=now,
            expected_version=record.run.lock_version,
        )
        run = running.succeed(occurred_at=now, expected_version=running.lock_version)
        row = db.get(ProgramRunRecord, run.run_id)
        row.snapshot = encode(run)
        row.status = run.status.value
        row.lock_version = run.lock_version
        row.result_reference = {"artifact_hash": HASH, "manifest_hash": HASH}
        db.commit()
        return run.run_id


def test保存回读只改本人视图与制品绑定(database, monkeypatch):
    left = saved_run(database, "alice", "book_to_price")
    right = saved_run(database, "alice", "total_return_1d")
    foreign = saved_run(database, "bob", "book_to_price")
    queued = seed(database, "queued").run.run_id
    values = {left: result(), right: result("total_return_1d"), foreign: result()}
    reads = []

    def read(_self, record, *, max_bytes):
        assert max_bytes == MAX_BYTES
        reads.append(record.run.run_id)
        if record.run.run_id not in values:
            raise ResultUnavailable("制品缺失")
        return deepcopy(values[record.run.run_id])

    revoked = set()

    def authorize(_db, record):
        if record.run.run_id in revoked:
            raise ExecutionForbiddenError("冻结来源授权已变化。")

    monkeypatch.setattr(ManagedResults, "read", read)
    monkeypatch.setattr("app.application.factor_comparison.require_factor_access", authorize)

    def get_client(owner):
        app = FastAPI()
        app.include_router(router)

        def session():
            with Session(database) as db:
                yield db

        app.dependency_overrides[get_db] = session
        if owner:
            app.dependency_overrides[get_current_user] = lambda: User(id=owner, is_active=True)
        return TestClient(app)

    pair = {"left": left, "right": right}
    other_pair = {"left": left, "right": foreign}
    settings = {
        "metric_group": "returns",
        "available_only": True,
        "judgment": "shortlist_left",
        "note": "固定样本中继续跟踪左侧",
        "left_manifest_hash": HASH,
        "right_manifest_hash": HASH,
    }
    with get_client(None) as anonymous:
        assert anonymous.get("/factor-comparisons/views").status_code == 401
    with get_client("alice") as client:
        assert (
            client.get("/factor-comparisons", params={"left": left, "right": left}).status_code
            == 409
        )
        assert (
            client.get("/factor-comparisons", params={"left": queued, "right": left}).status_code
            == 404
        )
        assert (
            client.get(
                "/factor-comparisons", params={"left": str(uuid4()), "right": right}
            ).status_code
            == 404
        )
        assert client.get("/factor-comparisons", params=other_pair).status_code == 404
        assert foreign not in reads
        comparison = client.get("/factor-comparisons", params=pair)
        assert comparison.status_code == 200, comparison.text
        assert comparison.json()["left_metrics"] == values[left]["summary"]
        assert comparison.json()["saved_view"] is None
        assert (
            client.put(
                "/factor-comparisons/view", params=pair, json={**settings, "metrics": {}}
            ).status_code
            == 422
        )
        assert (
            client.put(
                "/factor-comparisons/view",
                params=pair,
                json={**settings, "left_manifest_hash": CHANGED},
            ).status_code
            == 409
        )
        assert client.put("/factor-comparisons/view", params=pair, json=settings).status_code == 200
        updated = {**settings, "metric_group": "predictive", "note": "浏览更新"}
        assert client.put("/factor-comparisons/view", params=pair, json=updated).status_code == 200
        restored = client.get("/factor-comparisons", params=pair).json()
        assert restored["left_metrics"] == values[left]["summary"]
        assert restored["saved_view"]["note"] == "浏览更新"
        assert client.get("/factor-comparisons/views").json() == [restored["saved_view"]]

        values[right]["input"]["parameters"]["direction"] = -1
        mismatch = client.get("/factor-comparisons", params=pair).json()
        assert mismatch["differences"] == ["因子方向"]
        assert mismatch["left_metrics"] is None and mismatch["saved_view"] is None
        assert client.put("/factor-comparisons/view", params=pair, json=settings).status_code == 409
        values[right]["input"]["parameters"]["direction"] = 1
        with Session(database) as db, db.begin():
            db.get(ProgramRunRecord, right).result_reference = {
                "artifact_hash": CHANGED,
                "manifest_hash": CHANGED,
            }
        stale = client.get("/factor-comparisons", params=pair).json()
        assert stale["saved_view_stale"] and stale["saved_view"] is None
        revoked.add(right)
        assert client.get("/factor-comparisons", params=pair).status_code == 403
        assert client.put("/factor-comparisons/view", params=pair, json=settings).status_code == 403
    with get_client("bob") as client:
        assert client.get("/factor-comparisons/views").json() == []
        assert client.get("/factor-comparisons", params=pair).status_code == 404
        assert client.put("/factor-comparisons/view", params=pair, json=settings).status_code == 404
