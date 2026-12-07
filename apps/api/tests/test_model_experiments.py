"""使用固定样本验证公开切分和宿主实验登记。"""

import json
from datetime import timedelta
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from wealth_quant import WorkspaceConfig, open_workspace
from wealth_quant.data import DataVersionId
from wealth_quant.datasets import TemporalSplitSpec, build_dataset_split
from wealth_quant.datasets.splitting import TrainingWindowMode
from wealth_quant.modeling import BuiltinLinearTrainer

from app.api.dependencies.data_platform import get_input_configurations
from app.api.v1.auth import get_current_user
from app.api.v1.model_experiments import router
from app.application.input_configuration import InputConfigurationConflictError
from app.application.quant_gateway import QuantGatewayDependencyError
from app.application.source_control_contracts import CatalogNotFoundError
from app.db.session import get_db
from app.domain.model_experiments import TRAINING_LABEL, ModelExperimentPlan
from app.infrastructure.wealth_quant.dependencies import get_quant_gateway
from app.infrastructure.wealth_quant.gateway import WealthQuantGateway
from app.models import AuditLog, ModelExperiment, ProgramRunRecord, User
from app.models.auth import Role
from app.models.input_configuration import InputConfiguration, InputDatasetBinding
from tests.fixed_market_fixtures import FIRST, HASH, KNOWN, LAST, SYMBOLS, WORKSPACE_KEY
from tests.fixed_market_fixtures import fixed_store as fixed_store

pytest_plugins = ["tests.test_program_run_execution"]
PATH = "/api/v1/model-experiments"


@pytest.fixture(scope="module")
def experiment_dataset(fixed_store):
    root, selected, bindings = fixed_store
    gateway = WealthQuantGateway(runtime_root=root)
    source = gateway.describe_input_definitions().source_identity
    versions = {item["data_name"]: DataVersionId(item["version_id"]) for item in bindings}
    with open_workspace(
        WorkspaceConfig(
            root=selected, data_versions=versions, environment={"execution_environment_id": source}
        )
    ) as workspace:
        dataset = workspace.datasets.create(
            "ridge_input",
            symbols=SYMBOLS,
            start=FIRST,
            end=LAST,
            universe="explicit",
            features=("book_to_price",),
            labels=(TRAINING_LABEL,),
            as_of=KNOWN,
        ).select(start=FIRST + timedelta(days=1), end=FIRST + timedelta(days=8))
    return gateway, dataset, bindings, source


@pytest.fixture
def experiment_case(database, experiment_dataset):
    gateway, dataset, bindings, source = experiment_dataset
    identifier = str(uuid4())
    configuration = {
        "name": "ridge_input",
        "dataset_id": str(dataset.dataset_id),
        "dataset_workspace_key": WORKSPACE_KEY,
        "configuration_hash": HASH,
        "snapshot": {
            "input_bindings": bindings,
            "selection": {"labels": [TRAINING_LABEL]},
            "source_identity": source,
            "dataset_as_of": KNOWN.isoformat(),
        },
    }

    class Configurations:
        revoked = False

        def get(self, principal, current, *, include_dataset):
            assert not include_dataset
            if principal.subject != "user:alice" or current != identifier:
                raise CatalogNotFoundError("冻结配置不存在或不可见。")
            if self.revoked:
                raise InputConfigurationConflictError("冻结来源授权已变化。")
            return configuration

    with Session(database) as db:
        db.add(
            InputConfiguration(
                id=identifier,
                owner_subject="user:alice",
                name=configuration["name"],
                configuration_hash=HASH,
                snapshot_json=json.dumps(configuration["snapshot"]),
            )
        )
        db.add(
            InputDatasetBinding(
                configuration_id=identifier,
                run_id=str(uuid4()),
                dataset_id=configuration["dataset_id"],
                workspace_key=WORKSPACE_KEY,
            )
        )
        db.commit()

    def session():
        with Session(database) as db:
            yield db

    configurations = Configurations()
    api = FastAPI()
    api.include_router(router, prefix="/api/v1")
    api.dependency_overrides[get_db] = session
    api.dependency_overrides[get_input_configurations] = lambda: configurations
    api.dependency_overrides[get_quant_gateway] = lambda: gateway

    def actor(owner="alice", role="researcher"):
        api.dependency_overrides[get_current_user] = lambda: User(id=owner, roles=[Role(code=role)])

    plan = {
        "name": "一期收益基线",
        "objective": "核对边界隔离后的模型输入。",
        "dataset": {"configuration_id": identifier, "dataset_id": configuration["dataset_id"]},
        "label": TRAINING_LABEL,
        "algorithm": "ridge",
        "parameters": {"alpha": 1.0, "fit_intercept": True},
        "random_seed": 17,
        "windows": {
            "training_sessions": 2,
            "validation_sessions": 1,
            "test_sessions": 1,
            "purge_sessions": 1,
            "embargo_sessions": 1,
        },
    }
    with TestClient(api) as client:
        yield client, actor, configurations, plan


def test_固定区间与库契约逐项一致且预检不训练(
    experiment_case, experiment_dataset, fixed_store, monkeypatch
):
    client, actor, _, plan = experiment_case
    _, dataset, _, _ = experiment_dataset
    monkeypatch.setattr(
        BuiltinLinearTrainer, "fit", lambda *_args, **_kwargs: pytest.fail("预检不得训练")
    )
    actor()
    response = client.post(PATH + "/preflight", json=plan)
    assert response.status_code == 200, response.json()
    receipt = response.json()["receipt"]
    spec = TemporalSplitSpec(
        split_id="single_development_fold",
        dataset_id=dataset.content_hash,
        protocol_hash=type(dataset.content_hash)(receipt["protocol_hash"]),
        locked_holdout_dataset_reference=type(dataset.content_hash)(
            receipt["holdout_scope_reference"]
        ),
        mode=TrainingWindowMode.EXPANDING,
        initial_training_sessions=2,
        validation_sessions=1,
        step_sessions=7,
        locked_holdout_sessions=1,
        purge_sessions=1,
        embargo_sessions=1,
    )
    sessions = tuple(FIRST + timedelta(days=day) for day in range(1, 8))
    with open_workspace(WorkspaceConfig(root=fixed_store[1])) as workspace:
        restored = workspace.datasets.load(dataset.dataset_id)
        native = build_dataset_split(restored, sessions, spec, label=TRAINING_LABEL)
    fold = native.folds[0]
    assert receipt["split_plan_hash"] == str(native.plan_hash)
    assert receipt["training"]["sample_count"] == len(fold.training_sample_ids) == 4
    assert receipt["validation"]["sample_count"] == len(fold.validation_sample_ids) == 2
    assert receipt["test"]["sample_count"] == native.locked_holdout.sample_count == 2
    assert receipt["holdout_membership_hash"] == str(native.locked_holdout.membership_hash)
    assert receipt["training"]["end"] < receipt["validation"]["start"] < receipt["test"]["start"]
    assert "sample_ids" not in json.dumps(receipt)
    assert client.get(PATH).json()["items"] == []


def test_规格冻结幂等与历史回读不撤销(database, experiment_case):
    client, actor, configurations, plan = experiment_case
    assert client.get(PATH).status_code == 401
    actor()
    choices = client.get(PATH + "/datasets").json()["items"]
    assert len(choices) == 1 and choices[0]["labels"] == [TRAINING_LABEL]
    preview = client.post(PATH + "/preflight", json=plan).json()
    command = {"plan": plan, "expected_snapshot_hash": preview["snapshot_hash"]}
    assert (
        client.post(PATH, json={**command, "plan": {**plan, "random_seed": 18}}).status_code == 409
    )
    submitted = client.post(PATH, json=command)
    assert submitted.status_code == 200, submitted.json()
    saved = submitted.json()
    assert saved["reused"] is False
    assert client.post(PATH, json=command).json() == {**saved, "reused": True}
    detail = PATH + "/" + saved["id"]
    assert client.get(detail).json() == saved
    configurations.revoked = True
    assert client.post(PATH, json=command).status_code == 409
    actor(role="viewer")
    assert client.get(detail).json() == saved
    assert client.post(PATH, json=command).status_code == 403
    assert client.get(PATH + "/datasets").status_code == 403
    actor("bob")
    assert client.get(detail).status_code == 404
    assert client.post(PATH + "/preflight", json=plan).status_code == 404
    with Session(database) as db:
        assert db.scalar(select(func.count()).select_from(ModelExperiment)) == 1
        assert db.scalar(select(func.count()).select_from(ProgramRunRecord)) == 0
        assert db.scalar(select(func.count()).select_from(AuditLog)) == 1
        db.get(ModelExperiment, saved["id"]).name = "被篡改的名称"
        db.commit()
    actor()
    assert client.get(detail).status_code == 409


@pytest.mark.parametrize(
    ("updates", "status"),
    [
        ({"algorithm": "unapproved"}, 422),
        ({"label": "forward_adjusted_return_5d"}, 422),
        ({"parameters": {"alpha": 0, "fit_intercept": True}}, 422),
        ({"windows": {"training_sessions": 31}}, 422),
        ({"windows": {"training_sessions": 5, "purge_sessions": 0, "embargo_sessions": 0}}, 422),
        ({"dataset": {"dataset_id": "sha256:" + "e" * 64}}, 409),
    ],
)
def test_拒绝超出准入范围的规格(experiment_case, updates, status):
    client, actor, _, plan = experiment_case
    actor()
    for name, value in updates.items():
        plan[name] = {**plan[name], **value} if isinstance(value, dict) else value
    response = client.post(PATH + "/preflight", json=plan)
    assert response.status_code == status, response.json()


def test_公共依赖不可用时不登记(experiment_case, experiment_dataset, monkeypatch):
    client, actor, _, plan = experiment_case
    gateway, *_ = experiment_dataset

    def unavailable(_plan: ModelExperimentPlan, *, workspace_key: str):
        raise QuantGatewayDependencyError("内置模型或时间切分公共契约不可用。")

    monkeypatch.setattr(gateway, "describe_model_experiment", unavailable)
    actor()
    assert client.post(PATH + "/preflight", json=plan).status_code == 503
    assert client.get(PATH).json()["items"] == []


def test_基线运行只读并按本人授权索引(experiment_case, monkeypatch, tmp_path):
    from app.core.config import get_settings

    client, actor, _, plan = experiment_case
    settings = get_settings()
    monkeypatch.setattr(settings, "program_run_dispatch_enabled", True)
    monkeypatch.setattr(settings, "program_run_result_root", tmp_path)
    actor()
    preview = client.post(PATH + "/preflight", json=plan).json()
    saved = client.post(
        PATH, json={"plan": plan, "expected_snapshot_hash": preview["snapshot_hash"]}
    ).json()
    route = PATH + "/" + saved["id"] + "/runs"
    assert client.get(route).json()["items"] == []
    assert client.post(
        route, json={"expected_snapshot_hash": saved["snapshot_hash"]}
    ).status_code == 405
    assert client.get(route).json()["items"] == []
    actor("bob")
    assert client.get(route).status_code == 404


def test_拟合与预测样本隔离且保存结果可供原Runner消费(
    experiment_case, experiment_dataset, fixed_store, monkeypatch, tmp_path
):
    from hashlib import sha256

    import wealth_quant.modeling as modeling
    from wealth_quant.artifacts import ArtifactRef, LocalArtifactStore
    from wealth_quant.strategy import Context, Decision, Policy, Runner, hold

    from app.domain.model_baseline import (
        BaselineReceipt,
        ModelBaselineInput,
        validate_baseline_result,
    )
    from app.infrastructure.wealth_quant.model_baseline import restore_native

    client, actor, _, plan = experiment_case
    gateway, _, _, _ = experiment_dataset
    actor()
    response = client.post(PATH + "/preflight", json=plan)
    assert response.status_code == 200, response.json()
    preview = response.json()
    inputs = ModelBaselineInput(
        experiment_id=uuid4(), experiment=preview, workspace_key=WORKSPACE_KEY
    )
    fit, predict = modeling.fit_model, modeling.predict
    observed = {}

    def observed_fit(data, spec):
        observed["training"] = {s.sample_date for s in data.samples(label=spec.label_field)}
        return fit(data, spec)

    def observed_predict(model, data):
        assert not data.label_names
        observed["prediction"] = {s.sample_date for s in data.samples()}
        return predict(model, data)

    monkeypatch.setattr(modeling, "fit_model", observed_fit)
    monkeypatch.setattr(modeling, "predict", observed_predict)
    selected = fixed_store[1]
    source = {p: sha256(p.read_bytes()).hexdigest() for p in selected.rglob("*") if p.is_file()}
    result = dict(gateway.run_model_baseline(inputs, scratch=tmp_path))
    validate_baseline_result(result, inputs)
    assert observed == {
        "training": {FIRST + timedelta(days=1), FIRST + timedelta(days=2)},
        "prediction": {FIRST + timedelta(days=5)},
    }
    assert {
        p: sha256(p.read_bytes()).hexdigest() for p in selected.rglob("*") if p.is_file()
    } == source
    assert gateway.run_model_baseline(inputs, scratch=tmp_path) == result
    directory = tmp_path / "run-store"
    ref = gateway.save_model_baseline(result, store_root=directory, created_at=KNOWN, metadata={})
    assert gateway.read_model_baseline(ref, store_root=directory) == result
    receipt = BaselineReceipt.model_validate(result["receipt"])
    model, prediction = restore_native(receipt, result["model"], result["predictions"])
    assert prediction.model_hash == model.model_hash
    assert receipt.training_count == 4 and receipt.prediction_count == 2

    def decide(context: Context) -> Decision:
        assert context.predictions["baseline"] == prediction
        return hold(reason="已消费固定基线预测")

    with open_workspace(WorkspaceConfig(root=selected)) as workspace:
        data = workspace.datasets.load(preview["receipt"]["dataset_id"])
        with Runner(Policy()) as runner:
            output = runner.run(decide, data=data, predictions={"baseline": prediction}, time=KNOWN)
    assert output.status == "succeeded"
    assert output.signals[0].decision.reason == "已消费固定基线预测"

    path = directory / receipt.prediction_reference.locator.removeprefix("file:")
    assert (
        LocalArtifactStore(directory).read_json(
            ArtifactRef.from_dict(receipt.prediction_reference.model_dump())
        )
        == result["predictions"]
    )
    path.write_bytes(b"{}")
    from app.application.quant_gateway import QuantGatewayArtifactError

    with pytest.raises(QuantGatewayArtifactError):
        gateway.read_model_baseline(ref, store_root=directory)


def test_从原生基线独立验证且锁定测试不进入统计(
    experiment_case,
    experiment_dataset,
    tmp_path,
    monkeypatch,
):
    from datetime import date

    from wealth_quant.data.quality.statistics import rank_correlation

    from app.application.quant_gateway import QuantGatewayArtifactError
    from app.domain.model_baseline import ModelBaselineInput
    from app.domain.model_validation import ModelValidationInput, validate_model_validation_result
    from app.infrastructure.wealth_quant import model_validation

    client, actor, _, plan = experiment_case
    gateway, _, _, _ = experiment_dataset
    actor()
    preflight = client.post(PATH + "/preflight", json=plan)
    assert preflight.status_code == 200
    baseline = ModelBaselineInput(
        experiment_id=uuid4(), experiment=preflight.json(), workspace_key=WORKSPACE_KEY
    )
    output = gateway.run_model_baseline(baseline, scratch=tmp_path)
    store = tmp_path / "baseline-store"
    ref = gateway.save_model_baseline(output, store_root=store, created_at=KNOWN, metadata={})
    inputs = ModelValidationInput(
        baseline_run_id=uuid4(), baseline_reference=ref, baseline=baseline
    )
    original = model_validation._session_metrics
    observations = []

    def verify_development_scope(table, samples):
        pairs = {sample.sample_id: sample for sample in samples}
        assert set(pairs) == {prediction.sample_id for prediction in table.rows}
        assert {sample.sample_date for sample in samples} == {date(2026, 9, 6)}
        observations.append(
            rank_correlation(
                [pairs[row.sample_id].label_value for row in table.rows],
                [row.value for row in table.rows],
            )
        )
        return original(table, samples)

    monkeypatch.setattr(model_validation, "_session_metrics", verify_development_scope)
    report = gateway.run_model_validation(inputs, source_store=store, scratch=tmp_path)
    validate_model_validation_result(report, inputs)
    assert report["reliability_status"] == "insufficient_evidence"
    assert report["locked_test"] == {"start": "2026-09-08", "end": "2026-09-08", "sample_count": 2}
    assert report["session_metrics"] == [
        {
            "session": "2026-09-06",
            "paired_rows": 2,
            "rank_ic": observations[0],
            "unavailable_reason": None,
        }
    ]
    assert "sample_id" not in json.dumps(report)
    validation_store = tmp_path / "validation-store"
    saved = gateway.save_model_validation(
        report,
        store_root=validation_store,
        created_at=KNOWN,
        metadata={},
    )
    assert gateway.read_model_validation(saved, store_root=validation_store) == report
    prediction = output["receipt"]["prediction_reference"]
    child = store / prediction["locator"].removeprefix("file:")
    child.unlink()
    with pytest.raises(QuantGatewayArtifactError):
        gateway.run_model_validation(inputs, source_store=store, scratch=tmp_path)


def test_同值与一条配对明确缺统计而非零():
    from types import SimpleNamespace

    from app.infrastructure.wealth_quant.model_validation import _session_metrics

    def actual(index, label):
        return SimpleNamespace(
            sample_id=str(index), sample_date=FIRST, entity_id=str(index), label_value=label
        )

    def prediction(index, value):
        return SimpleNamespace(
            sample_id=str(index), sample_date=FIRST, entity_id=str(index), value=value
        )

    (one,) = _session_metrics(SimpleNamespace(rows=(prediction(1, 0.5),)), (actual(1, -1.0),))
    assert one.rank_ic is None and one.unavailable_reason == "insufficient_pairs"
    (constant,) = _session_metrics(
        SimpleNamespace(rows=(prediction(1, 0.5), prediction(2, 0.5))),
        (actual(1, -1.0), actual(2, 1.0)),
    )
    assert constant.rank_ic is None and constant.unavailable_reason == "constant_values"


def test_分层任务复用基线训练且综合复核验真同一验证截面(
    experiment_case, experiment_dataset, fixed_store, tmp_path,
):
    from wealth_quant.modeling import validate_prediction_baseline

    from app.application.quant_gateway import QuantGatewayInputError
    from app.domain.model_baseline import ModelBaselineInput, validate_baseline_result
    from app.infrastructure.wealth_quant.prediction_research import review

    client, actor, _, plan = experiment_case
    gateway, *_ = experiment_dataset
    actor()
    label = "forward_maximum_drawdown_5d"
    definitions = gateway.describe_input_definitions()
    assert any(item.kind == "labels" and item.name == label for item in definitions.items)
    _, selected, bindings = fixed_store
    with open_workspace(WorkspaceConfig(
        root=selected,
        data_versions={item["data_name"]: DataVersionId(item["version_id"]) for item in bindings},
    )) as workspace:
        downside = workspace.datasets.create(
            "stock_downside", symbols=SYMBOLS, start=FIRST, end=LAST, universe="explicit",
            features=("book_to_price",), labels=(label,), as_of=KNOWN,
        )
        validate_prediction_baseline("opportunity.downside", downside, label)

    plan["prediction_task_id"] = "security.stock.return"
    results = []
    for alpha in (1.0, 2.0):
        payload = {**plan, "parameters": {"alpha": alpha, "fit_intercept": True}}
        response = client.post(PATH + "/preflight", json=payload)
        assert response.status_code == 200, response.json()
        frozen = ModelBaselineInput(
            experiment_id=uuid4(), experiment=response.json(), workspace_key=WORKSPACE_KEY,
        )
        result = dict(gateway.run_model_baseline(frozen, scratch=tmp_path))
        validate_baseline_result(result, frozen)
        assert result["model"]["spec"]["model_id"] == "security.stock.return"
        results.append((frozen, result))

    review_date = FIRST + timedelta(days=5)
    review_options = {"sample_date": review_date, "round_trip_cost_bps": 10, "max_positions": 2}
    summary = review(results, **review_options)
    assert summary["horizon"] == 1
    assert len(summary["rows"]) == len(SYMBOLS)
    assert len(summary["prediction_hashes"]) == 2
    assert all(row["net_return"] == pytest.approx(row["gross_return"] - 0.001)
               for row in summary["rows"])
    with pytest.raises(QuantGatewayInputError, match="不同模型"):
        review((results[0], results[0]), **review_options)
    mismatch = client.post(
        PATH + "/preflight", json={**plan, "prediction_task_id": "opportunity.downside"}
    )
    assert mismatch.status_code == 422
