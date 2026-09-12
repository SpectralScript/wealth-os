#!/usr/bin/env python3
"""校验 fixture-quant-project-v1 量化样本的快照、版本、运行、恢复和比较契约。"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import Counter
from collections.abc import Mapping
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

EXPECTED_FILES = {
    "README.md",
    "comparisons.json",
    "data-snapshot.json",
    "execution-environment.json",
    "expected-contract.json",
    "project.json",
    "results.json",
    "runs.json",
    "strategy-versions.json",
}
EXPECTED_RUN_STATUSES = Counter({"succeeded": 3, "failed": 1, "cancelled": 1})
EXPECTED_RUN_IDS = {
    "quant-run-baseline-001",
    "quant-run-failed-001",
    "quant-run-cancelled-001",
    "quant-run-recovered-001",
    "quant-run-challenger-001",
}
EXPECTED_RESULT_IDS = {
    "quant-result-baseline-001",
    "quant-result-recovered-001",
    "quant-result-challenger-001",
}
EXPECTED_COMPARISON_STATUSES = Counter(
    {"reproduction_match": 1, "comparable": 1, "not_comparable": 2}
)
REQUIRED_RESULT_METRICS = {
    "annualized_return",
    "benchmark_annualized_return",
    "annualized_excess_return",
    "annualized_volatility",
    "sharpe_ratio",
    "max_drawdown",
    "turnover",
    "total_fees",
    "trade_count",
    "ending_equity",
}
FORBIDDEN_DATA_KEYS = {
    "password",
    "token",
    "secret",
    "real_market_symbol",
    "broker_credential",
    "automatic_order_submission",
}
SHA256_PATTERN = re.compile(r"[0-9a-f]{64}")
EMAIL_PATTERN = re.compile(r"\b[^\s@]+@[^\s@]+\.[^\s@]+\b")
MAINLAND_PHONE_PATTERN = re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")


def _mapping(value: object) -> Mapping[str, object]:
    return value if isinstance(value, dict) else {}


def _objects(value: object) -> list[dict[str, object]]:
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, dict)]


def _strings(value: object) -> list[str]:
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, str)]


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _canonical_hash(value: object) -> str:
    encoded = json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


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


def _datetime(value: object, *, label: str, errors: list[str]) -> datetime | None:
    if not isinstance(value, str):
        errors.append(f"{label} 必须是带时区的 ISO 时间。")
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        errors.append(f"{label} 不是有效 ISO 时间。")
        return None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        errors.append(f"{label} 必须包含时区。")
        return None
    return parsed


def _decimal(value: object, *, label: str, errors: list[str]) -> Decimal:
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError):
        errors.append(f"{label} 不是有效数值。")
        return Decimal("0")
    if not result.is_finite():
        errors.append(f"{label} 不能是 NaN 或 Infinity。")
        return Decimal("0")
    return result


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


def _diff_paths(left: object, right: object, *, prefix: str = "") -> set[str]:
    if isinstance(left, dict) and isinstance(right, dict):
        output: set[str] = set()
        for key in set(left) | set(right):
            path = f"{prefix}.{key}" if prefix else str(key)
            if key not in left or key not in right:
                output.add(path)
            else:
                output.update(_diff_paths(left[key], right[key], prefix=path))
        return output
    return set() if left == right else {prefix}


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
    if set(registered) != EXPECTED_FILES or actual != EXPECTED_FILES:
        errors.append("量化样本文件集合必须与冻结清单精确一致。")
    for relative, expected_hash in registered.items():
        path = fixture_root / relative
        if not path.is_file():
            continue
        if not SHA256_PATTERN.fullmatch(expected_hash):
            errors.append(f"manifest 中的 hash 无效：{relative}。")
        elif _sha256(path) != expected_hash:
            errors.append(f"量化样本文件 hash 漂移：{relative}。")
        text = path.read_text(encoding="utf-8")
        if EMAIL_PATTERN.search(text) or MAINLAND_PHONE_PATTERN.search(text):
            errors.append(f"量化样本疑似包含邮箱或手机号：{relative}。")


def _validate_project(
    document: Mapping[str, object], errors: list[str]
) -> tuple[str, datetime | None]:
    if (
        document.get("fixture_id") != "fixture-quant-project-v1"
        or document.get("synthetic") is not True
        or document.get("license") != "CC0-1.0"
    ):
        errors.append("project 必须声明 fixture-quant-project-v1、synthetic=true 和 CC0-1.0。")
    project = _mapping(document.get("project"))
    project_id = str(project.get("id", ""))
    if (
        not project_id
        or project.get("status") != "active"
        or project.get("target_contract_status") != "REFERENCE_OS_P02"
    ):
        errors.append("量化项目必须具有稳定 ID、active 状态和目标契约标记。")
    if not project.get("research_question") or not project.get(
        "current_runtime_mapping"
    ):
        errors.append("量化项目必须声明研究问题和当前运行时映射。")
    boundary = _mapping(project.get("decision_boundary"))
    if boundary != {
        "creates_investment_decision": False,
        "creates_order": False,
        "requires_human_review_before_adoption": True,
    }:
        errors.append("量化项目必须禁止自动决定/订单并要求人工采用。")
    created_at = _datetime(
        project.get("created_at"), label="project.created_at", errors=errors
    )
    as_of = _datetime(project.get("as_of"), label="project.as_of", errors=errors)
    if created_at is not None and as_of is not None and created_at >= as_of:
        errors.append("量化项目 as_of 必须晚于 created_at。")
    return project_id, as_of


def _validate_environment(
    document: Mapping[str, object], errors: list[str]
) -> tuple[str, str]:
    environment_id = str(document.get("environment_id", ""))
    environment_hash = str(document.get("environment_hash", ""))
    payload = dict(document)
    payload.pop("environment_hash", None)
    if not environment_id or environment_hash != _canonical_hash(payload):
        errors.append("execution environment hash 与规范化环境证据不一致。")
    if (
        document.get("network_policy") != "disabled"
        or document.get("seed") != 42
        or document.get("timezone") != "Asia/Shanghai"
        or not all(
            document.get(key)
            for key in (
                "python_version",
                "engine",
                "engine_semantics_version",
                "dependency_lock_sha256",
                "container_image_digest",
                "calendar",
            )
        )
    ):
        errors.append(
            "执行环境必须冻结运行时、依赖、引擎、日历、时区、seed 和网络策略。"
        )
    return environment_id, environment_hash


def _validate_snapshot(
    document: Mapping[str, object], errors: list[str]
) -> tuple[str, str]:
    snapshot_id = str(document.get("snapshot_bundle_id", ""))
    snapshot_hash = str(document.get("snapshot_bundle_hash", ""))
    payload = dict(document)
    payload.pop("snapshot_bundle_hash", None)
    if not snapshot_id or snapshot_hash != _canonical_hash(payload):
        errors.append("snapshot bundle hash 与规范化快照证据不一致。")
    if (
        document.get("read_mode") != "data_platform_release"
        or document.get("quality_status") != "passed"
        or document.get("point_in_time_policy") != "known_at_not_after_session"
        or document.get("survivorship_policy") != "historical_membership"
        or document.get("timezone") != "Asia/Shanghai"
    ):
        errors.append("数据快照必须冻结 Release、PIT、历史成分、质量和时区口径。")
    as_of = _datetime(document.get("as_of"), label="snapshot.as_of", errors=errors)
    known_at = _datetime(
        document.get("known_at"), label="snapshot.known_at", errors=errors
    )
    if as_of is not None and known_at is not None and known_at < as_of:
        errors.append("快照 known_at 不能早于 as_of。")
    universe = _strings(document.get("universe"))
    if universe != ["SAMPLE-CN-STOCK", "SAMPLE-CN-ETF"]:
        errors.append("量化样本 universe 必须精确覆盖两个合成证券。")
    datasets = _objects(document.get("datasets"))
    if {str(item.get("asset_code", "")) for item in datasets} != {
        "cn_a_daily_bars",
        "cn_corporate_actions",
        "cn_benchmark_daily_bars",
    }:
        errors.append("快照必须覆盖日线、公司行动和基准三类数据。")
    for item in datasets:
        if (
            not item.get("snapshot_id")
            or not SHA256_PATTERN.fullmatch(str(item.get("snapshot_sha256", "")))
            or not item.get("schema_version")
            or not isinstance(item.get("row_count"), int)
        ):
            errors.append("每个数据依赖必须冻结 snapshot、hash、schema 和 row_count。")
    return snapshot_id, snapshot_hash


def _validate_strategies(
    document: Mapping[str, object], project_id: str, errors: list[str]
) -> dict[str, dict[str, object]]:
    if document.get("project_id") != project_id or not document.get("strategy_id"):
        errors.append("策略版本的 project_id 或 strategy_id 无效。")
    versions = _objects(document.get("versions"))
    if len(versions) != 2:
        errors.append("量化样本必须精确包含两个策略版本。")
    strategies: dict[str, dict[str, object]] = {}
    for item in versions:
        version_id = str(item.get("id", ""))
        if not version_id or version_id in strategies:
            errors.append("策略版本 ID 必须非空且唯一。")
            continue
        source_ref = _mapping(item.get("source_ref"))
        if (
            item.get("status") != "candidate"
            or item.get("language") != "python"
            or item.get("runtime") != "wealthquant-event-backtest-v1"
            or not all(source_ref.get(key) for key in ("repository", "commit", "path"))
            or not SHA256_PATTERN.fullmatch(str(item.get("code_sha256", "")))
        ):
            errors.append(f"{version_id} 缺少候选状态、代码版本或运行时证据。")
        _datetime(
            item.get("created_at"),
            label=f"{version_id}.created_at",
            errors=errors,
        )
        strategies[version_id] = item
    first = strategies.get("strategy-version-momentum-v1", {})
    second = strategies.get("strategy-version-momentum-v2", {})
    if (
        second.get("supersedes_version_id") != "strategy-version-momentum-v1"
        or not second.get("change_summary")
        or _diff_paths(first.get("parameters"), second.get("parameters"))
        != {"lookback_sessions"}
    ):
        errors.append("v2 必须只改变 lookback_sessions，并明确 supersedes 和变更说明。")
    boundary = _mapping(document.get("adoption_boundary"))
    if boundary != {
        "automatic_promotion": False,
        "automatic_portfolio_write": False,
        "requires_human_approval": True,
    }:
        errors.append("策略版本必须禁止自动晋级/组合写入并要求人工批准。")
    return strategies


def _validate_attempts(
    run: Mapping[str, object], project_as_of: datetime | None, errors: list[str]
) -> list[dict[str, object]]:
    run_id = str(run.get("id", ""))
    attempts = _objects(run.get("attempts"))
    if [item.get("attempt") for item in attempts] != list(range(1, len(attempts) + 1)):
        errors.append(f"{run_id} 的 attempt 必须从 1 连续递增。")
    for item in attempts:
        attempt = item.get("attempt")
        started_at = _datetime(
            item.get("started_at"),
            label=f"{run_id}.attempt{attempt}.started_at",
            errors=errors,
        )
        finished_at = _datetime(
            item.get("finished_at"),
            label=f"{run_id}.attempt{attempt}.finished_at",
            errors=errors,
        )
        if (
            started_at is not None
            and finished_at is not None
            and started_at >= finished_at
        ):
            errors.append(f"{run_id}.attempt{attempt} 的结束时间必须晚于开始时间。")
        if (
            project_as_of is not None
            and finished_at is not None
            and finished_at > project_as_of
        ):
            errors.append(f"{run_id}.attempt{attempt} 晚于项目 as_of。")
        status = item.get("status")
        artifacts = set(_strings(item.get("artifacts")))
        if status == "succeeded" and not {
            "metrics",
            "equity_curve",
            "trades",
            "stdout_log",
        }.issubset(artifacts):
            errors.append(f"{run_id}.attempt{attempt} 成功但缺少完整制品。")
        if status == "failed":
            failure = _mapping(item.get("failure"))
            if not all(
                key in failure
                for key in (
                    "code",
                    "category",
                    "retryable",
                    "message",
                    "recovery_action",
                )
            ):
                errors.append(f"{run_id}.attempt{attempt} 缺少失败分类或恢复动作。")
        if status == "cancelled":
            cancel_requested_at = _datetime(
                item.get("cancel_requested_at"),
                label=f"{run_id}.attempt{attempt}.cancel_requested_at",
                errors=errors,
            )
            if (
                item.get("committed_result") is not False
                or not item.get("cancel_reason")
                or started_at is None
                or finished_at is None
                or cancel_requested_at is None
                or not started_at < cancel_requested_at <= finished_at
            ):
                errors.append(f"{run_id}.attempt{attempt} 的取消证据不完整。")
    return attempts


def _validate_runs(
    document: Mapping[str, object],
    project_id: str,
    project_as_of: datetime | None,
    strategies: Mapping[str, dict[str, object]],
    snapshot_id: str,
    snapshot_hash: str,
    environment_id: str,
    environment_hash: str,
    errors: list[str],
) -> dict[str, dict[str, object]]:
    if document.get("project_id") != project_id:
        errors.append("runs 的 project_id 与量化项目不一致。")
    items = _objects(document.get("runs"))
    runs: dict[str, dict[str, object]] = {}
    statuses: Counter[str] = Counter()
    for item in items:
        run_id = str(item.get("id", ""))
        if not run_id or run_id in runs:
            errors.append("量化 run ID 必须非空且唯一。")
            continue
        status = str(item.get("status", ""))
        statuses[status] += 1
        contract = _mapping(item.get("input_contract"))
        fingerprint = str(item.get("input_fingerprint", ""))
        if fingerprint != _canonical_hash(contract):
            errors.append(f"{run_id} 的 input fingerprint 与冻结输入不一致。")
        if (
            contract.get("snapshot_bundle_id") != snapshot_id
            or contract.get("snapshot_bundle_hash") != snapshot_hash
            or contract.get("environment_id") != environment_id
            or contract.get("environment_hash") != environment_hash
        ):
            errors.append(f"{run_id} 未引用冻结的数据快照或环境。")
        strategy_id = str(contract.get("strategy_version_id", ""))
        strategy = strategies.get(strategy_id, {})
        if contract.get("strategy_code_sha256") != strategy.get("code_sha256"):
            errors.append(f"{run_id} 的策略 code hash 与版本不一致。")
        if run_id != "quant-run-failed-001" and contract.get(
            "parameters"
        ) != strategy.get("parameters"):
            errors.append(f"{run_id} 的参数与策略版本不一致。")
        attempts = _validate_attempts(item, project_as_of, errors)
        if attempts and attempts[-1].get("status") != status:
            errors.append(f"{run_id} 的最终 attempt 与 run 状态不一致。")
        result_id = item.get("result_id")
        if (status == "succeeded") != isinstance(result_id, str):
            errors.append(f"{run_id} 的终态与 result_id 不一致。")
        runs[run_id] = item
    if set(runs) != EXPECTED_RUN_IDS or statuses != EXPECTED_RUN_STATUSES:
        errors.append("量化运行必须精确覆盖三成功、一失败和一取消。")

    failed = runs.get("quant-run-failed-001", {})
    failed_attempts = _objects(failed.get("attempts"))
    if (
        not failed_attempts
        or _mapping(failed_attempts[0].get("failure")).get("retryable") is not False
    ):
        errors.append("输入校验失败必须是不可重试的终态失败。")
    cancelled = runs.get("quant-run-cancelled-001", {})
    if cancelled.get("result_id") is not None:
        errors.append("取消运行不得提交结果。")
    recovered = runs.get("quant-run-recovered-001", {})
    recovered_attempts = _objects(recovered.get("attempts"))
    if (
        len(recovered_attempts) != 2
        or recovered_attempts[0].get("status") != "failed"
        or _mapping(recovered_attempts[0].get("failure")).get("retryable") is not True
        or recovered_attempts[1].get("status") != "succeeded"
        or recovered_attempts[1].get("recovery_of_attempt") != 1
    ):
        errors.append("恢复运行必须由可重试失败 attempt 1 和成功 attempt 2 构成。")
    baseline = runs.get("quant-run-baseline-001", {})
    if recovered.get("input_fingerprint") != baseline.get("input_fingerprint"):
        errors.append("恢复运行必须复用基线的冻结 input fingerprint。")
    return runs


def _validate_results(
    document: Mapping[str, object],
    project_id: str,
    runs: Mapping[str, dict[str, object]],
    errors: list[str],
) -> dict[str, dict[str, object]]:
    if document.get("project_id") != project_id:
        errors.append("results 的 project_id 与量化项目不一致。")
    items = _objects(document.get("results"))
    results: dict[str, dict[str, object]] = {}
    for item in items:
        result_id = str(item.get("id", ""))
        run_id = str(item.get("run_id", ""))
        payload = _mapping(item.get("result_payload"))
        if not result_id or result_id in results:
            errors.append("量化 result ID 必须非空且唯一。")
            continue
        if run_id not in runs or runs[run_id].get("status") != "succeeded":
            errors.append(f"{result_id} 必须引用 succeeded run。")
        if item.get("result_hash") != _canonical_hash(payload):
            errors.append(f"{result_id} 的 result hash 与规范化结果不一致。")
        if set(payload) != REQUIRED_RESULT_METRICS:
            errors.append(f"{result_id} 缺少统一收益风险与成本指标。")
        for key, value in payload.items():
            if key != "trade_count":
                _decimal(value, label=f"{result_id}.{key}", errors=errors)
        if not isinstance(payload.get("trade_count"), int):
            errors.append(f"{result_id}.trade_count 必须是整数。")
        if (
            item.get("quality_status") != "passed"
            or item.get("promotion_eligible") is not False
            or item.get("human_review_status") != "pending"
        ):
            errors.append(f"{result_id} 必须通过质量门但仍等待人工审查。")
        results[result_id] = item
    if set(results) != EXPECTED_RESULT_IDS:
        errors.append("结果必须精确覆盖基线、恢复和 challenger 三项。")
    run_result_ids = {
        str(item.get("result_id"))
        for item in runs.values()
        if item.get("status") == "succeeded"
    }
    if run_result_ids != set(results):
        errors.append("每个成功运行必须且只能关联一份结果。")
    boundary = _mapping(document.get("decision_boundary"))
    if boundary != {
        "automatic_ranking": False,
        "automatic_strategy_adoption": False,
        "automatic_order_creation": False,
    }:
        errors.append("结果必须禁止自动排名、策略采用和订单创建。")
    return results


def _result_for_run(
    run_id: str,
    runs: Mapping[str, dict[str, object]],
    results: Mapping[str, dict[str, object]],
) -> Mapping[str, object]:
    result_id = runs.get(run_id, {}).get("result_id")
    return results.get(str(result_id), {})


def _validate_metric_deltas(
    comparison: Mapping[str, object],
    left: Mapping[str, object],
    right: Mapping[str, object],
    errors: list[str],
) -> None:
    comparison_id = str(comparison.get("id", ""))
    deltas = _mapping(comparison.get("metric_deltas"))
    left_payload = _mapping(left.get("result_payload"))
    right_payload = _mapping(right.get("result_payload"))
    for key, expected in deltas.items():
        actual = _decimal(
            right_payload.get(key), label=f"{comparison_id}.right.{key}", errors=errors
        ) - _decimal(
            left_payload.get(key), label=f"{comparison_id}.left.{key}", errors=errors
        )
        if actual != _decimal(
            expected, label=f"{comparison_id}.delta.{key}", errors=errors
        ):
            errors.append(f"{comparison_id} 的 {key} 差值不正确。")


def _validate_comparisons(
    document: Mapping[str, object],
    project_id: str,
    runs: Mapping[str, dict[str, object]],
    results: Mapping[str, dict[str, object]],
    errors: list[str],
) -> list[dict[str, object]]:
    if document.get("project_id") != project_id:
        errors.append("comparisons 的 project_id 与量化项目不一致。")
    items = _objects(document.get("comparisons"))
    if (
        Counter(str(item.get("status", "")) for item in items)
        != EXPECTED_COMPARISON_STATUSES
    ):
        errors.append("比较必须覆盖 reproduction、comparable 和两类 not_comparable。")
    ids = [str(item.get("id", "")) for item in items]
    if len(ids) != len(set(ids)) or not all(ids):
        errors.append("comparison ID 必须非空且唯一。")
    for item in items:
        comparison_id = str(item.get("id", ""))
        left_id = str(item.get("left_run_id", ""))
        right_id = str(item.get("right_run_id", ""))
        if left_id not in runs or right_id not in runs:
            errors.append(f"{comparison_id} 引用了未知运行。")
            continue
        left_result = _result_for_run(left_id, runs, results)
        right_result = _result_for_run(right_id, runs, results)
        status = item.get("status")
        if status == "reproduction_match":
            compatibility = _mapping(item.get("compatibility"))
            if (
                set(compatibility.values()) != {True}
                or runs[left_id].get("input_fingerprint")
                != runs[right_id].get("input_fingerprint")
                or left_result.get("result_hash") != right_result.get("result_hash")
            ):
                errors.append(f"{comparison_id} 不满足完全复现条件。")
            _validate_metric_deltas(item, left_result, right_result, errors)
        elif status == "comparable":
            left_contract = _mapping(runs[left_id].get("input_contract"))
            right_contract = _mapping(runs[right_id].get("input_contract"))
            allowed = set(
                _strings(_mapping(item.get("compatibility")).get("allowed_differences"))
            )
            if _diff_paths(left_contract, right_contract) != allowed:
                errors.append(f"{comparison_id} 的可比口径差异与 allowlist 不一致。")
            if item.get("human_review_required") is not True or not item.get(
                "interpretation"
            ):
                errors.append(f"{comparison_id} 必须要求人工解释比较结果。")
            _validate_metric_deltas(item, left_result, right_result, errors)
        elif status == "not_comparable":
            if right_result or not _strings(item.get("blocking_reasons")):
                errors.append(f"{comparison_id} 必须因右侧无完整结果而禁止比较。")
            if item.get("metric_deltas") is not None:
                errors.append(f"{comparison_id} 不可比较时不得提供指标差值。")
    return items


def _validate_expected(
    document: Mapping[str, object],
    project_id: str,
    runs: Mapping[str, dict[str, object]],
    results: Mapping[str, dict[str, object]],
    comparisons: list[dict[str, object]],
    errors: list[str],
) -> None:
    if document.get("project_id") != project_id:
        errors.append("expected contract 的 project_id 与量化项目不一致。")
    attempts = [
        attempt for run in runs.values() for attempt in _objects(run.get("attempts"))
    ]
    statuses = Counter(str(run.get("status", "")) for run in runs.values())
    actual_counts = {
        "strategy_versions": 2,
        "runs": len(runs),
        "attempts": len(attempts),
        "succeeded_runs": statuses["succeeded"],
        "failed_runs": statuses["failed"],
        "cancelled_runs": statuses["cancelled"],
        "failed_attempts": sum(item.get("status") == "failed" for item in attempts),
        "results": len(results),
        "comparisons": len(comparisons),
    }
    if dict(_mapping(document.get("expected_counts"))) != actual_counts:
        errors.append("expected_counts 与实际量化图谱不一致。")
    recovery = _mapping(document.get("recovery_contract"))
    recovered = runs.get(str(recovery.get("run_id", "")), {})
    baseline = runs.get("quant-run-baseline-001", {})
    if (
        recovery.get("failed_attempt") != 1
        or recovery.get("successful_attempt") != 2
        or recovery.get("input_fingerprint_unchanged") is not True
        or recovery.get("matches_baseline_result") is not True
        or recovered.get("input_fingerprint") != baseline.get("input_fingerprint")
        or _result_for_run(str(recovery.get("run_id", "")), runs, results).get(
            "result_hash"
        )
        != _result_for_run("quant-run-baseline-001", runs, results).get("result_hash")
    ):
        errors.append("expected recovery contract 与实际恢复证据不一致。")
    terminal_without_result = set(_strings(document.get("terminal_without_result")))
    if terminal_without_result != {
        run_id for run_id, run in runs.items() if run.get("result_id") is None
    }:
        errors.append("失败/取消且无结果的运行集合不一致。")
    boundary = _mapping(document.get("decision_boundary"))
    if boundary != {
        "creates_investment_decision": False,
        "creates_order": False,
        "requires_human_review": True,
    }:
        errors.append("expected contract 必须冻结人工决策边界。")


def validate(fixture_root: Path) -> list[str]:
    """返回量化项目 fixture 契约错误；空列表表示通过。"""

    errors: list[str] = []
    manifest = _load_json(fixture_root / "fixture-manifest.json", errors)
    if (
        manifest.get("fixture_id") != "fixture-quant-project-v1"
        or manifest.get("synthetic") is not True
        or manifest.get("contains_personal_data") is not False
        or manifest.get("contains_real_market_data") is not False
        or manifest.get("license") != "CC0-1.0"
        or manifest.get("target_contract_status") != "REFERENCE_OS_P02"
    ):
        errors.append("manifest 必须声明稳定 fixture、合成、无个人/真实行情数据和参考契约。")
    _validate_file_contract(fixture_root, manifest, errors)

    project_document = _load_json(fixture_root / "project.json", errors)
    environment_document = _load_json(
        fixture_root / "execution-environment.json", errors
    )
    snapshot_document = _load_json(fixture_root / "data-snapshot.json", errors)
    strategies_document = _load_json(fixture_root / "strategy-versions.json", errors)
    runs_document = _load_json(fixture_root / "runs.json", errors)
    results_document = _load_json(fixture_root / "results.json", errors)
    comparisons_document = _load_json(fixture_root / "comparisons.json", errors)
    expected_document = _load_json(fixture_root / "expected-contract.json", errors)
    documents = [
        manifest,
        project_document,
        environment_document,
        snapshot_document,
        strategies_document,
        runs_document,
        results_document,
        comparisons_document,
        expected_document,
    ]
    forbidden = [
        path for document in documents for path in _find_forbidden_keys(document)
    ]
    if forbidden:
        errors.append(f"量化样本包含禁止字段：{'、'.join(sorted(forbidden))}。")

    project_id, project_as_of = _validate_project(project_document, errors)
    environment_id, environment_hash = _validate_environment(
        environment_document, errors
    )
    snapshot_id, snapshot_hash = _validate_snapshot(snapshot_document, errors)
    strategies = _validate_strategies(strategies_document, project_id, errors)
    runs = _validate_runs(
        runs_document,
        project_id,
        project_as_of,
        strategies,
        snapshot_id,
        snapshot_hash,
        environment_id,
        environment_hash,
        errors,
    )
    results = _validate_results(results_document, project_id, runs, errors)
    comparisons = _validate_comparisons(
        comparisons_document, project_id, runs, results, errors
    )
    _validate_expected(
        expected_document,
        project_id,
        runs,
        results,
        comparisons,
        errors,
    )

    readme = (fixture_root / "README.md").read_text(encoding="utf-8")
    for phrase in (
        "PIT 数据快照",
        "Worker 心跳丢失",
        "没有已提交结果",
        "不能只按收益自动排名",
        "禁止自动排名、自动采用策略或自动创建订单",
        "CC0-1.0",
    ):
        if phrase not in readme:
            errors.append(f"README 缺少关键量化语义：{phrase}。")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--fixture-root",
        type=Path,
        default=(
            Path(__file__).resolve().parents[1]
            / "apps/api/tests/fixtures/wealth_os/quant_project"
        ),
    )
    args = parser.parse_args()
    errors = validate(args.fixture_root.resolve())
    if errors:
        print("WealthOS 量化项目样本校验失败：", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        return 1
    print("WealthOS 量化项目样本校验通过：快照、策略版本、运行恢复和结果比较均已冻结。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
