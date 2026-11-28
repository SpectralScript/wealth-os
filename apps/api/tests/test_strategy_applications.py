"""固定策略申请通过实际安装和存储验证，并隔离来源读写的失败边界。"""

from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.dependencies.data_platform import get_input_configurations
from app.api.v1.auth import get_current_user
from app.api.v1.strategy_applications import router
from app.application.input_configuration import InputConfigurationConflictError
from app.application.source_control_contracts import CatalogNotFoundError, CatalogPrincipal
from app.application.strategy_applications import StrategyApplications
from app.application.strategy_versions import StrategyVersionConflict, StrategyVersions
from app.core.config import get_settings
from app.db.session import get_db
from app.domain.strategy_applications import PortfolioInput
from app.infrastructure.strategy_packages import StrategyPackages
from app.infrastructure.wealth_quant.dependencies import get_quant_gateway
from app.infrastructure.wealth_quant.gateway import WealthQuantGateway
from app.models import AuditLog, User
from app.models.auth import Role
from app.models.input_configuration import InputConfiguration, InputDatasetBinding
from app.models.program_run import ProgramRunRecord
from app.models.strategy_application import StrategyExecutionApplication

pytest_plugins = ["tests.test_program_run_execution"]
FIXTURE = Path(__file__).parent / "fixtures/wealth_os/strategy_package"
AT = "2026-09-04T14:00:00Z"
TIME = "2026-09-05T12:00:00Z"
DATASET = "sha256:" + "a" * 64
VERSION = "sha256:" + "b" * 64
SNAPSHOT = "sha256:" + "c" * 64
CONFIGURATION_HASH = "sha256:" + "d" * 64
KEY = "e" * 64


class Gateway(WealthQuantGateway):
    def __init__(self):
        super().__init__()
        self.metadata = {}
        self.reads = 0

    def read_dataset(self, dataset_id, *, workspace_key, include_rows=True):
        self.reads += 1
        assert workspace_key == KEY and dataset_id == self.metadata["dataset_id"]
        assert include_rows is False
        return self.metadata


class Configurations:
    def __init__(self, identifier, identity):
        self.identifier = identifier
        self.identity = identity
        self.revoked = False
        self.drifted = False
        self.reference_id = str(uuid4())

    def get(self, principal, identifier, *, include_dataset=True, historical_values=False):
        assert include_dataset is False
        if principal.subject != "user:alice" or identifier != self.identifier:
            raise CatalogNotFoundError("冻结配置不存在或不可见。")
        if self.revoked:
            raise InputConfigurationConflictError("冻结来源授权已变化。")
        if self.drifted and not historical_values:
            raise InputConfigurationConflictError("源码环境已漂移。")
        return {
            "name": "verified_prices",
            "dataset_id": DATASET,
            "dataset_workspace_key": KEY,
            "configuration_hash": CONFIGURATION_HASH,
            "snapshot": {
                "dataset_as_of": AT,
                "source_identity": self.identity,
                "missing_inputs": [],
                "input_bindings": [
                    {
                        "reference_id": self.reference_id,
                        "data_name": "daily_prices",
                        "version_id": VERSION,
                    }
                ],
            },
        }


@pytest.fixture
def application_case(database, tmp_path, monkeypatch):
    gateway = Gateway()
    packages = StrategyPackages(tmp_path.resolve() / "packages")
    receipt = packages.install(gateway, FIXTURE / "manifest.json", FIXTURE / "strategy.py")
    identifier = str(uuid4())
    gateway.metadata.update(
        dataset_id=DATASET,
        input_hash=DATASET,
        snapshot_id=SNAPSHOT,
        name="verified_prices",
        as_of=AT,
        start="2026-09-02",
        end="2026-09-05",
        source_versions=[VERSION],
        replayable=True,
        source_identity=receipt.source_identity,
        manifest_environment_id=receipt.source_identity,
    )
    configs = Configurations(identifier, receipt.source_identity)
    with Session(database) as db:
        versions = StrategyVersions(db, packages, owner="alice", roles=frozenset({"researcher"}))
        version = versions.register(receipt.artifact_id)
        for owner, owner_id in (("alice", identifier), ("bob", str(uuid4()))):
            db.add(
                InputConfiguration(
                    id=owner_id,
                    owner_subject=f"user:{owner}",
                    name="verified_prices",
                    configuration_hash=CONFIGURATION_HASH,
                    snapshot_json="{}",
                )
            )
            db.add(
                InputDatasetBinding(
                    configuration_id=owner_id,
                    run_id=str(uuid4()),
                    dataset_id=DATASET,
                    workspace_key=KEY,
                )
            )
        db.commit()

    def session():
        with Session(database) as db:
            yield db

    app = FastAPI()
    app.include_router(router, prefix="/api/v1")
    app.dependency_overrides[get_db] = session
    app.dependency_overrides[get_input_configurations] = lambda: configs
    app.dependency_overrides[get_quant_gateway] = lambda: gateway
    monkeypatch.setattr(get_settings(), "strategy_package_root", packages.root)

    def actor(owner="alice", role="researcher"):
        app.dependency_overrides[get_current_user] = lambda: User(id=owner, roles=[Role(code=role)])

    return (
        TestClient(app),
        actor,
        packages,
        gateway,
        configs,
        {
            "strategy_version_id": version["id"],
            "strategy_revision": version["revision"],
            "datasets": {"market": {"configuration_id": identifier, "dataset_id": DATASET}},
            "logical_time": TIME,
            "random_seed": 17,
            "parameter_overrides": {"lookback_sessions": 35},
            "portfolio": {
                "as_of": AT,
                "positions": {"600000.SH": "0.0000001"},
                "cash": {"CNY": "100.50"},
                "exposures": {"equity": 0.2},
            },
        },
    )


PATH = "/api/v1/strategy-applications"


def test_fixed_application_roundtrip_and_engine_recheck(database, application_case, monkeypatch):
    client, actor, packages, gateway, configs, plan = application_case
    assert client.get(PATH).status_code == 401
    actor()
    with monkeypatch.context() as blocked:

        def no_load(*args, **kwargs):
            pytest.fail("预检和申请不得导入策略模块")

        blocked.setattr("app.infrastructure.strategy_packages._checked_entry", no_load)
        assert client.get(PATH + "/datasets").json()["items"] == [
            {
                "id": plan["datasets"]["market"]["configuration_id"],
                "name": "verified_prices",
                "dataset_id": DATASET,
            }
        ]
        response = client.post(PATH + "/preflight", json=plan)
        assert response.status_code == 200, response.json()
        preview = response.json()
        assert preview["plan"] == plan
        snapshot = preview["snapshot"]
        assert snapshot["receipt"]["package"]["parameter_defaults"] == {"lookback_sessions": 20}
        assert snapshot["parameters"] == {"lookback_sessions": 35}
        assert snapshot["policy"]["random_seed"] == 17
        assert snapshot["portfolio"]["positions"] == {"600000.SH": "0.0000001"}
        assert snapshot["datasets"]["market"]["dataset_id"] == DATASET
        assert snapshot["dataset_mode"] == "single"
        with Session(database) as db:
            assert db.scalar(select(func.count()).select_from(StrategyExecutionApplication)) == 0
        expected = {"plan": plan, "expected_snapshot_hash": preview["snapshot_hash"]}
        stale = {**expected, "plan": {**plan, "random_seed": 18}}
        assert client.post(PATH, json=stale).status_code == 409
        assert client.get(PATH).json()["items"] == []
        response = client.post(PATH, json=expected)
        assert response.status_code == 200, response.json()
        saved = response.json()
        assert saved["status"] == "submitted" and not saved["reused"]
        assert saved["snapshot"] == snapshot
        assert client.post(PATH, json=expected).json() == {**saved, "reused": True}
        assert client.get(PATH + "/" + saved["id"]).json() == saved
        configs.revoked = True
        assert client.post(PATH, json=expected).status_code == 409
        assert client.get(PATH + "/" + saved["id"]).json() == saved
        with Session(database) as db:
            service = StrategyApplications(
                db,
                StrategyVersions(db, packages, owner="alice", roles=frozenset({"researcher"})),
                configs,
                gateway,
                CatalogPrincipal("user:alice", frozenset({"researcher"})),
            )
            with pytest.raises(InputConfigurationConflictError):
                service.require_current(saved["id"])
            configs.revoked = False
            assert service.require_current(saved["id"]).snapshot_hash == saved["snapshot_hash"]
            assert db.scalar(select(func.count()).select_from(ProgramRunRecord)) == 0
            assert (
                db.scalar(
                    select(func.count()).where(AuditLog.action == "strategy_application.submitted")
                )
                == 1
            )


def test_applications_fail_closed_on_permission_time_data_version_and_package(
    database, application_case
):
    client, actor, packages, gateway, _, plan = application_case
    actor("alice", "viewer")
    assert client.get(PATH + "/datasets").status_code == 403
    assert client.post(PATH + "/preflight", json=plan).status_code == 403
    actor("bob")
    assert client.get(PATH).json()["items"] == []
    assert client.post(PATH + "/preflight", json=plan).status_code == 404
    actor()
    for bad in (
        {"datasets": {}},
        {"logical_time": "2026-09-03T13:00:00Z", "portfolio": None},
        {"logical_time": 1710000000},
        {"logical_time": "2026-09-05T12:00:00"},
        {"random_seed": True},
        {"parameter_overrides": {"lookback_sessions": False}},
        {"parameter_overrides": {"unknown": 5}},
        {"portfolio": {**plan["portfolio"], "as_of": "2026-09-07T00:00:00Z"}},
        {"portfolio": {**plan["portfolio"], "path": "/tmp/other"}},
        {"portfolio": {**plan["portfolio"], "cash": {"not valid currency": "1"}}},
    ):
        r = client.post(PATH + "/preflight", json={**plan, **bad})
        assert r.status_code == 422, r.json()

    gateway.metadata["manifest_environment_id"] = "sha256:" + "0" * 64
    assert client.post(PATH + "/preflight", json=plan).status_code == 409
    gateway.metadata["manifest_environment_id"] = gateway.metadata["source_identity"]
    preview = client.post(PATH + "/preflight", json=plan).json()
    with Session(database) as db:
        versions = StrategyVersions(db, packages, owner="alice", roles=frozenset({"researcher"}))
        versions.set_enabled(plan["strategy_version_id"], enabled=False, revision=1)
        with pytest.raises(StrategyVersionConflict, match="已禁用"):
            versions.execution_receipt(plan["strategy_version_id"])
        versions.set_enabled(plan["strategy_version_id"], enabled=True, revision=2)
    response = client.post(
        PATH, json={"plan": plan, "expected_snapshot_hash": preview["snapshot_hash"]}
    )
    assert response.status_code == 409
    assert "修订" in response.json()["detail"]


def test_strategy_context_matches_public_author_contract():
    from wealth_quant.strategy import Policy, PortfolioView

    logical_time = datetime(2026, 9, 5, 12, tzinfo=UTC)
    actual = PortfolioInput.model_validate(
        {"as_of": AT, "positions": {"600000.SH": "10.25"}, "cash": {"CNY": "120.50"}}
    )
    policy, portfolio = WealthQuantGateway().prepare_strategy_context(17, logical_time, actual)
    assert policy.random_seed == Policy(profile="research", random_seed=17).random_seed
    wanted = PortfolioView(
        actual.as_of, {"600000.SH": Decimal("10.25")}, {"CNY": Decimal("120.50")}, {}
    )
    assert portfolio is not None and portfolio.view_hash == str(wanted.view_hash)
    assert portfolio.as_of == wanted.as_of


def test_named_inputs_use_public_dataset_names(database, application_case, monkeypatch):
    from app.domain.strategy_applications import (
        StrategyDatasetSnapshot,
        StrategyExecutionPlan,
        StrategyInputError,
    )

    client, actor, packages, gateway, configs, plan = application_case
    actor()
    single = client.post(PATH + "/preflight", json=plan).json()["snapshot"]["datasets"]["market"]
    datasets = {
        slot: StrategyDatasetSnapshot.model_validate({**single, "name": slot})
        for slot in ("market", "alternate")
    }
    datasets["alternate"] = datasets["alternate"].model_copy(
        update={"configuration_id": uuid4(), "dataset_id": "sha256:" + "f" * 64}
    )
    request = StrategyExecutionPlan.model_validate(
        {
            **plan,
            "datasets": {
                slot: {
                    "configuration_id": binding.configuration_id,
                    "dataset_id": binding.dataset_id,
                }
                for slot, binding in datasets.items()
            },
        }
    )
    with Session(database) as db:
        versions = StrategyVersions(db, packages, owner="alice", roles=frozenset({"researcher"}))
        receipt = versions.execution_receipt(plan["strategy_version_id"])
        manifest = receipt.package.model_copy(update={"dataset_names": list(datasets)})
        monkeypatch.setattr(
            versions,
            "execution_receipt",
            lambda *args, **kwargs: receipt.model_copy(update={"package": manifest}),
        )
        service = StrategyApplications(
            db,
            versions,
            configs,
            gateway,
            CatalogPrincipal("user:alice", frozenset({"researcher"})),
        )
        by_id = {binding.dataset_id: binding for binding in datasets.values()}
        monkeypatch.setattr(
            service, "_bound_dataset", lambda choice, **kwargs: by_id[choice.dataset_id]
        )
        assert service.preflight(request).snapshot.dataset_mode == "named"
        by_id[DATASET] = datasets["market"].model_copy(update={"name": "wrong_name"})
        with pytest.raises(StrategyInputError, match="必须绑定同名"):
            service.preflight(request)
