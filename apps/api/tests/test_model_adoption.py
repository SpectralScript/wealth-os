"""验证模型决定状态、策略绑定和旧申请的摘要兼容。"""

import json
from pathlib import Path
from uuid import UUID, uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.auth import get_current_user
from app.api.v1.strategy_versions import router
from app.application.model_adoptions import ModelAdoptions
from app.application.source_control_contracts import CatalogPrincipal
from app.application.strategy_applications import StrategyApplications
from app.application.strategy_versions import StrategyVersions
from app.db.session import get_db
from app.domain.execution_identity import canonical
from app.domain.model_adoption import StrategyModelBinding
from app.domain.strategy_applications import StrategyExecutionPlan
from app.domain.strategy_runs import StrategyRunInput
from app.models import AuditLog, StrategyModelDecision, User
from app.models.auth import Role
from tests.test_strategy_applications import DATASET

pytest_plugins = ["tests.test_strategy_applications", "tests.test_program_run_execution"]
DOCS = Path(__file__).resolve().parents[3] / "docs/project/evidence"


def test_策略版本保存人工决定并按显式目标回滚(database, application_case, monkeypatch):
    _, _, packages, gateway, configs, plan = application_case
    native = json.loads((DOCS / "os-p05-s02/native/receipt.json").read_text())
    comparison_id = uuid4()
    source = json.loads((DOCS / "os-p05-s04/matched.json").read_text())
    app = FastAPI()
    app.include_router(router, prefix="/api/v1")

    def session():
        with Session(database) as db:
            yield db

    def actor(owner="alice", role="researcher"):
        app.dependency_overrides[get_current_user] = lambda: User(id=owner, roles=[Role(code=role)])

    def bound(service, identifier, side, adoption_id):
        assert identifier == comparison_id
        report = source[side]["report"]
        return StrategyModelBinding.model_validate(
            {
                "decision_id": adoption_id,
                "adoption_id": adoption_id,
                "comparison_id": identifier,
                "side": side,
                "validation_run_id": source[side]["validation_run_id"],
                "validation_artifact_hash": source[side]["validation_artifact_hash"],
                "baseline_run_id": report["baseline_run_id"],
                "baseline_reference": native["reference"],
                "source_identity": configs.identity,
                "source_dataset_id": DATASET,
                "model_hash": report["model_hash"],
                "prediction_hash": report["prediction_hash"],
                "reliability_status": report["reliability_status"],
            }
        )

    monkeypatch.setattr(ModelAdoptions, "_from_comparison", bound)
    monkeypatch.setattr(ModelAdoptions, "_verify_historical_binding", lambda *_: None)
    monkeypatch.setattr(
        "app.application.model_adoptions.require_model_binding_access", lambda *_: None
    )
    app.dependency_overrides[get_db] = session
    route = f"/api/v1/strategy-versions/{plan['strategy_version_id']}/model-decisions"
    plan_model = StrategyExecutionPlan.model_validate(plan)

    def preview():
        with Session(database) as db:
            principal = CatalogPrincipal("user:alice", frozenset({"researcher"}))
            versions = StrategyVersions(db, packages, owner="alice", roles=principal.roles)
            return StrategyApplications(db, versions, configs, gateway, principal).preflight(
                plan_model
            )

    def request(revision, action, **fields):
        return client.post(
            route,
            json={
                "action": action,
                "expected_revision": revision,
                "reason": "固定研究决定",
                **fields,
            },
        )

    legacy = preview()
    assert "model_binding" not in legacy.snapshot.model_dump(mode="json")
    with TestClient(app) as client:
        actor()
        assert client.get(route).json()["current"] is None
        assert request(0, "adopt").status_code == 422
        response = request(0, "adopt", comparison_id=str(comparison_id), side="baseline")
        assert response.status_code == 201, response.json()
        original = response.json()
        first = preview()
        assert first.snapshot.model_binding.decision_id == UUID(original["id"])
        assert first.snapshot_hash != legacy.snapshot_hash
        snapshot = StrategyRunInput.model_validate(
            {
                **first.model_dump(mode="json"),
                "application_id": str(uuid4()),
            }
        )
        assert StrategyRunInput.from_json(canonical(snapshot.model_dump(mode="json"))) == snapshot

        assert request(0, "pause").status_code == 409
        candidate_response = request(1, "adopt", comparison_id=str(comparison_id), side="candidate")
        assert candidate_response.status_code == 201, candidate_response.json()
        candidate = candidate_response.json()
        assert request(2, "pause").json()["status"] == "paused"
        assert request(3, "retire").json()["status"] == "retired"
        assert request(4, "rollback", target_adoption_id=candidate["id"]).status_code == 409
        assert request(4, "rollback", target_adoption_id=str(uuid4())).status_code == 404
        rollback = request(4, "rollback", target_adoption_id=original["id"]).json()
        assert rollback["binding"]["model_hash"] == original["binding"]["model_hash"]
        assert rollback["binding"]["prediction_hash"] == original["binding"]["prediction_hash"]
        assert rollback["binding"]["adoption_id"] == original["id"]
        assert rollback["binding"]["decision_id"] != original["id"]
        assert preview().snapshot_hash != first.snapshot_hash
        assert client.get(route).json()["items"][-1] == original
        assert len(client.get(route + "?before=3").json()["items"]) == 2

        actor(role="viewer")
        assert client.get(route).status_code == 200
        assert request(5, "pause").status_code == 403
        actor("bob")
        assert client.get(route).status_code == 404
        assert request(5, "pause").status_code == 404

    with Session(database) as db:
        assert len(list(db.scalars(select(StrategyModelDecision)))) == 5
        audit = list(
            db.scalars(select(AuditLog).where(AuditLog.entity_type == "StrategyModelDecision"))
        )
        assert len(audit) == 5
