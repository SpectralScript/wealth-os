"""单一 Gateway 的错误边界与资源所有权。"""

from __future__ import annotations

import hashlib
import json
from contextlib import contextmanager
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
    for filename, expected in evidence["source_sha256"].items():
        if filename in {
            "apps/api/app/application/quant_gateway.py",
            "apps/api/app/infrastructure/wealth_quant/gateway.py",
        }:
            expected = storage["source_sha256"][filename]
        assert hashlib.sha256((root / filename).read_bytes()).hexdigest() == expected, filename
    assert (
        hashlib.sha256(
            (root / "docs/project/wealth-quant-environment-evidence.json").read_bytes()
        ).hexdigest()
        == evidence["s02_evidence_sha256"]
    )
    assert evidence["macos"]["result"] == evidence["linux_arm64"]["result"]
    assert len(evidence["macos"]["blocked_operations"]) == 26
    assert not evidence["runtime_dependency_switched"]


@pytest.mark.parametrize("fails", [False, True])
def test_owned_io_context_is_closed_on_success_and_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fails: bool
) -> None:
    events = []

    def catalog(_: object) -> tuple:
        if fails:
            raise ValueError("private detail")
        return ()

    @contextmanager
    def resource(_: object):
        events.append("open")
        try:
            yield SimpleNamespace(data=SimpleNamespace(catalog=catalog))
        finally:
            events.append("close")

    monkeypatch.setattr("wealth_quant.open_quant", resource)
    gateway = WealthQuantGateway(runtime_root=tmp_path / "runtime")
    if fails:
        with pytest.raises(QuantGatewayError) as error:
            gateway.list_data_snapshots(QuantDataCatalogRequest())
        assert "private detail" not in str(error.value)
    else:
        assert gateway.list_data_snapshots(QuantDataCatalogRequest()) == ()
    assert events == ["open", "close"]


def test_pure_risk_does_not_open_workspace_or_close_borrowed_executor(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def forbidden(*args: object, **kwargs: object) -> None:
        raise AssertionError("纯计算不得持有资源。")

    monkeypatch.setattr("wealth_quant.open_quant", forbidden)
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


def test_old_process_cannot_ignore_requested_candidate_identity(tmp_path: Path) -> None:
    with pytest.raises(QuantGatewayIncompatibleError, match="旧版进程"):
        WealthQuantGateway(
            environment_root=tmp_path, expected_environment_id="candidate"
        ).calculate_risk(QuantRiskRequest({"A": {"A": 0.0004}}, {"A": 1.0}))


@pytest.mark.parametrize(
    "report,expected",
    [
        (
            {"status": "blocked", "errors": ["dependency_missing:filelock"]},
            QuantGatewayDependencyError,
        ),
        (
            {"status": "blocked", "errors": ["package_integrity_mismatch:wealth-quant"]},
            QuantGatewayIncompatibleError,
        ),
        (
            {"status": "ready_for_candidate_validation", "execution_environment_id": "changed"},
            QuantGatewayIncompatibleError,
        ),
    ],
)
def test_candidate_preflight_rejects_before_calculation(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    report: dict,
    expected: type[QuantGatewayError],
) -> None:
    monkeypatch.setattr("app.infrastructure.wealth_quant.gateway.version", lambda _: "0.2.0")
    monkeypatch.setattr("app.infrastructure.wealth_quant.environment.check", lambda *args: report)

    def forbidden(*args: object, **kwargs: object) -> None:
        raise AssertionError("不兼容环境不得进入量化计算。")

    monkeypatch.setattr("wealth_quant.risk.calculate_portfolio_risk", forbidden)
    with pytest.raises(expected):
        WealthQuantGateway(
            environment_root=tmp_path, expected_environment_id="fixed"
        ).calculate_risk(QuantRiskRequest({}, {}))
