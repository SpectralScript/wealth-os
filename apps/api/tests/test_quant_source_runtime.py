"""源码身份冻结、漂移拒绝与唯一 Gateway 组合根的 S10 回归。"""

import importlib.util
import io
import json
import platform
import shutil
import sys
from pathlib import Path

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.application.program_runs import ExecutionEnvironmentError
from app.infrastructure.program_runs import catalog, child
from app.infrastructure.program_runs.catalog import FixedEnvironmentCatalog
from app.infrastructure.program_runs.worker import execute_run
from app.infrastructure.wealth_quant.source import (
    execution_identity,
    source_root,
    verify_source_runtime,
)
from app.models.program_run import ProgramRunRecord
from tests.test_program_run_execution import client_for
from tests.test_program_run_worker import Executor, create

ROOT = Path(__file__).resolve().parents[3]
pytest_plugins = ["tests.test_program_run_execution"]


def test_catalog_binds_commit_content_lock_and_host_adapter():
    profile = FixedEnvironmentCatalog().entries()[0]
    assert profile["dependency_mode"] == "source"
    assert profile["scope"] == "source_development"
    assert "wheel_sha256" not in profile
    assert profile["source_commit"] == execution_identity()["git_commit"]
    assert verify_source_runtime(expected=profile["execution_environment_id"])
    assert "app/infrastructure/program_runs/child.py" in profile["code_sha256"]
    assert "app/infrastructure/wealth_quant/source.py" in profile["code_sha256"]
    assert not any(key in profile for key in ("source_root", "credentials", "python_path"))


@pytest.mark.parametrize("field", ["git_commit", "source_tree_sha256", "dependency_lock_sha256"])
def test_changed_source_identity_cannot_resolve_an_old_profile(monkeypatch, field):
    before = FixedEnvironmentCatalog().entries()[0]
    changed = execution_identity()
    changed[field] = "0" * len(changed[field])
    monkeypatch.setattr(catalog, "verify_source_runtime", lambda: changed)
    after = FixedEnvironmentCatalog().entries()[0]
    assert after["profile_id"] != before["profile_id"]
    with pytest.raises(ExecutionEnvironmentError, match="漂移"):
        FixedEnvironmentCatalog().resolve(before["profile_id"])


@pytest.mark.parametrize(
    "field", ["source_commit", "source_tree_sha256", "execution_environment_id", "adapter_hash"]
)
def test_isolated_child_rejects_wrong_identity_before_calculation(monkeypatch, field):
    profile = FixedEnvironmentCatalog().entries()[0]
    profile.update(
        python=platform.python_version(), platform=sys.platform + "-" + platform.machine()
    )
    profile[field] = "invalid"
    monkeypatch.setattr(sys, "argv", ["child.py", str(source_root())])
    monkeypatch.setattr(
        sys, "stdin", io.StringIO(json.dumps({"environment": profile, "input": {}}))
    )
    assert child.run() == {"error": "environment_mismatch"}


def test_worker_does_not_call_executor_when_frozen_source_is_no_longer_admitted(
    database, monkeypatch
):
    run_id = create(database)

    def rejected(*args):
        raise ExecutionEnvironmentError("源码已经变化")

    monkeypatch.setattr(FixedEnvironmentCatalog, "resolve", rejected)
    executor = Executor()
    execute_run(sessionmaker(database), run_id, executor, worker="source-test")
    assert executor.calls == 0
    with Session(database) as db:
        row = db.get(ProgramRunRecord, run_id)
        assert row.status == "FAILED"
        assert row.snapshot["failures"][-1]["code"] == "environment_mismatch"


def test_retry_rejects_source_drift_without_creating_a_new_run(database, monkeypatch):
    run_id = create(database)
    url = "/api/v1/program-runs/" + run_id
    with client_for(database) as client:
        response = client.post(
            url + "/cancel",
            json={"request_id": "source-stop", "reason": "验证源码漂移", "expected_version": 1},
        )
        assert response.status_code == 200
        version = response.json()["run"]["lock_version"]

        def rejected(*args):
            raise ExecutionEnvironmentError("源码已经变化，请重新提交")

        monkeypatch.setattr(FixedEnvironmentCatalog, "resolve", rejected)
        response = client.post(
            url + "/retry",
            json={"expected_version": version},
            headers={"Idempotency-Key": "source-retry"},
        )
        assert response.status_code == 503
    with Session(database) as db:
        assert db.scalar(select(func.count()).select_from(ProgramRunRecord)) == 1


def _guard(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_m6_15_historical_release_does_not_require_live_source_to_be_a6(tmp_path, monkeypatch):
    verifier = _guard("verify_wealth_os_m6_15_migration_closure")
    monkeypatch.setattr(verifier, "QUANT_ROOT", tmp_path)
    (tmp_path / "pyproject.toml").write_text('[project]\nname="wealth-quant"\nversion="0.2.0"\n')
    errors = []
    verifier._validate_release_identity(verifier._load(verifier.AUDIT_PATH), errors)
    assert errors == []


def test_m6_15_still_rejects_changes_to_frozen_a6_source_inventory(tmp_path, monkeypatch):
    verifier = _guard("verify_wealth_os_m6_15_migration_closure")
    data = verifier._load(verifier.SOURCE_BASELINE_PATH)
    data["wealth_quant_package"]["python_source_file_count"] += 1
    frozen = tmp_path / "baseline.json"
    frozen.write_text(json.dumps(data))
    monkeypatch.setattr(verifier, "SOURCE_BASELINE_PATH", frozen)
    monkeypatch.setattr(verifier, "QUANT_ROOT", tmp_path / "absent")
    errors = []
    verifier._validate_dependency_boundary(errors)
    assert any("a6 历史制品的源码清单" in item for item in errors)


@pytest.mark.parametrize("violation", ["constructor", "implementation", "child_identity"])
def test_m6_17_rejects_extra_adapters_or_unbound_child(tmp_path, violation):
    verifier = _guard("verify_wealth_os_m6_17_single_quant_authority")
    destination = tmp_path / "apps/api/app"
    shutil.copytree(
        ROOT / "apps/api/app", destination, ignore=shutil.ignore_patterns("__pycache__")
    )
    document = tmp_path / verifier.DOCUMENT.relative_to(ROOT)
    document.parent.mkdir(parents=True)
    document.write_text(verifier.DOCUMENT.read_text())
    for key, value in list(vars(verifier).items()):
        if isinstance(value, Path) and value.is_relative_to(ROOT):
            setattr(verifier, key, tmp_path / value.relative_to(ROOT))
    if violation == "constructor":
        (destination / "rogue.py").write_text("value = WealthQuantGateway()\n")
    elif violation == "implementation":
        (destination / "rogue.py").write_text("class Rogue(QuantGateway):\n    pass\n")
    else:
        source = verifier.CONTROLLED_CHILD.read_text().replace(
            "expected_environment_id=profile[", "expected_environment_id=None, unused=profile["
        )
        verifier.CONTROLLED_CHILD.write_text(source)
    assert verifier.validate()


@pytest.mark.parametrize(
    "guard,method",
    [
        ("verify_wealth_os_m6_18a_old_orm_consumers", "read_canonical_data"),
        ("verify_wealth_os_m6_18b_source_control_plane", "probe_source"),
    ],
)
def test_retired_data_and_source_guards_reject_silent_reactivation(
    tmp_path, monkeypatch, guard, method
):
    import ast

    verifier = _guard(guard)
    assert verifier.main() == 0
    tree = ast.parse(verifier.GATEWAY_ADAPTER.read_text())
    gateway = next(node for node in tree.body if isinstance(node, ast.ClassDef))
    operation = next(
        node for node in gateway.body if isinstance(node, ast.FunctionDef) and node.name == method
    )
    operation.body = [ast.Return(ast.Constant(None))]
    changed = tmp_path / "gateway.py"
    changed.write_text(ast.unparse(tree))
    monkeypatch.setattr(verifier, "GATEWAY_ADAPTER", changed)
    assert verifier.main() == 1


def test_relay_rejects_source_drift_before_publishing(database, monkeypatch):
    from app.infrastructure.program_runs.worker import relay

    run_id = create(database)

    def rejected(*args):
        raise ExecutionEnvironmentError("源码已变化")

    monkeypatch.setattr(FixedEnvironmentCatalog, "resolve", rejected)
    published = []
    assert relay(sessionmaker(database), lambda *args: published.append(args)) == 0
    assert published == []
    with Session(database) as db:
        row = db.get(ProgramRunRecord, run_id)
        assert row.status == "FAILED"
        assert row.snapshot["failures"][-1]["code"] == "environment_mismatch"
