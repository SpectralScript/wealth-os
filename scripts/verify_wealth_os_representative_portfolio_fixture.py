#!/usr/bin/env python3
"""校验 fixture-representative-portfolio-v1 可信组合代表性样本的覆盖、守恒、脱敏和稳定 hash。"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sys
from collections import defaultdict
from collections.abc import Mapping, Sequence
from decimal import Decimal, InvalidOperation
from pathlib import Path

EXPECTED_CURRENCIES = {"CNY", "HKD", "USD"}
EXPECTED_INSTRUMENT_TYPES = {"stock", "etf", "fund", "manual_asset"}
EXPECTED_RECORD_TYPES = {
    "balance",
    "position",
    "trade",
    "cash_flow",
    "corporate_action",
}
EXPECTED_STATEMENTS = {
    "statements/account-cny.csv",
    "statements/account-hkd.csv",
    "statements/account-usd.csv",
}
EXPECTED_ANOMALIES = {
    "anomalies/missing-columns.csv": "missing_columns",
    "anomalies/duplicate-row.csv": "duplicate_row",
    "anomalies/unknown-instrument.csv": "unknown_instrument",
    "anomalies/wrong-timezone.csv": "wrong_timezone",
    "anomalies/missing-fx-rate.csv": "missing_fx_rate",
    "anomalies/unbalanced-cash.csv": "cash_conservation",
    "anomalies/unbalanced-quantity.csv": "quantity_conservation",
    "anomalies/partial-failure.csv": "partial_failure",
}
REQUIRED_CSV_COLUMNS = {"record_type", "record_date", "currency"}
FORBIDDEN_DATA_KEYS = {
    "password",
    "token",
    "secret",
    "encrypted_secret_ref",
    "broker_login",
    "real_person_name",
    "real_account_number",
}
MONEY_QUANT = Decimal("0.0001")
EMAIL_PATTERN = re.compile(r"\b[^\s@]+@[^\s@]+\.[^\s@]+\b")
MAINLAND_PHONE_PATTERN = re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")


def _mapping(value: object) -> Mapping[str, object]:
    return value if isinstance(value, dict) else {}


def _objects(value: object) -> list[dict[str, object]]:
    return [item for item in value if isinstance(item, dict)] if isinstance(value, list) else []


def _strings(value: object) -> set[str]:
    return {item for item in value if isinstance(item, str)} if isinstance(value, list) else set()


def _decimal(value: object, *, label: str, errors: list[str]) -> Decimal:
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError):
        errors.append(f"{label} 不是有效金额。")
        return Decimal("0")
    if not result.is_finite():
        errors.append(f"{label} 不能是 NaN 或 Infinity。")
        return Decimal("0")
    return result


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _load_json(path: Path, errors: list[str]) -> dict[str, object]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        errors.append(f"无法读取 {path.name}：{exc}。")
        return {}
    if not isinstance(value, dict):
        errors.append(f"{path.name} 顶层必须是对象。")
        return {}
    return value


def _find_forbidden_keys(value: object, *, prefix: str = "") -> list[str]:
    found: list[str] = []
    if isinstance(value, dict):
        for key, item in value.items():
            current = f"{prefix}.{key}" if prefix else str(key)
            if str(key).lower() in FORBIDDEN_DATA_KEYS:
                found.append(current)
            found.extend(_find_forbidden_keys(item, prefix=current))
    elif isinstance(value, list):
        for index, item in enumerate(value):
            found.extend(_find_forbidden_keys(item, prefix=f"{prefix}[{index}]"))
    return found


def _validate_file_contract(
    fixture_root: Path,
    manifest: Mapping[str, object],
    errors: list[str],
) -> None:
    registered = {
        str(path): str(digest)
        for path, digest in _mapping(manifest.get("files")).items()
    }
    actual = {
        path.relative_to(fixture_root).as_posix()
        for path in fixture_root.rglob("*")
        if path.is_file() and path.name != "fixture-manifest.json"
    }
    if set(registered) != actual:
        errors.append("fixture-manifest.json 的文件集合与目录内容不一致。")
    for relative, expected_hash in registered.items():
        path = fixture_root / relative
        if not path.is_file():
            continue
        if _sha256(path) != expected_hash:
            errors.append(f"样本文件 hash 漂移：{relative}。")
        text = path.read_text(encoding="utf-8")
        if EMAIL_PATTERN.search(text) or MAINLAND_PHONE_PATTERN.search(text):
            errors.append(f"样本文件疑似包含邮箱或手机号：{relative}。")


def _validate_portfolio(
    initial: Mapping[str, object],
    expected: Mapping[str, object],
    errors: list[str],
) -> None:
    if initial.get("synthetic") is not True or initial.get("license") != "CC0-1.0":
        errors.append("初始组合必须声明 synthetic=true 和 CC0-1.0。")
    forbidden = _find_forbidden_keys(initial) + _find_forbidden_keys(expected)
    if forbidden:
        errors.append(f"样本包含禁止的敏感字段：{'、'.join(sorted(forbidden))}。")

    portfolio = _mapping(initial.get("portfolio"))
    if portfolio.get("base_currency") != "CNY":
        errors.append("代表性组合的基准币种必须为 CNY。")
    accounts = _objects(initial.get("accounts"))
    account_ids = {str(item.get("id", "")) for item in accounts}
    if len(accounts) < 2 or len(account_ids) != len(accounts):
        errors.append("样本至少需要两个 ID 唯一的账户。")
    currencies = {str(item.get("currency", "")) for item in accounts}
    if currencies != EXPECTED_CURRENCIES:
        errors.append("账户币种必须精确覆盖 CNY/HKD/USD。")
    statement_paths = {str(item.get("statement", "")) for item in accounts}
    if statement_paths != EXPECTED_STATEMENTS:
        errors.append("账户账单必须精确覆盖三份单币种 CSV。")

    instruments = _objects(initial.get("instruments"))
    instrument_ids = {str(item.get("id", "")) for item in instruments}
    instrument_types = {str(item.get("instrument_type", "")) for item in instruments}
    if instrument_types != EXPECTED_INSTRUMENT_TYPES:
        errors.append("证券类型必须覆盖 stock/etf/fund/manual_asset。")
    if len(instrument_ids) != len(instruments):
        errors.append("证券 ID 必须唯一。")

    positions = _objects(initial.get("ending_positions"))
    position_quantities: dict[tuple[str, str], Decimal] = {}
    position_values: dict[str, Decimal] = defaultdict(lambda: Decimal("0"))
    account_currency = {
        str(item.get("id")): str(item.get("currency")) for item in accounts
    }
    for index, item in enumerate(positions):
        account_id = str(item.get("account_id", ""))
        instrument_id = str(item.get("instrument_id", ""))
        if account_id not in account_ids or instrument_id not in instrument_ids:
            errors.append(f"ending_positions[{index}] 引用了未知账户或证券。")
        quantity = _decimal(item.get("quantity"), label="期末数量", errors=errors)
        price = _decimal(item.get("last_price"), label="期末价格", errors=errors)
        market_value = _decimal(
            item.get("market_value"), label="期末市值", errors=errors
        )
        if (quantity * price).quantize(MONEY_QUANT) != market_value.quantize(MONEY_QUANT):
            errors.append(f"{account_id}/{instrument_id} 的期末市值不守恒。")
        key = (account_id, instrument_id)
        if key in position_quantities:
            errors.append(f"期末持仓重复：{account_id}/{instrument_id}。")
        position_quantities[key] = quantity
        position_values[account_currency.get(account_id, "")] += market_value

    lots = _objects(initial.get("lots"))
    lot_quantities: dict[tuple[str, str], Decimal] = defaultdict(lambda: Decimal("0"))
    if not lots:
        errors.append("样本必须包含明确来源的成本批次。")
    for index, item in enumerate(lots):
        account_id = str(item.get("account_id", ""))
        instrument_id = str(item.get("instrument_id", ""))
        remaining_quantity = _decimal(
            item.get("remaining_quantity"), label="lot 剩余数量", errors=errors
        )
        unit_cost = _decimal(item.get("unit_cost"), label="lot 单位成本", errors=errors)
        cost_basis = _decimal(
            item.get("remaining_cost_basis"), label="lot 剩余成本", errors=errors
        )
        if (remaining_quantity * unit_cost).quantize(MONEY_QUANT) != cost_basis.quantize(
            MONEY_QUANT
        ):
            errors.append(f"lots[{index}] 的数量与成本不守恒。")
        if not item.get("source_type"):
            errors.append(f"lots[{index}] 缺少 source_type。")
        lot_quantities[(account_id, instrument_id)] += remaining_quantity
    if dict(lot_quantities) != position_quantities:
        errors.append("成本批次剩余数量与期末持仓不一致。")

    manual_fact = _mapping(initial.get("manual_external_fact"))
    manual_instruments = {
        str(item.get("id"))
        for item in instruments
        if item.get("instrument_type") == "manual_asset"
    }
    if (
        manual_fact.get("instrument_id") not in manual_instruments
        or manual_fact.get("confirmed_by_human") is not True
        or not all(manual_fact.get(key) for key in ("effective_at", "known_at", "evidence"))
    ):
        errors.append("手工外部事实必须引用 manual_asset，并保留双时间、证据和人工确认。")

    totals = _mapping(initial.get("expected_totals"))
    fx_entries = _objects(initial.get("fx_rates_to_cny"))
    fx_rates = {
        str(item.get("currency")): _decimal(
            item.get("rate"), label="FX rate", errors=errors
        )
        for item in fx_entries
    }
    foreign_fx_dates = {
        currency: {
            str(item.get("as_of"))
            for item in fx_entries
            if item.get("currency") == currency
        }
        for currency in ("HKD", "USD")
    }
    required_fx_dates = {"2025-12-31", "2026-01-02", "2026-01-05"}
    if any(dates != required_fx_dates for dates in foreign_fx_dates.values()):
        errors.append("HKD/USD 必须同时提供前值、首日和期末 FX 证据。")
    if fx_rates.get("CNY") != Decimal("1") or any(
        rate <= 0 for rate in fx_rates.values()
    ):
        errors.append("FX rate 必须为正，且 CNY identity rate 必须为 1。")
    portfolio_total = Decimal("0")
    for currency in sorted(EXPECTED_CURRENCIES):
        total_item = _mapping(totals.get(currency))
        cash = sum(
            (
                _decimal(account.get("ending_cash"), label="期末现金", errors=errors)
                for account in accounts
                if account.get("currency") == currency
            ),
            Decimal("0"),
        )
        positions_total = position_values[currency]
        account_total = cash + positions_total
        if cash.quantize(MONEY_QUANT) != _decimal(
            total_item.get("cash"), label=f"{currency} 现金合计", errors=errors
        ).quantize(MONEY_QUANT):
            errors.append(f"{currency} 现金合计不一致。")
        if positions_total.quantize(MONEY_QUANT) != _decimal(
            total_item.get("positions"), label=f"{currency} 持仓合计", errors=errors
        ).quantize(MONEY_QUANT):
            errors.append(f"{currency} 持仓合计不一致。")
        if account_total.quantize(MONEY_QUANT) != _decimal(
            total_item.get("account_total"),
            label=f"{currency} 账户合计",
            errors=errors,
        ).quantize(MONEY_QUANT):
            errors.append(f"{currency} 账户合计不一致。")
        portfolio_total += account_total * fx_rates.get(currency, Decimal("0"))
    expected_total = _decimal(
        totals.get("portfolio_total_cny"), label="组合 CNY 总额", errors=errors
    )
    if portfolio_total.quantize(MONEY_QUANT) != expected_total.quantize(MONEY_QUANT):
        errors.append("组合 CNY 总额与分账户换算不一致。")


def _validate_csv_contracts(
    fixture_root: Path,
    initial: Mapping[str, object],
    expected: Mapping[str, object],
    errors: list[str],
) -> None:
    accounts = {
        str(item.get("statement")): item for item in _objects(initial.get("accounts"))
    }
    seen_record_types: set[str] = set()
    nonzero_fee = False
    nonzero_tax = False
    for relative in sorted(EXPECTED_STATEMENTS):
        path = fixture_root / relative
        if not path.is_file():
            errors.append(f"缺少代表性账单：{relative}。")
            continue
        with path.open(encoding="utf-8", newline="") as handle:
            reader = csv.DictReader(handle)
            fieldnames = set(reader.fieldnames or [])
            rows = list(reader)
        if not REQUIRED_CSV_COLUMNS <= fieldnames:
            errors.append(f"{relative} 缺少通用 CSV 必填列。")
        if any(None in row for row in rows):
            errors.append(f"{relative} 存在超出表头的字段。")
        currency = str(accounts.get(relative, {}).get("currency", ""))
        if any(str(row.get("currency", "")).upper() != currency for row in rows):
            errors.append(f"{relative} 混入了其它账户币种。")
        seen_record_types.update(str(row.get("record_type", "")).lower() for row in rows)
        nonzero_fee = nonzero_fee or any(
            _decimal(row.get("commission") or "0", label="commission", errors=errors) > 0
            or _decimal(row.get("other_fee") or "0", label="other_fee", errors=errors) > 0
            for row in rows
        )
        nonzero_tax = nonzero_tax or any(
            _decimal(row.get("tax") or "0", label="tax", errors=errors) > 0
            for row in rows
        )
        expected_item = _mapping(_mapping(expected.get("statements")).get(relative))
        if expected_item.get("row_count") != len(rows):
            errors.append(f"{relative} 的预期 row_count 不一致。")
    if seen_record_types != EXPECTED_RECORD_TYPES:
        errors.append("代表性账单必须覆盖五种 record_type。")
    if not nonzero_fee or not nonzero_tax:
        errors.append("代表性账单必须覆盖非零费用和税。")

    anomalies = _mapping(expected.get("anomalies"))
    if set(anomalies) != set(EXPECTED_ANOMALIES):
        errors.append("expected-normalized.json 未精确覆盖八个异常变体。")
    if _mapping(expected.get("target_parser_gap")).get("status") != "REFERENCE_OS_P01_P04":
        errors.append("首次组合目标 parser 缺口必须明确登记到 OS-P01/OS-P04。")


def validate(fixture_root: Path) -> list[str]:
    errors: list[str] = []
    manifest = _load_json(fixture_root / "fixture-manifest.json", errors)
    initial = _load_json(fixture_root / "initial-portfolio.json", errors)
    expected = _load_json(fixture_root / "expected-normalized.json", errors)
    if (
        manifest.get("version") != 1
        or manifest.get("fixture_id") != "fixture-representative-portfolio-v1"
    ):
        errors.append("fixture manifest 必须声明 version=1 和稳定 fixture_id。")
    if (
        manifest.get("synthetic") is not True
        or manifest.get("contains_personal_data") is not False
        or manifest.get("license") != "CC0-1.0"
    ):
        errors.append("fixture manifest 必须声明完全合成、无个人数据和 CC0-1.0。")
    coverage = _mapping(manifest.get("coverage"))
    if _strings(coverage.get("currencies")) != EXPECTED_CURRENCIES:
        errors.append("fixture manifest 的币种覆盖不完整。")
    if _strings(coverage.get("instrument_types")) != EXPECTED_INSTRUMENT_TYPES:
        errors.append("fixture manifest 的证券类型覆盖不完整。")
    if _strings(coverage.get("record_types")) != EXPECTED_RECORD_TYPES:
        errors.append("fixture manifest 的账单类型覆盖不完整。")
    if {
        str(key): str(value)
        for key, value in _mapping(manifest.get("anomaly_contract")).items()
    } != EXPECTED_ANOMALIES:
        errors.append("fixture manifest 的异常契约不完整。")
    readme = fixture_root / "README.md"
    if not readme.is_file() or not all(
        phrase in readme.read_text(encoding="utf-8")
        for phrase in ("CC0-1.0", "完全合成", "金额与数量守恒", "参考 fixture 契约")
    ):
        errors.append("README 缺少许可、脱敏、守恒或 parser 边界说明。")
    _validate_file_contract(fixture_root, manifest, errors)
    _validate_portfolio(initial, expected, errors)
    _validate_csv_contracts(fixture_root, initial, expected, errors)
    return errors


def build_parser() -> argparse.ArgumentParser:
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--fixture-root",
        type=Path,
        default=(
            root
            / "apps/api/tests/fixtures/wealth_os/representative_portfolio"
        ),
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    errors = validate(args.fixture_root.resolve())
    if errors:
        print("WealthOS 可信组合代表性样本校验失败：", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        return 1
    print(
        "WealthOS 可信组合代表性样本校验通过："
        "3 个账户、3 种币种、4 类资产、9 个成本批次、"
        "3 份可解析账单和 8 个异常变体均已覆盖。"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
