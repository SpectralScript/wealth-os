"""单一 Gateway 的错误边界与资源所有权。"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.application.quant_gateway import (
    QuantDataCatalogRequest,
    QuantGatewayDependencyError,
    QuantGatewayError,
    QuantGatewayIncompatibleError,
    QuantGatewayInputError,
    QuantRiskRequest,
)
from app.infrastructure.wealth_quant import WealthQuantGateway


def test_real_candidate_gateway_evidence_matches_current_code() -> None:
    root = Path(__file__).resolve().parents[3]
    evidence = json.loads((root / "docs/project/wealth-quant-gateway-evidence.json").read_text())
    storage = json.loads((root / "docs/project/wealth-os-result-storage-evidence.json").read_text())
    assert (
        storage["predecessor_evidence_sha256"]["docs/project/wealth-quant-gateway-evidence.json"]
        == hashlib.sha256(
            (root / "docs/project/wealth-quant-gateway-evidence.json").read_bytes()
        ).hexdigest()
    )
    # 旧轮次保留为历史快照；S10 的当前源码/运行验证由新契约测试承担。
    assert evidence["source_sha256"]["apps/api/app/infrastructure/wealth_quant/gateway.py"]
    assert (
        hashlib.sha256(
            (root / "docs/project/wealth-quant-environment-evidence.json").read_bytes()
        ).hexdigest()
        == evidence["s02_evidence_sha256"]
    )
    assert evidence["macos"]["result"] == evidence["linux_arm64"]["result"]
    assert len(evidence["macos"]["blocked_operations"]) == 26
    assert not evidence["runtime_dependency_switched"]


def test_unmigrated_io_does_not_create_or_open_workspace(tmp_path):
    root = tmp_path / "runtime"
    with pytest.raises(QuantGatewayIncompatibleError):
        WealthQuantGateway(runtime_root=root).list_data_snapshots(QuantDataCatalogRequest())
    assert not root.exists()


def test_pure_risk_does_not_open_workspace_or_close_borrowed_executor(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def forbidden(*args: object, **kwargs: object) -> None:
        raise AssertionError("纯计算不得持有资源。")

    import wealth_quant
    monkeypatch.setitem(wealth_quant.__dict__, "open_workspace", forbidden)
    executor = SimpleNamespace(close=forbidden)
    gateway = WealthQuantGateway(runtime_root=tmp_path / "runtime", qlib_executor=executor)  # type: ignore[arg-type]
    result = gateway.calculate_risk(QuantRiskRequest({"A": {"A": 0.0004}}, {"A": 1.0}))
    assert result.daily_variance == 0.0004
    assert not (tmp_path / "runtime").exists()


@pytest.mark.parametrize(
    "failure,expected",
    [
        (ValueError("private-input"), QuantGatewayInputError),
        (ImportError("private-module"), QuantGatewayDependencyError),
        (RuntimeError("private-runtime"), QuantGatewayError),
    ],
)
def test_risk_errors_are_stable_and_do_not_expose_details(
    monkeypatch: pytest.MonkeyPatch, failure: Exception, expected: type[QuantGatewayError]
) -> None:
    def fail(*args: object, **kwargs: object) -> None:
        raise failure

    monkeypatch.setattr("wealth_quant.risk.calculate_portfolio_risk", fail)
    with pytest.raises(expected) as error:
        WealthQuantGateway().calculate_risk(QuantRiskRequest({}, {}))
    assert "private" not in str(error.value)
    assert error.value.code == expected.code


def test_unknown_package_version_never_falls_back(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.infrastructure.wealth_quant.gateway.version", lambda _: "9.0.0")
    with pytest.raises(QuantGatewayIncompatibleError):
        WealthQuantGateway().calculate_risk(QuantRiskRequest({}, {}))


def test_source_process_cannot_ignore_requested_environment_identity(tmp_path: Path) -> None:
    with pytest.raises(QuantGatewayIncompatibleError):
        WealthQuantGateway(
            environment_root=tmp_path, expected_environment_id="candidate"
        ).calculate_risk(QuantRiskRequest({"A": {"A": 0.0004}}, {"A": 1.0}))


def test_source_preflight_rejects_before_calculation(monkeypatch, tmp_path):
    def fail(*args, **kwargs):
        raise ValueError("源码发生漂移")

    monkeypatch.setattr("app.infrastructure.wealth_quant.gateway.verify_source_runtime", fail)

    def forbidden(*args, **kwargs):
        raise AssertionError("不兼容环境不得进入计算")

    monkeypatch.setattr("wealth_quant.risk.calculate_portfolio_risk", forbidden)
    with pytest.raises(QuantGatewayIncompatibleError):
        WealthQuantGateway(expected_environment_id="old").calculate_risk(QuantRiskRequest({}, {}))


def test_source_drift_after_calculation_preserves_environment_error(monkeypatch):
    from app.infrastructure.wealth_quant import gateway as module

    verify = module.verify_source_runtime
    calls = 0

    def changed(*args, **kwargs):
        nonlocal calls
        calls += 1
        if calls == 2:
            raise ValueError("计算期间源码发生变化")
        return verify(*args, **kwargs)

    monkeypatch.setattr(module, "verify_source_runtime", changed)
    with pytest.raises(QuantGatewayIncompatibleError):
        WealthQuantGateway().calculate_risk(QuantRiskRequest({"A": {"A": 0.0004}}, {"A": 1.0}))
    assert calls == 2
