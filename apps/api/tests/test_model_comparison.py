"""验证原生开发证据的同口径判定与比较记录。"""

import json
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.auth import get_current_user
from app.api.v1.model_comparisons import router
from app.application.model_comparisons import ModelComparisons
from app.application.program_runs import ExecutionNotFoundError, submit_execution
from app.db.session import get_db
from app.domain.execution_identity import canonical
from app.domain.model_comparison import ModelComparisonSide, compare
from app.domain.model_validation import (
    ModelDevelopmentValidation,
    ModelValidationInput,
    ModelValidationSubmission,
    validate_model_validation_result,
)
from app.infrastructure.program_runs.catalog import FixedEnvironmentCatalog
from app.infrastructure.program_runs.repository import SqlExecutionRepository
from app.infrastructure.program_runs.results import ResultUnavailable
from app.models import AuditLog, ModelComparison, ProgramRunRecord, User
from app.models.auth import Role
from tests.test_program_run_execution import NOW

pytest_plugins = ["tests.test_program_run_execution"]

PATH = "/api/v1/model-comparisons"
EVIDENCE = Path(__file__).resolve().parents[3] / "docs/project/evidence/os-p05-s03"
OTHER_HASH = "sha256:" + "b" * 64


@pytest.fixture
def evidence():
    inputs = ModelValidationInput.from_json(
        canonical(json.loads((EVIDENCE / "final-input.json").read_text()))
    )
    receipt = json.loads((EVIDENCE / "native/receipt.json").read_text())
    ref = receipt["reference"]
    path = EVIDENCE / "native/store" / ref["locator"].removeprefix("file:")
    value = json.loads(path.read_text())
    validate_model_validation_result(value, inputs)
    experiment = inputs.baseline.experiment
    side = ModelComparisonSide(
        validation_run_id=receipt["run_id"],
        validation_artifact_hash=ref["artifact_hash"],
        validation_manifest_hash=ref["manifest_hash"],
        experiment_id=inputs.baseline.experiment_id,
        experiment_name=experiment.plan.name,
        parameters=experiment.plan.parameters,
        random_seed=experiment.plan.random_seed,
        receipt=experiment.receipt,
        report=ModelDevelopmentValidation.model_validate(value),
    )
    return inputs, side


def test_不同规格可比较且固定摘要绑定顺序和两个原件(evidence):
    _, baseline = evidence
    candidate = baseline.model_copy(
        update={
            "validation_run_id": uuid4(),
            "receipt": baseline.receipt.model_copy(update={"model_spec_hash": OTHER_HASH}),
            "parameters": baseline.parameters.model_copy(update={"alpha": 10.0}),
        }
    )
    comparable = compare(baseline, candidate)
    assert comparable.differences == ()
    assert comparable.baseline.cost_evidence == comparable.candidate.cost_evidence == "unavailable"
    assert comparable.comparison_hash == compare(baseline, candidate).comparison_hash
    assert comparable.comparison_hash != compare(candidate, baseline).comparison_hash
    assert (
        comparable.comparison_hash
        != compare(
            baseline, candidate.model_copy(update={"validation_manifest_hash": OTHER_HASH})
        ).comparison_hash
    )
    assert compare(
        baseline, baseline.model_copy(update={"validation_run_id": uuid4()})
    ).differences == ("same_model_spec",)
    missing_stat = candidate.report.session_metrics[0].model_copy(
        update={"rank_ic": None, "unavailable_reason": "constant_values"}
    )
    result = candidate.report.model_copy(update={"session_metrics": (missing_stat,)})
    assert compare(baseline, candidate.model_copy(update={"report": result})).differences == ()


@pytest.mark.parametrize(
    ("field", "reason"),
    [
        ("dataset_snapshot_id", "dataset"),
        ("label_definition_hash", "label_features"),
        ("source_identity", "source"),
        ("calendar_hash", "split"),
        ("holdout_membership_hash", "holdout"),
        ("labeled_validation_dataset_id", "validation_members"),
    ],
)
def test_不同口径明确报出原因(evidence, field, reason):
    _, baseline = evidence
    receipt = baseline.receipt.model_copy(update={"model_spec_hash": OTHER_HASH})
    side = "receipt" if field in type(receipt).model_fields else "report"
    evidence_part = receipt if side == "receipt" else baseline.report
    candidate = baseline.model_copy(update={"validation_run_id": uuid4(), "receipt": receipt})
    candidate = candidate.model_copy(
        update={side: evidence_part.model_copy(update={field: OTHER_HASH})}
    )
    assert compare(baseline, candidate).differences == (reason,)


def test_保存幂等隔离访问且历史不覆盖(database, evidence, monkeypatch):
    inputs, first = evidence
    catalog = FixedEnvironmentCatalog()
    profile = next(item for item in catalog.entries() if item["operation"] == "model.validate")
    sides = {}
    with Session(database) as db:
        repository = SqlExecutionRepository(db)
        for index in range(3):
            run, _ = submit_execution(
                repository,
                catalog,
                owner="alice",
                active=True,
                command=ModelValidationSubmission(
                    canonical(inputs.model_dump(mode="json")),
                    profile["profile_id"],
                    f"test-{index}",
                ),
                now=NOW,
                queue="test",
            )
            side = first.model_copy(update={"validation_run_id": UUID(run.run.run_id)})
            sides[str(side.validation_run_id)] = side
    left, right, alternative = sides
    unavailable = set()

    def load(service, run_id):
        if service.owner != "alice":
            raise ExecutionNotFoundError("未找到开发验证运行。")
        if str(run_id) in unavailable:
            raise ResultUnavailable("结果已失效。")
        return sides[str(run_id)]

    monkeypatch.setattr(ModelComparisons, "_side", load)
    app = FastAPI()
    app.include_router(router, prefix="/api/v1")

    def session():
        with Session(database) as db:
            yield db

    def actor(owner, role):
        app.dependency_overrides[get_current_user] = lambda: User(id=owner, roles=[Role(code=role)])

    app.dependency_overrides[get_db] = session
    pair = {"baseline_validation_id": left, "candidate_validation_id": right}

    with TestClient(app) as client:
        actor("alice", "researcher")
        assert client.get(PATH).json()["items"] == []
        assert (
            client.post(
                PATH + "/preview", json=dict(pair, candidate_validation_id=left)
            ).status_code
            == 422
        )
        preview = client.post(PATH + "/preview", json=pair).json()
        command = dict(pair, expected_comparison_hash=preview["comparison_hash"])
        assert (
            client.post(PATH, json=dict(command, expected_comparison_hash=OTHER_HASH)).status_code
            == 409
        )
        saved = client.post(PATH, json=command).json()
        assert not saved["reused"]
        assert client.post(PATH, json=command).json() == dict(saved, reused=True)
        identifier = saved["id"]
        other = dict(pair, candidate_validation_id=alternative)
        other_preview = client.post(PATH + "/preview", json=other).json()
        assert (
            client.post(
                PATH, json=dict(other, expected_comparison_hash=other_preview["comparison_hash"])
            ).status_code
            == 200
        )
        assert len(client.get(PATH).json()["items"]) == 2
        assert client.get(f"{PATH}/{identifier}").json() == saved

        actor("alice", "viewer")
        assert client.get(f"{PATH}/{identifier}").status_code == 200
        assert client.post(PATH, json=command).status_code == 403
        unavailable.add(right)
        assert client.get(f"{PATH}/{identifier}").status_code == 410
        unavailable.clear()
        assert client.get(f"{PATH}/{identifier}").json() == saved
        actor("bob", "researcher")
        assert client.get(PATH).json()["items"] == []
        assert client.get(f"{PATH}/{identifier}").status_code == 404
        assert client.post(PATH + "/preview", json=pair).status_code == 404

    with Session(database) as db:
        assert len(list(db.scalars(select(ModelComparison)))) == 2
        assert (
            len(
                list(
                    db.scalars(select(AuditLog).where(AuditLog.action == "model_comparison.saved"))
                )
            )
            == 2
        )
        assert len(list(db.scalars(select(ProgramRunRecord)))) == 3
