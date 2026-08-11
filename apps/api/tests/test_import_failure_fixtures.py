from __future__ import annotations

import importlib.util
import json
import shutil
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any, cast

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]
FIXTURE_ROOT = REPO_ROOT / "apps/api/tests/fixtures/wealth_os/import_failures"
REPRESENTATIVE_ROOT = FIXTURE_ROOT.parent / "representative_portfolio"
sys.path.insert(0, str(REPO_ROOT / "scripts"))
sys.path.insert(0, str(REPO_ROOT / "apps/api"))


class FixtureFxRateError(ValueError):
    pass


def _load_isolated_statement_service() -> ModuleType:
    # 宿主机基线可能缺少 pyarrow；本测试只验证 CSV 解析规则，加载期间隔离
    # 会拉起数据平台依赖的 FX/market provider，并用唯一模块名避免污染正式模块。
    fx_rates_stub = ModuleType("app.services.fx_rates")
    fx_rates_stub.FxRateError = FixtureFxRateError  # type: ignore[attr-defined]
    fx_rates_stub.resolve_fx_rate_selection = (  # type: ignore[attr-defined]
        lambda *_args, **_kwargs: None
    )
    market_stub = ModuleType("app.services.market")
    market_stub.get_instrument_by_market_symbol = (  # type: ignore[attr-defined]
        lambda *_args, **_kwargs: None
    )
    stub_modules = {
        "app.services.fx_rates": fx_rates_stub,
        "app.services.market": market_stub,
    }
    missing = object()
    previous = {name: sys.modules.get(name, missing) for name in stub_modules}
    sys.modules.update(stub_modules)
    module_name = "_wealth_os_import_failure_statement_service"
    source = REPO_ROOT / "apps/api/app/services/broker_statement_imports.py"
    spec = importlib.util.spec_from_file_location(module_name, source)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    try:
        spec.loader.exec_module(module)
    finally:
        services_package = sys.modules.get("app.services")
        for name, old_value in previous.items():
            if old_value is missing:
                sys.modules.pop(name, None)
                if services_package is not None:
                    attribute = name.rsplit(".", 1)[-1]
                    if getattr(services_package, attribute, None) is stub_modules[name]:
                        delattr(services_package, attribute)
            else:
                sys.modules[name] = cast(ModuleType, old_value)
                if services_package is not None:
                    setattr(
                        services_package,
                        name.rsplit(".", 1)[-1],
                        old_value,
                    )
    return module


from verify_wealth_os_import_failure_fixtures import validate  # noqa: E402

statement_service = _load_isolated_statement_service()


def _json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _install_parser_fakes(monkeypatch: pytest.MonkeyPatch) -> None:
    initial = _json(REPRESENTATIVE_ROOT / "initial-portfolio.json")
    instruments = {
        (item["market"], item["symbol"]): SimpleNamespace(
            id=item["id"],
            symbol=item["symbol"],
            market=SimpleNamespace(
                code=item["market"],
                currency=item["currency"],
            ),
        )
        for item in initial["instruments"]
    }

    def lookup_instrument(
        _db: object,
        market: str,
        symbol: str,
        *,
        as_of: object,
    ) -> object | None:
        del as_of
        return instruments.get((market, symbol))

    monkeypatch.setattr(
        statement_service,
        "get_instrument_by_market_symbol",
        lookup_instrument,
    )
    monkeypatch.setattr(
        statement_service,
        "resolve_fx_rate_selection",
        lambda *_args, **_kwargs: None,
    )
    monkeypatch.setattr(
        statement_service,
        "_match_corporate_action_entitlement",
        lambda *_args, **_kwargs: (
            SimpleNamespace(id="entitlement-cn-etf-div-001"),
            "explicit_entitlement_id",
        ),
    )


def _parse(path: Path, *, currency: str) -> dict[str, Any]:
    return cast(
        dict[str, Any],
        statement_service._parse_statement(
            cast(Any, object()),
            account=cast(Any, SimpleNamespace(id="sample-account", currency=currency)),
            portfolio=cast(Any, SimpleNamespace(base_currency="CNY")),
            csv_content=path.read_text(encoding="utf-8"),
        ),
    )


def _scenarios() -> list[dict[str, Any]]:
    return _json(FIXTURE_ROOT / "scenarios.json")["scenarios"]


def test_import_failure_contract_is_complete_and_validation_is_read_only() -> None:
    before = {
        path.relative_to(FIXTURE_ROOT).as_posix(): path.read_bytes()
        for path in FIXTURE_ROOT.rglob("*")
        if path.is_file()
    }

    assert validate(FIXTURE_ROOT) == []
    assert validate(FIXTURE_ROOT) == []

    after = {
        path.relative_to(FIXTURE_ROOT).as_posix(): path.read_bytes()
        for path in FIXTURE_ROOT.rglob("*")
        if path.is_file()
    }
    assert after == before


def test_referenced_failure_source_hash_drift_is_rejected(tmp_path: Path) -> None:
    wealth_os_root = tmp_path / "wealth_os"
    copied = wealth_os_root / "import_failures"
    shutil.copytree(FIXTURE_ROOT, copied)
    shutil.copytree(REPRESENTATIVE_ROOT, wealth_os_root / "representative_portfolio")
    source = wealth_os_root / "representative_portfolio/anomalies/partial-failure.csv"
    source.write_text(source.read_text(encoding="utf-8") + "\n", encoding="utf-8")

    errors = validate(copied)

    assert any("外部异常源 hash 漂移" in error for error in errors)


@pytest.mark.parametrize(
    "scenario_id",
    [
        "IMPORT-FAIL-002",
        "IMPORT-FAIL-003",
        "IMPORT-FAIL-004",
        "IMPORT-FAIL-006",
        "IMPORT-FAIL-007",
        "IMPORT-FAIL-008",
    ],
)
def test_blocking_sources_and_corrected_files_match_real_parser(
    monkeypatch: pytest.MonkeyPatch,
    scenario_id: str,
) -> None:
    _install_parser_fakes(monkeypatch)
    scenario = next(item for item in _scenarios() if item["id"] == scenario_id)
    source = (FIXTURE_ROOT / scenario["source"]["path"]).resolve()
    failure = scenario["expected_failure"]

    blocked = _parse(source, currency=scenario["account_currency"])

    assert blocked["has_blocking"] is True
    assert len(blocked["entries"]) == failure["expected_entry_count"]
    assert {
        (item["code"], item["severity"], item["row_number"]) for item in blocked["findings"]
    } == {(item["code"], item["severity"], item["row_number"]) for item in failure["findings"]}

    corrected = _parse(
        FIXTURE_ROOT / scenario["recovery"]["artifact"],
        currency=scenario["account_currency"],
    )
    assert corrected["has_blocking"] is False
    assert not [item for item in corrected["findings"] if item["severity"] == "blocking"]


def test_missing_columns_is_rejected_before_batch_and_recovers(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _install_parser_fakes(monkeypatch)
    scenario = next(item for item in _scenarios() if item["id"] == "IMPORT-FAIL-001")

    with pytest.raises(
        statement_service.BrokerStatementImportError,
        match="CSV 缺少必填字段：currency",
    ):
        _parse(
            (FIXTURE_ROOT / scenario["source"]["path"]).resolve(),
            currency="CNY",
        )

    corrected = _parse(
        FIXTURE_ROOT / scenario["recovery"]["artifact"],
        currency="CNY",
    )
    assert corrected["has_blocking"] is False


def test_missing_fx_evidence_blocks_then_recovers_with_frozen_rates(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _install_parser_fakes(monkeypatch)
    scenario = next(item for item in _scenarios() if item["id"] == "IMPORT-FAIL-005")
    source = (FIXTURE_ROOT / scenario["source"]["path"]).resolve()

    def missing_fx(*_args: object, **_kwargs: object) -> None:
        raise statement_service.FxRateError("合成样本故意缺少汇率")

    monkeypatch.setattr(statement_service, "resolve_fx_rate_selection", missing_fx)
    blocked = _parse(source, currency="HKD")
    assert blocked["has_blocking"] is True
    assert [item["code"] for item in blocked["findings"]] == ["fx_evidence_missing"]

    evidence = _json(FIXTURE_ROOT / scenario["recovery"]["evidence_artifact"])
    previous, current = sorted(evidence["rates"], key=lambda item: item["rate_date"])

    def frozen_fx(*_args: object, **_kwargs: object) -> object:
        return SimpleNamespace(
            current_rate=Decimal(current["rate"]),
            previous_rate=Decimal(previous["rate"]),
            current_record=SimpleNamespace(id=current["id"]),
            previous_record=SimpleNamespace(id=previous["id"]),
            current_rate_date=date.fromisoformat(current["rate_date"]),
            previous_rate_date=date.fromisoformat(previous["rate_date"]),
            conversion_method=evidence["conversion_method"],
        )

    monkeypatch.setattr(statement_service, "resolve_fx_rate_selection", frozen_fx)
    recovered = _parse(
        FIXTURE_ROOT / scenario["recovery"]["artifact"],
        currency="HKD",
    )

    assert recovered["has_blocking"] is False
    assert recovered["summary"]["fx_by_date"]["2026-01-02"] == {
        "current_rate": "0.91500000",
        "previous_rate": "0.91000000",
        "current_record_id": "fx-hkd-cny-2026-01-02",
        "previous_record_id": "fx-hkd-cny-2025-12-31",
        "current_rate_date": "2026-01-02",
        "previous_rate_date": "2025-12-31",
        "conversion_method": "direct",
    }


def test_partial_failure_preserves_row_outcomes_and_blocks_atomic_apply(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _install_parser_fakes(monkeypatch)
    scenario = next(item for item in _scenarios() if item["id"] == "IMPORT-FAIL-008")
    parsed = _parse(
        (FIXTURE_ROOT / scenario["source"]["path"]).resolve(),
        currency="CNY",
    )

    actual = {
        item["row_number"]: ("rejected" if item["findings"] else "accepted_for_review")
        for item in parsed["entries"]
    }

    assert actual == {item["row_number"]: item["outcome"] for item in scenario["row_outcomes"]}
    assert parsed["has_blocking"] is True
    assert scenario["expected_failure"]["materialization_allowed"] is False
    assert scenario["recovery"]["automatic_materialization"] is False
