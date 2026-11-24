"""策略安装、固定登记、加载和停用使用实际 WealthQuant 公共契约。"""

import hashlib
import json
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.v1.auth import get_current_user
from app.api.v1.strategy_versions import router
from app.application.strategy_versions import StrategyVersionConflict, StrategyVersions
from app.core.config import get_settings
from app.db.session import get_db
from app.domain.strategy_versions import StrategyPackageError, StrategyPackageMissing
from app.infrastructure.strategy_packages import StrategyPackages
from app.infrastructure.wealth_quant.gateway import WealthQuantGateway
from app.models import AuditLog
from app.models.auth import Role, User
from app.models.program_run import ProgramRunRecord

pytest_plugins = ["tests.test_program_run_execution"]
FIXTURE = Path(__file__).parent / "fixtures/wealth_os/strategy_package"


@pytest.fixture(scope="module")
def installed(tmp_path_factory):
    root = tmp_path_factory.mktemp("strategy-artifacts").resolve()
    packages = StrategyPackages(root)
    gateway = WealthQuantGateway()
    receipt = packages.install(gateway, FIXTURE / "manifest.json", FIXTURE / "strategy.py")
    return packages, gateway, receipt


def test_fixed_public_entry_and_idempotent_install(installed) -> None:
    from wealth_quant.strategy.identity import StrategyRef

    packages, gateway, receipt = installed
    assert packages.install(gateway, FIXTURE / "manifest.json", FIXTURE / "strategy.py") == receipt
    assert packages.discover() == ({receipt.artifact_id: receipt}, 0)
    assert receipt.package.source_hash == (
        "sha256:" + hashlib.sha256((FIXTURE / "strategy.py").read_bytes()).hexdigest()
    )
    reference = StrategyRef.from_dict(receipt.reference.model_dump())
    assert str(reference.reference_hash) == receipt.reference.reference_hash
    with packages.load(gateway, receipt) as entry:
        assert entry.__name__ == "decide"
        private_source = Path(entry.__code__.co_filename)
        assert private_source.is_file()
    assert not private_source.exists()


def test_install_rejects_wrong_hash_wrong_entry_and_paths(tmp_path, installed) -> None:
    _, gateway, _ = installed
    packages = StrategyPackages(tmp_path.resolve() / "artifacts")
    manifest = tmp_path / "manifest.json"
    package = json.loads((FIXTURE / "manifest.json").read_text())
    package["source_hash"] = "sha256:" + "0" * 64
    manifest.write_text(json.dumps(package))
    with pytest.raises(StrategyPackageError, match="源码摘要"):
        packages.install(gateway, manifest, FIXTURE / "strategy.py")
    package["source_hash"] = json.loads((FIXTURE / "manifest.json").read_text())["source_hash"]
    package["entry"] = "hold"
    manifest.write_text(json.dumps(package))
    with pytest.raises(StrategyPackageError, match="同步入口"):
        packages.install(gateway, manifest, FIXTURE / "strategy.py")
    link = tmp_path / "entry.py"
    link.symlink_to(FIXTURE / "strategy.py")
    with pytest.raises(StrategyPackageError, match="不可读取"):
        packages.install(gateway, manifest, link)
    with pytest.raises(StrategyPackageMissing):
        packages.inspect("../strategy.py")
    assert packages.discover() == ({}, 0)


def test_owned_registration_availability_and_api_without_loading(
    database, installed, tmp_path, monkeypatch
) -> None:
    packages, gateway, receipt = installed
    manifest = tmp_path / "manifest.json"
    variant = receipt.package.model_dump()
    variant["parameter_defaults"] = {"lookback_sessions": 60}
    manifest.write_text(json.dumps(variant))
    isolated = StrategyPackages(tmp_path.resolve() / "artifacts")
    isolated.install(gateway, FIXTURE / "manifest.json", FIXTURE / "strategy.py")
    other = isolated.install(gateway, manifest, FIXTURE / "strategy.py")
    app = FastAPI()
    app.include_router(router, prefix="/api/v1")

    def session():
        with Session(database) as db:
            yield db

    app.dependency_overrides[get_db] = session
    monkeypatch.setattr(get_settings(), "strategy_package_root", isolated.root)
    path = "/api/v1/strategy-versions"
    command = {"artifact_id": receipt.artifact_id}
    with TestClient(app) as client:
        assert client.get(path).status_code == 401
        actor = User(id="alice", roles=[Role(code="researcher")])
        app.dependency_overrides[get_current_user] = lambda: actor
        assert client.get(path, params={"offset": 10**30}).status_code == 422
        with monkeypatch.context() as blocked:

            def reject_import(*args, **kwargs):
                pytest.fail("HTTP 请求不应加载策略模块")

            blocked.setattr("app.infrastructure.strategy_packages._checked_entry", reject_import)
            listing = client.get(path).json()
            assert listing["items"] == []
            assert {item["artifact_id"] for item in listing["packages"]} == {
                receipt.artifact_id,
                other.artifact_id,
            }
            assert client.post(path, json={**command, "path": "/tmp/example.py"}).status_code == 422
            registered = client.post(path, json=command)
            assert registered.status_code == 200, registered.json()
            row = registered.json()
            assert client.post(path, json=command).json() == row
            assert client.post(path, json={"artifact_id": other.artifact_id}).status_code == 409
            assert row["available"] and row["enabled"] and row["revision"] == 1
            version_id = row["id"]
            change = f"{path}/{version_id}/availability"
            actor = User(id="bob", roles=[Role(code="researcher")])
            assert client.get(path).json()["items"] == []
            assert client.put(change, json={"enabled": False, "revision": 1}).status_code == 404
            actor = User(id="alice", roles=[Role(code="viewer")])
            readonly = client.get(path).json()
            assert readonly["packages"] == [] and readonly["items"] == [row]
            assert client.post(path, json=command).status_code == 403
            assert client.put(change, json={"enabled": False, "revision": 1}).status_code == 403
            actor = User(id="alice", roles=[Role(code="researcher")])
            disabled = client.put(change, json={"enabled": False, "revision": 1}).json()
            assert disabled == {**row, "enabled": False, "available": False, "revision": 2}
            assert client.put(change, json={"enabled": True, "revision": 1}).status_code == 409
            with Session(database) as db:
                directory = StrategyVersions(
                    db, isolated, owner="alice", roles=frozenset({"researcher"})
                )
                with (
                    pytest.raises(StrategyVersionConflict, match="已禁用"),
                    directory.resolve(version_id, gateway),
                ):
                    pytest.fail("禁用后不得返回入口")
            assert isolated.root
            source = isolated.root / receipt.artifact_id.removeprefix("sha256:") / "strategy.py"
            source.write_bytes(b"# changed")
            partial = client.get(path).json()
            assert partial["rejected_packages"] == 1 and partial["items"] == [disabled]
            actor = User(id="alice", roles=[Role(code="viewer")])
            readonly = client.get(path).json()
            assert readonly["rejected_packages"] == 0 and readonly["items"] == [disabled]
            assert not readonly["catalog_configured"] and readonly["catalog_issue"] is None
            actor = User(id="alice", roles=[Role(code="researcher")])
            assert client.put(change, json={"enabled": True, "revision": 2}).status_code == 503
            source.write_bytes((FIXTURE / "strategy.py").read_bytes())
            enabled = client.put(change, json={"enabled": True, "revision": 2}).json()
            assert enabled == {**row, "revision": 3}
        with Session(database) as db:
            directory = StrategyVersions(
                db, isolated, owner="alice", roles=frozenset({"researcher"})
            )
            with directory.resolve(version_id, gateway) as entry:
                assert entry.__name__ == "decide"
            assert db.scalar(select(func.count()).select_from(ProgramRunRecord)) == 0
            assert set(db.scalars(select(AuditLog.action))) == {
                "strategy_version.registered",
                "strategy_version.availability_changed",
            }
            assert db.scalar(select(func.count()).select_from(AuditLog)) == 3


def test_source_identity_drift_rejects_before_loading(installed, monkeypatch) -> None:
    packages, gateway, receipt = installed

    def reject_import(*args, **kwargs):
        pytest.fail("环境漂移后不得加载策略模块")

    monkeypatch.setattr("app.infrastructure.strategy_packages._checked_entry", reject_import)
    monkeypatch.setattr(
        "app.infrastructure.strategy_packages.current_source_identity",
        lambda: "sha256:" + "0" * 64,
    )
    with pytest.raises(StrategyPackageError, match="回执不同"), packages.load(gateway, receipt):
        pytest.fail("环境漂移后不得返回入口")
