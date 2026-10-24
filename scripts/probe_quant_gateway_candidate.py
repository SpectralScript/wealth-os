#!/usr/bin/env python3
"""在 S02 固定环境验证唯一 Gateway，不安装应用或切换现行依赖。"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCES = (
    "app/__init__.py",
    "app/application/__init__.py",
    "app/application/quant_gateway.py",
    "app/infrastructure/__init__.py",
    "app/infrastructure/wealth_quant/__init__.py",
    "app/infrastructure/wealth_quant/gateway.py",
    "app/infrastructure/wealth_quant/environment.py",
)
FIXTURE = ROOT / "apps/api/tests/fixtures/wealth_os/quant_candidate/risk.json"


def run_child(root: Path, environment: Path, expected: str) -> dict:
    import inspect

    sys.path.insert(0, str(root))
    events: list[str] = []
    importing = True

    def audit(event: str, args: tuple) -> None:
        if importing and event == "open" and len(args) > 2:
            if args[2] & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC):
                events.append("file_write")
                raise RuntimeError("导入或构造期间写入文件。")
        if importing and event in {
            "os.mkdir",
            "socket.connect",
            "subprocess.Popen",
            "_thread.start_new_thread",
        }:
            events.append(event)
            raise RuntimeError("导入或构造期间发生宿主副作用。")

    sys.addaudithook(audit)
    from app.application.quant_gateway import (
        QuantGatewayIncompatibleError,
        QuantGatewayInputError,
        QuantRiskRequest,
    )
    from app.infrastructure.wealth_quant import WealthQuantGateway

    gateway = WealthQuantGateway(
        runtime_root=root / "must-not-exist",
        environment_root=environment,
        expected_environment_id=expected,
    )
    forbidden = ("wealth_quant", "fastapi", "celery", "sqlalchemy")
    assert not any(
        name == item or name.startswith(item + ".") for name in sys.modules for item in forbidden
    )
    assert not events
    importing = False
    fixture = json.loads((root / "risk.json").read_text())
    request = QuantRiskRequest(
        fixture["covariance"], fixture["weights"], fixture["annualization_factor"]
    )
    before = sorted(str(path) for path in (environment / "storage").rglob("*"))
    result = gateway.calculate_risk(request)
    from wealth_quant.risk import calculate_portfolio_risk

    direct = calculate_portfolio_risk(
        request.covariance,
        request.weights,
        annualization_factor=request.annualization_factor,
        covariance_scale="daily",
        allow_short=False,
    )
    actual = {
        name: getattr(result, name)
        for name in (
            "daily_variance",
            "annualized_volatility",
            "daily_var_95",
            "daily_expected_shortfall_95",
            "concentration_hhi",
        )
    }
    assert actual == {name: getattr(direct, name) for name in actual}
    actual["variance_contributions"] = dict(result.variance_contributions)
    assert actual["variance_contributions"] == {
        item.asset_id: item.variance_contribution for item in direct.contributions
    }
    assert (
        abs(result.daily_variance - fixture["expected_daily_variance"])
        <= fixture["absolute_tolerance"]
    )
    assert gateway.calculate_risk(request) == result
    alternate = QuantRiskRequest(request.covariance, request.weights, 12)
    alternate_direct = calculate_portfolio_risk(
        alternate.covariance,
        alternate.weights,
        annualization_factor=12,
        covariance_scale="daily",
        allow_short=False,
    )
    assert (
        gateway.calculate_risk(alternate).annualized_volatility
        == alternate_direct.annualized_volatility
    )
    negatives = []
    for covariance, weights, annualization in (
        (fixture["covariance"], {"A": 1.0}, 252),
        (fixture["covariance"], {"A": 1.2, "B": -0.2}, 252),
        (fixture["covariance"], fixture["weights"], 0),
    ):
        try:
            calculate_portfolio_risk(
                covariance,
                weights,
                annualization_factor=annualization,
                covariance_scale="daily",
                allow_short=False,
            )
        except (TypeError, ValueError) as error:
            direct_error = type(error).__name__
        else:
            raise AssertionError("库未拒绝非法输入。")
        try:
            gateway.calculate_risk(QuantRiskRequest(covariance, weights, annualization))
        except QuantGatewayInputError as error:
            assert type(error.__cause__).__name__ == direct_error
            negatives.append({"library_error": direct_error, "platform_code": error.code})
        else:
            raise AssertionError("Gateway 未映射输入错误。")
    for candidate in (
        WealthQuantGateway(),
        WealthQuantGateway(environment_root=environment, expected_environment_id="wrong"),
    ):
        try:
            candidate.calculate_risk(request)
        except QuantGatewayIncompatibleError:
            pass
        else:
            raise AssertionError("未固定正确环境身份的调用未阻断。")
    blocked = []
    for name, _ in inspect.getmembers(WealthQuantGateway, inspect.isfunction):
        if name.startswith("_") or name == "calculate_risk":
            continue
        method = getattr(gateway, name)
        arguments = {
            key: None
            for key, parameter in inspect.signature(method).parameters.items()
            if parameter.default is inspect.Parameter.empty
        }
        try:
            method(**arguments)
        except QuantGatewayIncompatibleError:
            blocked.append(name)
        else:
            raise AssertionError("未准入操作未明确阻断：" + name)
    assert not (root / "must-not-exist").exists()
    assert before == sorted(str(path) for path in (environment / "storage").rglob("*"))
    return {
        "schema_version": "wealth-os.quant-gateway-probe/v1",
        "status": "candidate_gateway_verified",
        "execution_environment_id": expected,
        "result": actual,
        "negative_inputs": negatives,
        "blocked_operations": blocked,
        "import_and_constructor_side_effects": events,
        "no_quant_import_at_construction": True,
        "no_runtime_directory_or_persistent_result": True,
        "release_admitted": False,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--environment", required=True, type=Path)
    parser.add_argument("--expected-environment-id", required=True)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--child", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.child:
        report = run_child(args.child, args.environment, args.expected_environment_id)
    else:
        with tempfile.TemporaryDirectory(prefix="wealth-os-s03-") as directory:
            root = Path(directory).resolve()
            hashes = {}
            for source in SOURCES:
                target = root / source
                target.parent.mkdir(parents=True, exist_ok=True)
                origin = ROOT / "apps/api" / source
                shutil.copyfile(origin, target)
                hashes["apps/api/" + source] = hashlib.sha256(origin.read_bytes()).hexdigest()
            shutil.copyfile(FIXTURE, root / "risk.json")
            hashes[str(FIXTURE.relative_to(ROOT))] = hashlib.sha256(
                FIXTURE.read_bytes()
            ).hexdigest()
            hashes[str(Path(__file__).resolve().relative_to(ROOT))] = hashlib.sha256(
                Path(__file__).read_bytes()
            ).hexdigest()
            completed = subprocess.run(
                [
                    str(args.environment / ".venv/bin/python"),
                    "-I",
                    "-B",
                    str(Path(__file__).resolve()),
                    "--environment",
                    str(args.environment.resolve()),
                    "--expected-environment-id",
                    args.expected_environment_id,
                    "--child",
                    str(root),
                ],
                cwd=root,
                env={
                    "PATH": str(args.environment / ".venv/bin"),
                    "HOME": str(root),
                    "TMPDIR": str(root),
                    "LANG": "C.UTF-8",
                },
                text=True,
                capture_output=True,
                timeout=60,
            )
            if completed.returncode:
                print(completed.stderr, file=sys.stderr)
                return 1
            report = json.loads(completed.stdout)
            report["source_sha256"] = hashes
    rendered = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        args.output.write_text(rendered)
    else:
        print(rendered, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
