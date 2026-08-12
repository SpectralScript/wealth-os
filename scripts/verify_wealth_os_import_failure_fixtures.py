#!/usr/bin/env python3
"""校验 fixture-import-failures-v1 导入失败、部分失败与恢复样本契约。"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sys
from collections.abc import Mapping
from decimal import Decimal, InvalidOperation
from pathlib import Path

EXPECTED_SCENARIOS = {
    "IMPORT-FAIL-001": "missing_columns",
    "IMPORT-FAIL-002": "duplicate_row",
    "IMPORT-FAIL-003": "unknown_instrument",
    "IMPORT-FAIL-004": "wrong_timezone",
    "IMPORT-FAIL-005": "missing_fx_rate",
    "IMPORT-FAIL-006": "cash_conservation",
    "IMPORT-FAIL-007": "quantity_conservation",
    "IMPORT-FAIL-008": "partial_failure",
}
EXPECTED_SOURCE_NAMES = {
    "missing-columns.csv",
    "duplicate-row.csv",
    "unknown-instrument.csv",
    "wrong-timezone.csv",
    "missing-fx-rate.csv",
    "unbalanced-cash.csv",
    "unbalanced-quantity.csv",
    "partial-failure.csv",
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
EMAIL_PATTERN = re.compile(r"\b[^\s@]+@[^\s@]+\.[^\s@]+\b")
MAINLAND_PHONE_PATTERN = re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")


def _mapping(value: object) -> Mapping[str, object]:
    return value if isinstance(value, dict) else {}


def _objects(value: object) -> list[dict[str, object]]:
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, dict)]


def _strings(value: object) -> set[str]:
    if not isinstance(value, list):
        return set()
    return {item for item in value if isinstance(item, str)}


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

    referenced = {
        str(path): str(digest)
        for path, digest in _mapping(manifest.get("referenced_sources")).items()
    }
    if {Path(path).name for path in referenced} != EXPECTED_SOURCE_NAMES:
        errors.append("外部异常源必须精确覆盖八类导入失败样本。")
    representative_root = (fixture_root.parent / "representative_portfolio").resolve()
    for relative, expected_hash in referenced.items():
        path = (fixture_root / relative).resolve()
        if representative_root not in path.parents:
            errors.append(f"外部异常源越出代表性样本目录：{relative}。")
            continue
        if not path.is_file():
            errors.append(f"外部异常源不存在：{relative}。")
        elif _sha256(path) != expected_hash:
            errors.append(f"外部异常源 hash 漂移：{relative}。")


def _validate_scenario(
    fixture_root: Path,
    scenario: Mapping[str, object],
    expected_anomalies: Mapping[str, object],
    registered_sources: Mapping[str, object],
    errors: list[str],
) -> None:
    scenario_id = str(scenario.get("id", ""))
    label = scenario_id or "未命名场景"
    if EXPECTED_SCENARIOS.get(scenario_id) != scenario.get("category"):
        errors.append(f"{label} 的 ID 与 category 不匹配。")
    if not scenario.get("stage") or not scenario.get("title"):
        errors.append(f"{label} 缺少 stage 或 title。")
    if scenario.get("account_currency") not in {"CNY", "HKD", "USD"}:
        errors.append(f"{label} 的 account_currency 无效。")

    source = _mapping(scenario.get("source"))
    source_path = str(source.get("path", ""))
    source_hash = str(source.get("sha256", ""))
    if registered_sources.get(source_path) != source_hash:
        errors.append(f"{label} 的源文件未按 manifest 冻结。")
    anomaly_contract = _mapping(
        expected_anomalies.get(f"anomalies/{Path(source_path).name}")
    )

    failure = _mapping(scenario.get("expected_failure"))
    if failure.get("materialization_allowed") is not False:
        errors.append(f"{label} 必须明确禁止失败批次物化。")
    mode = str(failure.get("mode", ""))
    if mode == "parse_error":
        if failure.get("status") != "rejected_before_batch" or not failure.get(
            "message"
        ):
            errors.append(f"{label} 的表头拒绝契约不完整。")
        if failure.get("message") != anomaly_contract.get("expected_message"):
            errors.append(f"{label} 的解析错误与代表性组合冻结期望不一致。")
    else:
        if failure.get("status") != "blocked":
            errors.append(f"{label} 的阻断状态必须为 blocked。")
        findings = _objects(failure.get("findings"))
        codes = {str(item.get("code", "")) for item in findings}
        expected_codes = _strings(anomaly_contract.get("expected_finding_codes"))
        if codes != expected_codes:
            errors.append(f"{label} 的 finding code 与代表性组合冻结期望不一致。")
        if not findings or any(item.get("severity") != "blocking" for item in findings):
            errors.append(f"{label} 必须包含 blocking finding。")
        expected_count = anomaly_contract.get("expected_entry_count")
        if (
            expected_count is not None
            and failure.get("expected_entry_count") != expected_count
        ):
            errors.append(f"{label} 的逐行条数与代表性组合冻结期望不一致。")

    recovery = _mapping(scenario.get("recovery"))
    artifact = str(recovery.get("artifact", ""))
    if not recovery.get("action") or not (fixture_root / artifact).is_file():
        errors.append(f"{label} 缺少可执行恢复动作或恢复证据。")
    evidence_artifact = recovery.get("evidence_artifact")
    if (
        evidence_artifact is not None
        and not (fixture_root / str(evidence_artifact)).is_file()
    ):
        errors.append(f"{label} 引用的外部恢复证据不存在。")
    if recovery.get("expected_status") != "review":
        errors.append(f"{label} 修复后必须先进入 review。")
    if recovery.get("expected_blocking_findings") != []:
        errors.append(f"{label} 修复后仍声明 blocking finding。")
    if recovery.get("automatic_materialization") is not False:
        errors.append(f"{label} 修复后不得自动物化。")
    if not isinstance(recovery.get("source_reused"), bool):
        errors.append(f"{label} 必须声明是否复用原 CSV。")
    if scenario.get("category") == "missing_fx_rate" and (
        recovery.get("evidence_artifact") != "recovery/missing-fx-rate-evidence.json"
        or recovery.get("source_reused") is not False
    ):
        errors.append(f"{label} 必须同时使用新源文件和冻结汇率证据恢复。")

    if artifact.endswith(".csv") and (fixture_root / artifact).is_file():
        with (fixture_root / artifact).open(encoding="utf-8", newline="") as handle:
            reader = csv.DictReader(handle)
            headers = set(reader.fieldnames or [])
            rows = list(reader)
        if not REQUIRED_CSV_COLUMNS.issubset(headers) or not rows:
            errors.append(f"{label} 的修复 CSV 缺少必填列或数据行。")
        source_file = (fixture_root / source_path).resolve()
        if source_file.is_file() and _sha256(source_file) == _sha256(
            fixture_root / artifact
        ):
            errors.append(f"{label} 的修复 CSV 与失败源文件完全相同。")


def _validate_partial_failure(
    scenarios: list[dict[str, object]], errors: list[str]
) -> None:
    matches = [item for item in scenarios if item.get("category") == "partial_failure"]
    if len(matches) != 1:
        errors.append("必须且只能有一个 partial_failure 场景。")
        return
    outcomes = _objects(matches[0].get("row_outcomes"))
    actual: dict[int, str] = {}
    for item in outcomes:
        row_number = item.get("row_number")
        if isinstance(row_number, int):
            actual[row_number] = str(item.get("outcome", ""))
    if actual != {2: "accepted_for_review", 3: "accepted_for_review", 4: "rejected"}:
        errors.append("partial_failure 必须冻结两条可审查行和一条拒绝行。")


def _validate_fx_evidence(fixture_root: Path, errors: list[str]) -> None:
    evidence = _load_json(
        fixture_root / "recovery/missing-fx-rate-evidence.json", errors
    )
    if (
        evidence.get("synthetic") is not True
        or evidence.get("currency") != "HKD"
        or evidence.get("base_currency") != "CNY"
        or evidence.get("conversion_method") != "direct"
    ):
        errors.append("恢复汇率证据必须是合成的 HKD/CNY direct 证据。")
    rates = _objects(evidence.get("rates"))
    if {item.get("rate_date") for item in rates} != {"2025-12-31", "2026-01-02"}:
        errors.append("恢复汇率证据必须覆盖前一有效日与估值日。")
    for item in rates:
        try:
            rate = Decimal(str(item.get("rate")))
        except (InvalidOperation, ValueError):
            rate = Decimal("0")
        if rate <= 0 or not item.get("id") or not item.get("source_hash"):
            errors.append("恢复汇率记录必须包含正数 rate、ID 和 source_hash。")


def validate(fixture_root: Path) -> list[str]:
    """返回失败与恢复样本契约错误；空列表表示通过。"""

    errors: list[str] = []
    manifest = _load_json(fixture_root / "fixture-manifest.json", errors)
    scenarios_document = _load_json(fixture_root / "scenarios.json", errors)
    if (
        manifest.get("fixture_id") != "fixture-import-failures-v1"
        or manifest.get("synthetic") is not True
        or manifest.get("contains_personal_data") is not False
        or manifest.get("license") != "CC0-1.0"
    ):
        errors.append("manifest 必须声明 fixture-import-failures-v1、合成、无个人数据和 CC0-1.0。")
    if (
        scenarios_document.get("fixture_id") != "fixture-import-failures-v1"
        or scenarios_document.get("synthetic") is not True
        or scenarios_document.get("contains_personal_data") is not False
        or scenarios_document.get("license") != "CC0-1.0"
    ):
        errors.append("scenarios 必须声明 fixture-import-failures-v1、合成、无个人数据和 CC0-1.0。")
    forbidden = _find_forbidden_keys(manifest) + _find_forbidden_keys(
        scenarios_document
    )
    if forbidden:
        errors.append(f"样本包含禁止的敏感字段：{'、'.join(sorted(forbidden))}。")

    _validate_file_contract(fixture_root, manifest, errors)
    workflow = _mapping(scenarios_document.get("workflow_contract"))
    required_workflow = {
        "preflight",
        "blocking_policy",
        "partial_failure_policy",
        "parse_error_policy",
        "recovery_policy",
        "review_policy",
    }
    if not required_workflow.issubset(workflow):
        errors.append("scenarios 缺少完整的预检、阻断、恢复与审查策略。")

    representative_expected = _load_json(
        fixture_root.parent / "representative_portfolio/expected-normalized.json",
        errors,
    )
    expected_anomalies = _mapping(representative_expected.get("anomalies"))
    registered_sources = _mapping(manifest.get("referenced_sources"))
    scenarios = _objects(scenarios_document.get("scenarios"))
    if len(scenarios) != len(EXPECTED_SCENARIOS):
        errors.append("scenarios 必须精确包含八个失败场景。")
    scenario_ids = [str(item.get("id", "")) for item in scenarios]
    if len(set(scenario_ids)) != len(scenario_ids) or set(scenario_ids) != set(
        EXPECTED_SCENARIOS
    ):
        errors.append("场景 ID 必须唯一且精确覆盖 IMPORT-FAIL-001 至 008。")
    for scenario in scenarios:
        _validate_scenario(
            fixture_root,
            scenario,
            expected_anomalies,
            registered_sources,
            errors,
        )
    _validate_partial_failure(scenarios, errors)
    _validate_fx_evidence(fixture_root, errors)

    readme = (fixture_root / "README.md").read_text(encoding="utf-8")
    for phrase in ("不得部分应用", "新的幂等键", "人工显式应用", "CC0-1.0"):
        if phrase not in readme:
            errors.append(f"README 缺少关键语义：{phrase}。")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--fixture-root",
        type=Path,
        default=(
            Path(__file__).resolve().parents[1]
            / "apps/api/tests/fixtures/wealth_os/import_failures"
        ),
    )
    args = parser.parse_args()
    errors = validate(args.fixture_root.resolve())
    if errors:
        print("Wealth OS 导入失败与恢复样本校验失败：", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        return 1
    print("Wealth OS 导入失败与恢复样本校验通过：八类失败、整批阻断与恢复证据已冻结。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
