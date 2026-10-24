"""S05：公共来源链、未知质量、有限影响索引和不改写旧输入的恢复边界。"""

import json
from dataclasses import asdict, replace
from datetime import date
from pathlib import Path
from unittest.mock import Mock

import pytest
from sqlalchemy import func, select

from app.application.fixed_data import FixedDataBrowser, FixedDataCorruptionError
from app.application.input_configuration import InputConfigurationConflictError
from app.application.quant_gateway import QuantGatewayArtifactError, QuantGatewayInputError
from app.application.source_control_contracts import (
    CatalogNotFoundError,
    CatalogPermissionDeniedError,
    CatalogPrincipal,
    CatalogValidationError,
)
from app.infrastructure.wealth_quant.data_preparation import workspace_root
from app.models import AuditLog, Role, User
from app.models.fixed_data import FixedDataAccessReference
from app.models.input_configuration import InputConfiguration
from app.models.program_run import ProgramRunRecord
from app.models.source_control import SourceControlConnection
from tests.test_input_configuration import ADMIN, VIEWER, client, command
from tests.test_input_configuration import configured as configured

pytest_plugins = ["tests.test_data_preparation"]


def test公共血缘投影与直接Python相同且内容回读不修改技术事实(configured, monkeypatch):
    from wealth_quant import WorkspaceConfig, open_workspace
    from wealth_quant.data import DataVersionId
    from wealth_quant.providers.tushare import TushareConfig

    service, ref, sessions, root, gateway = configured
    frozen = service.freeze(ADMIN, command(ref))
    monkeypatch.setattr(TushareConfig, "resolve", Mock(side_effect=AssertionError("不得解析凭证")))
    before = {str(p.relative_to(root)): p.read_bytes() for p in root.rglob("*") if p.is_file()}
    report = service.inspect(ADMIN, frozen["id"])
    source = report["source"]
    with sessions() as db:
        reference = db.get(FixedDataAccessReference, ref)
        selected = workspace_root(root, reference.workspace_key)
        assert db.scalar(select(func.count()).select_from(ProgramRunRecord)) == 1
        assert db.scalar(select(func.count()).select_from(AuditLog)) >= 1
    with open_workspace(WorkspaceConfig(root=selected)) as opened:
        direct = opened.data.describe(DataVersionId(source["version_id"]))
        assert source["history_mode"] == direct.lineage.history_mode.value == "current_restated"
        assert source["verified_rows"] == direct.physical_rows == 6
        for projected, version in zip(source["versions"], direct.lineage.versions, strict=True):
            assert projected["version_id"] == str(version.version_id)
            assert projected["recipe_hash"] == str(version.recipe_hash)
            assert projected["declared_history_mode"] == version.spec.history_mode.value
            assert projected["upstream_versions"] == tuple(
                map(str, version.upstream_versions.values())
            )
            assert projected["source_snapshot_ids"] == tuple(
                map(str, version.source_snapshots.values())
            )
        for projected, source_record in zip(source["sources"], direct.lineage.sources, strict=True):
            assert projected["snapshot_id"] == str(source_record.snapshot_id)
            assert projected["raw_version_id"] == str(source_record.raw_version_id)
            assert projected["retrieved_at"] == source_record.retrieved_at.isoformat()
    assert report["execution_status"] == "blocked"
    assert report["readiness"]["ready"] is None
    assert report["readiness"]["coverage"] is None
    assert report["readiness"]["missing"] is None
    assert report["impact"]["downstream_status"] == "not_admitted"
    assert report["impact"]["producer_run"]["status"] == "SUCCEEDED"
    assert any(
        d["status"] == "not_bound" and d["asset"] == "trading_calendar"
        for d in report["dependencies"]
    )
    assert any(d["status"] == "selected_source_only" for d in report["dependencies"])
    assert before == {
        str(p.relative_to(root)): p.read_bytes() for p in root.rglob("*") if p.is_file()
    }
    assert service.get(ADMIN, frozen["id"])["snapshot"] == frozen["snapshot"]


def test合成complete声明不自动升级为研究就绪(configured):
    from app.infrastructure.wealth_quant.fixed_data_fixture import create_fixed_data_fixture

    service, _, sessions, root, gateway = configured
    versions = create_fixed_data_fixture(root)
    ref = FixedDataBrowser(sessions, gateway, "s05-test").register(
        ADMIN,
        item_code="cn_a_daily_bars",
        version_id=versions["complete"],
        label="合成完整历史契约样本",
    )
    frozen = service.freeze(ADMIN, command(ref, start=date(2026, 10, 1), end=date(2026, 10, 4)))
    result = service.inspect(ADMIN, frozen["id"])
    assert result["source"]["history_mode"] == "complete"
    assert result["source"]["verified_rows"] == 25
    assert result["readiness"]["ready"] is None
    assert result["readiness"]["missing"] is None
    assert result["execution_status"] == "blocked"
    assert result["impact"]["producer_run"] is None


def test本人影响配置分页不会暴露其他主体或修改旧输入(configured):
    service, ref, sessions, _, _ = configured
    first = service.freeze(ADMIN, command(ref))
    second = service.freeze(ADMIN, command(ref, name="other_input", symbols=("000001.SZ",)))
    with sessions() as db, db.begin():
        db.add(
            InputConfiguration(
                id="private-bob-config",
                owner_subject=VIEWER.subject,
                name=first["name"],
                configuration_hash=first["configuration_hash"],
                snapshot_json=json.dumps(first["snapshot"]),
            )
        )
    page = service.inspect(ADMIN, first["id"], limit=1)
    following = service.inspect(ADMIN, first["id"], limit=1, after=page["impact"]["next_cursor"])
    assert page["impact"]["total_configurations"] == 2
    assert {
        page["impact"]["configurations"][0]["id"],
        following["impact"]["configurations"][0]["id"],
    } == {first["id"], second["id"]}
    assert following["impact"]["next_cursor"] is None
    assert "private-bob-config" not in json.dumps(page)
    assert service.get(ADMIN, first["id"])["configuration_hash"] == first["configuration_hash"]


def test恢复走既有Worker准备新授权引用并冻结新配置而不改旧结果(configured, prepared):
    from app.infrastructure.program_runs.worker import execute_run
    from app.infrastructure.wealth_quant.data_preparation_fixture import (
        create_data_preparation_fixture,
    )
    from tests.test_data_preparation import PublicExecutor, submit

    service, ref, sessions, root, gateway = configured
    first = service.freeze(ADMIN, command(ref))
    before = service.inspect(ADMIN, first["id"])
    old_run_id = before["impact"]["producer_run"]["run_id"]
    with sessions() as db:
        old_projection = dict(db.get(ProgramRunRecord, old_run_id).result_projection)
    recovery = submit(prepared, key="inspection-recovery-new", symbols=["000001.SZ"])
    create_data_preparation_fixture(root, recovery.input_json)
    execute_run(
        sessions,
        recovery.run.run_id,
        worker="s05-existing-worker",
        executor=PublicExecutor(gateway),
    )
    with sessions() as db:
        run = db.get(ProgramRunRecord, recovery.run.run_id)
        assert run.status == "SUCCEEDED"
        new_ref = run.result_projection["reference_id"]
        assert new_ref != ref
        assert db.get(ProgramRunRecord, old_run_id).result_projection == old_projection
    second = service.freeze(ADMIN, command(new_ref, name="recovered_input", symbols=("000001.SZ",)))
    assert second["configuration_hash"] != first["configuration_hash"]
    assert second["snapshot"]["version_id"] != first["snapshot"]["version_id"]
    assert service.get(ADMIN, first["id"])["snapshot"] == first["snapshot"]
    assert service.inspect(ADMIN, second["id"])["source"]["verified_rows"] == 3
    assert service.inspect(ADMIN, first["id"])["source"] == before["source"]


def test越权及停用账号在调用公共检查前拒绝(configured, monkeypatch):
    service, ref, sessions, _, gateway = configured
    frozen = service.freeze(ADMIN, command(ref))
    inspect = Mock(side_effect=AssertionError("越权不能进入量化调用"))
    monkeypatch.setattr(gateway, "inspect_data_version", inspect)
    with pytest.raises(CatalogNotFoundError):
        service.inspect(VIEWER, frozen["id"])
    with sessions() as db, db.begin():
        db.get(User, "alice").is_active = False
    with pytest.raises(CatalogPermissionDeniedError):
        service.inspect(ADMIN, frozen["id"])
    inspect.assert_not_called()


def test共享来源不授予准备运行或他人配置访问权(configured):
    service, ref, sessions, _, _ = configured
    first = service.freeze(ADMIN, command(ref))
    researcher = CatalogPrincipal("user:bob", frozenset({"researcher"}))
    with sessions() as db, db.begin():
        db.get(User, "bob").roles = [Role(code="researcher", name="研究员")]
        db.get(FixedDataAccessReference, ref).shared = True
    own = service.freeze(researcher, command(ref))
    report = service.inspect(researcher, own["id"])
    assert report["impact"]["producer_run"] is None
    assert report["impact"]["total_configurations"] == 1
    assert report["impact"]["configurations"][0]["id"] == own["id"]
    assert not report["recovery"]["can_prepare"] and report["recovery"]["can_freeze"]
    with pytest.raises(CatalogNotFoundError):
        service.inspect(researcher, first["id"])
    with sessions() as db, db.begin():
        db.get(User, "bob").roles = [db.scalar(select(Role).where(Role.code == "viewer"))]
    readonly = service.inspect(VIEWER, own["id"])
    assert not readonly["recovery"]["can_prepare"] and not readonly["recovery"]["can_freeze"]
    with sessions() as db, db.begin():
        db.get(FixedDataAccessReference, ref).shared = False
    with pytest.raises(CatalogNotFoundError):
        service.inspect(VIEWER, own["id"])


@pytest.mark.parametrize(
    "changes",
    [
        {"enabled": False},
        {"lock_version": 2},
        {"quota_policy": {"requests": 1}},
        {"compliance_policy": {"usage": "private"}},
    ],
)
def test来源变化与未支持政策阻断检查且不生成新运行(configured, changes):
    service, ref, sessions, _, _ = configured
    frozen = service.freeze(ADMIN, command(ref))
    with sessions() as db, db.begin():
        source = db.get(SourceControlConnection, "fixture-source")
        for name, value in changes.items():
            setattr(source, name, value)
    with pytest.raises(InputConfigurationConflictError):
        service.inspect(ADMIN, frozen["id"])
    with sessions() as db:
        assert db.scalar(select(func.count()).select_from(ProgramRunRecord)) == 1
        assert (
            json.loads(db.get(InputConfiguration, frozen["id"]).snapshot_json) == frozen["snapshot"]
        )


def test检查结果源码身份漂移拒绝接收(configured, monkeypatch):
    service, ref, _, _, gateway = configured
    frozen = service.freeze(ADMIN, command(ref))
    original = gateway.inspect_data_version
    monkeypatch.setattr(
        gateway,
        "inspect_data_version",
        lambda *a, **k: replace(original(*a, **k), source_identity="sha256:" + "0" * 64),
    )
    with pytest.raises(InputConfigurationConflictError):
        service.inspect(ADMIN, frozen["id"])


def test检查期间授权变化拒绝接收(configured, monkeypatch):
    service, ref, sessions, _, gateway = configured
    frozen = service.freeze(ADMIN, command(ref))
    original = gateway.inspect_data_version

    def change(*args, **kwargs):
        result = original(*args, **kwargs)
        with sessions() as db, db.begin():
            db.get(FixedDataAccessReference, ref).version_id = "sha256:" + "0" * 64
        return result

    monkeypatch.setattr(gateway, "inspect_data_version", change)
    with pytest.raises(InputConfigurationConflictError):
        service.inspect(ADMIN, frozen["id"])


@pytest.mark.parametrize("limit", [0, 21, True])
def test影响分页预算不可扩大(configured, limit):
    service, ref, _, _, _ = configured
    frozen = service.freeze(ADMIN, command(ref))
    with pytest.raises(CatalogValidationError):
        service.inspect(ADMIN, frozen["id"], limit=limit)


@pytest.mark.parametrize("failure", ["partition", "upstream", "symlink", "namespace_budget"])
def test真实受管内容缺失或命名空间超限失败关闭(configured, failure):
    service, ref, sessions, root, gateway = configured
    frozen = service.freeze(ADMIN, command(ref))
    with sessions() as db:
        selected = workspace_root(root, db.get(FixedDataAccessReference, ref).workspace_key)
    if failure in {"partition", "upstream"}:
        from wealth_quant import WorkspaceConfig, open_workspace
        from wealth_quant.data import DataVersionId

        with open_workspace(WorkspaceConfig(root=selected)) as opened:
            info = opened.data.describe(DataVersionId(frozen["snapshot"]["version_id"]))
            version = (
                info.version
                if failure == "partition"
                else next(
                    v for v in info.lineage.versions if v.version_id != info.version.version_id
                )
            )
            marker = (
                str(version.partitions[0].blob_id).removeprefix("sha256:")
                if failure == "partition"
                else str(version.version_id).removeprefix("sha256:")
            )
        paths = [p for p in selected.rglob("*") if p.is_file() and marker in str(p)]
        assert paths
        paths[0].unlink()
    elif failure == "symlink":
        (selected / "forbidden-link").symlink_to(root)
    else:
        for number in range(260):
            (selected / f"extra-{number}").touch()
    with pytest.raises((FixedDataCorruptionError, QuantGatewayArtifactError)):
        service.inspect(ADMIN, frozen["id"])
    with pytest.raises(QuantGatewayArtifactError):
        gateway.inspect_data_version(frozen["snapshot"]["version_id"], workspace_key=selected.name)


def testHTTP未知指标与严格有界参数及构建拒绝(configured):
    service, ref, sessions, _, _ = configured
    frozen = service.freeze(ADMIN, command(ref))
    path = f"/api/v1/data/input-configurations/{frozen['id']}/inspection"
    with client(service) as http:
        response = http.get(path)
        assert response.status_code == 200, response.text
        report = response.json()
        assert report["readiness"]["coverage"] is None
        assert report["readiness"]["missing"] is None
        assert report["source"]["verified_rows"] == 6
        assert "credential" not in response.text and "workspace_key" not in response.text
        assert http.get(path + "?limit=21").status_code == 422
        assert http.get(path + "?cursor=../other").status_code == 422
        assert http.post(path, json={"force": True}).status_code == 405
        assert http.post(path.removesuffix("inspection") + "materialize").status_code == 409
    with client(service, VIEWER) as http:
        assert http.get(path).status_code == 404
    with sessions() as db:
        assert db.scalar(select(func.count()).select_from(ProgramRunRecord)) == 1


def test预算拒绝发生在正文解码之前(configured, monkeypatch):
    from app.infrastructure.wealth_quant import fixed_data

    service, ref, sessions, root, gateway = configured
    frozen = service.freeze(ADMIN, command(ref))
    with sessions() as db:
        key = db.get(FixedDataAccessReference, ref).workspace_key
    original = fixed_data.describe
    monkeypatch.setattr(
        fixed_data, "describe", lambda *args: replace(original(*args), physical_rows=63)
    )
    read = Mock(side_effect=AssertionError("超限不得读正文"))
    monkeypatch.setattr(fixed_data, "query", read)
    with pytest.raises(QuantGatewayInputError, match="62 行"):
        gateway.inspect_data_version(frozen["snapshot"]["version_id"], workspace_key=key)
    read.assert_not_called()


def test公共Dataset质量黄金样本的缺失阻断和当前重述限制(record_testsuite_property):
    from datetime import UTC, datetime

    import pyarrow as pa
    from wealth_quant.datasets import ReadinessPolicy, assess_readiness

    dates = [date(2026, 9, 1), date(2026, 9, 2)]
    known = [datetime(2026, 9, 1, tzinfo=UTC), datetime(2026, 9, 2, tzinfo=UTC)]
    universe = pa.table(
        {
            "sample_date": dates,
            "entity_id": ["000001.SZ"] * 2,
            "known_at": known,
            "eligible": [True, True],
            "exclusion_reasons": [[], []],
        }
    )
    feature = pa.table(
        {
            "sample_date": dates,
            "entity_id": ["000001.SZ"] * 2,
            "known_at": known,
            "feature_status": ["available", "available"],
            "sample_feature": [1.0, None],
        }
    )
    result = assess_readiness(
        {"sample_feature": feature},
        universe=universe,
        years=(2026,),
        policy=ReadinessPolicy(require_complete_history=True),
        expected_sessions=tuple(dates),
        expected_symbols=("000001.SZ",),
        history_modes={"daily_prices": "current_restated"},
    )
    check = result.checks[0]
    assert (check.expected, check.available, check.missing, check.coverage) == (2, 1, 1, 0.5)
    assert not result.ready and any("当前重述" in text for text in result.blockers)
    with pytest.raises(ValueError, match="尚未就绪"):
        result.require_ready()
    evidence = {
        "scope": "synthetic_direct_public_contract_only",
        "ready": result.ready,
        "checks": [asdict(c) | {"coverage": c.coverage} for c in result.checks],
        "blockers": result.blockers,
        "warnings": result.warnings,
    }
    expected = json.loads(
        (Path(__file__).parent / "fixtures/wealth_os/input_inspection/expected.json").read_text()
    )
    assert json.loads(json.dumps(evidence)) == expected
    record_testsuite_property(
        "wealth_quant_readiness_probe", json.dumps(evidence, ensure_ascii=False)
    )
