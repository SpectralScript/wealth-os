#!/usr/bin/env python3
"""校验 fixture-decision-review-v1 风险、决策、手工执行、对账和复盘样本契约。"""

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
    "context.json",
    "decisions.json",
    "executions.json",
    "expected-contract.json",
    "proposals.json",
    "reconciliation.json",
    "review.json",
    "tasks.json",
}
SHA256_PATTERN = re.compile(r"[0-9a-f]{64}")
EMAIL_PATTERN = re.compile(r"\b[^\s@]+@[^\s@]+\.[^\s@]+\b")
MAINLAND_PHONE_PATTERN = re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")
FORBIDDEN_KEYS = {
    "password",
    "token",
    "secret",
    "broker_credential",
    "broker_endpoint",
    "order_request_payload",
}
CASE_ID = "decision-review-sample-001"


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
            if str(key).lower() in FORBIDDEN_KEYS:
                found.append(current)
            found.extend(_find_forbidden_keys(item, prefix=current))
    elif isinstance(value, list):
        for index, item in enumerate(value):
            found.extend(_find_forbidden_keys(item, prefix=f"{prefix}[{index}]"))
    return found


def _index(
    items: list[dict[str, object]], *, label: str, errors: list[str]
) -> dict[str, dict[str, object]]:
    output: dict[str, dict[str, object]] = {}
    for item in items:
        item_id = str(item.get("id", ""))
        if not item_id or item_id in output:
            errors.append(f"{label} ID 必须非空且唯一。")
            continue
        output[item_id] = item
    return output


def _validate_files(
    fixture_root: Path,
    manifest: Mapping[str, object],
    errors: list[str],
) -> None:
    registered = {
        str(relative): str(digest)
        for relative, digest in _mapping(manifest.get("files")).items()
    }
    actual = {
        path.relative_to(fixture_root).as_posix()
        for path in fixture_root.rglob("*")
        if path.is_file() and path.name != "fixture-manifest.json"
    }
    if set(registered) != EXPECTED_FILES or actual != EXPECTED_FILES:
        errors.append("决策复盘样本文件集合必须与冻结清单精确一致。")
    for relative, expected_hash in registered.items():
        file_path = fixture_root / relative
        if not file_path.is_file():
            continue
        if not SHA256_PATTERN.fullmatch(expected_hash):
            errors.append(f"manifest 中的 hash 无效：{relative}。")
        elif _sha256(file_path) != expected_hash:
            errors.append(f"决策复盘样本文件 hash 漂移：{relative}。")
        text = file_path.read_text(encoding="utf-8")
        if EMAIL_PATTERN.search(text) or MAINLAND_PHONE_PATTERN.search(text):
            errors.append(f"决策复盘样本疑似包含邮箱或手机号：{relative}。")


def _validate_context(
    document: Mapping[str, object], errors: list[str]
) -> tuple[dict[str, dict[str, object]], set[str]]:
    if (
        document.get("fixture_id") != "fixture-decision-review-v1"
        or document.get("synthetic") is not True
        or document.get("license") != "CC0-1.0"
        or document.get("target_contract_status") != "REFERENCE_OS_P04_P05"
        or document.get("case_id") != CASE_ID
    ):
        errors.append("context 必须声明稳定 fixture、合成许可、case 和参考契约。")
    portfolio_ref = _mapping(document.get("portfolio_ref"))
    if portfolio_ref != {
        "id": "portfolio-sample-001",
        "fixture": "../representative_portfolio/initial-portfolio.json",
        "base_currency": "CNY",
    }:
        errors.append("context 必须只读引用代表性合成组合。")

    snapshot = _mapping(document.get("portfolio_snapshot"))
    snapshot_payload = _mapping(snapshot.get("snapshot_payload"))
    if snapshot.get("snapshot_hash") != _canonical_hash(snapshot_payload):
        errors.append("组合 snapshot hash 与规范化快照不一致。")
    snapshot_as_of = _datetime(
        snapshot_payload.get("as_of"), label="portfolio_snapshot.as_of", errors=errors
    )
    snapshot_known_at = _datetime(
        snapshot_payload.get("known_at"),
        label="portfolio_snapshot.known_at",
        errors=errors,
    )
    if (
        snapshot_as_of is not None
        and snapshot_known_at is not None
        and snapshot_known_at < snapshot_as_of
    ):
        errors.append("组合快照 known_at 不能早于 as_of。")
    if not all(
        snapshot_payload.get(key)
        for key in (
            "dataset_release_id",
            "price_snapshot_id",
            "fx_snapshot_id",
            "policy_version_id",
        )
    ):
        errors.append("组合快照必须冻结数据、价格、汇率和政策版本。")

    risk = _mapping(document.get("risk_snapshot"))
    risk_payload = _mapping(risk.get("result_payload"))
    if risk.get("result_hash") != _canonical_hash(risk_payload):
        errors.append("风险 result hash 与规范化指标不一致。")
    if (
        risk.get("portfolio_snapshot_id") != snapshot.get("id")
        or risk.get("data_status") != "passed_with_issues"
        or not risk.get("model_version")
    ):
        errors.append("风险快照必须引用组合快照并冻结模型与质量状态。")
    required_metrics = {
        "annualized_volatility",
        "daily_var_95_cny",
        "stress_loss_ratio",
        "concentration_hhi",
        "theme_weight",
        "illiquid_weight",
    }
    if set(risk_payload) != required_metrics:
        errors.append("风险快照缺少统一风险指标。")
    for key, value in risk_payload.items():
        _decimal(value, label=f"risk_snapshot.{key}", errors=errors)
    issues = _index(_objects(risk.get("issues")), label="risk issue", errors=errors)
    if set(issues) != {"risk-issue-theme-001", "risk-issue-manual-stale-001"}:
        errors.append("风险快照必须覆盖超限 warning 和估值陈旧 blocking。")
    if {str(item.get("severity")) for item in issues.values()} != {
        "warning",
        "blocking",
    } or any(not item.get("recovery_action") for item in issues.values()):
        errors.append("风险问题必须区分严重度并提供恢复动作。")

    boundary = _mapping(document.get("decision_boundary"))
    if boundary != {
        "automatic_proposal_approval": False,
        "automatic_decision_approval": False,
        "automatic_order_creation": False,
        "broker_write_available": False,
        "external_fact_requires_human_confirmation": True,
    }:
        errors.append("context 必须冻结无自动批准、订单和 broker 写入边界。")
    defined = {str(snapshot.get("id")), str(risk.get("id")), *issues}
    return issues, defined


def _validate_proposals(
    document: Mapping[str, object],
    risk_issues: Mapping[str, dict[str, object]],
    errors: list[str],
) -> tuple[dict[str, dict[str, object]], dict[str, dict[str, object]], set[str]]:
    if document.get("case_id") != CASE_ID:
        errors.append("proposals 的 case_id 不一致。")
    proposals = _index(
        _objects(document.get("proposals")), label="proposal", errors=errors
    )
    if Counter(str(item.get("status")) for item in proposals.values()) != Counter(
        {"partially_accepted": 1, "rejected": 1}
    ):
        errors.append("建议必须覆盖部分接受和整份拒绝。")
    items = _index(
        [
            item
            for proposal in proposals.values()
            for item in _objects(proposal.get("items"))
        ],
        label="proposal item",
        errors=errors,
    )
    if Counter(str(item.get("status")) for item in items.values()) != Counter(
        {"accepted": 1, "deferred": 1, "rejected": 2}
    ):
        errors.append("建议项必须精确覆盖接受、等待和两条拒绝路径。")
    for proposal in proposals.values():
        if (
            proposal.get("portfolio_snapshot_id") != "portfolio-snapshot-decision-001"
            or proposal.get("risk_snapshot_id") != "risk-snapshot-decision-001"
            or not _mapping(proposal.get("human_disposition")).get("actor")
        ):
            errors.append(f"{proposal.get('id')} 缺少冻结输入或人工处置。")
    accepted = items.get("proposal-item-sell-fund-001", {})
    if (
        accepted.get("status") != "accepted"
        or not accepted.get("expected_effect")
        or not accepted.get("uncertainties")
        or "risk-issue-theme-001" not in _strings(accepted.get("evidence_refs"))
    ):
        errors.append("接受的建议项必须保留风险证据、影响和不确定性。")
    deferred = items.get("proposal-item-buy-etf-001", {})
    if (
        deferred.get("status") != "deferred"
        or deferred.get("waiting_task_id") != "task-proposal-waiting-001"
        or not deferred.get("human_reason")
    ):
        errors.append("推迟建议项必须关联 WAITING_HUMAN Task 和人工理由。")
    for item_id in ("proposal-item-sell-manual-001", "proposal-item-add-fund-002"):
        item = items.get(item_id, {})
        if item.get("status") != "rejected" or not item.get("human_reason"):
            errors.append(f"{item_id} 必须保留业务拒绝和人工理由。")
        for evidence_id in _strings(item.get("evidence_refs")):
            if evidence_id.startswith("risk-issue-") and evidence_id not in risk_issues:
                errors.append(f"{item_id} 引用了未知风险问题。")
    return proposals, items, {*proposals, *items}


def _validate_decisions(
    document: Mapping[str, object],
    proposals: Mapping[str, dict[str, object]],
    proposal_items: Mapping[str, dict[str, object]],
    errors: list[str],
) -> tuple[dict[str, dict[str, object]], dict[str, dict[str, object]], set[str]]:
    if document.get("case_id") != CASE_ID:
        errors.append("decisions 的 case_id 不一致。")
    decisions = _index(
        _objects(document.get("decisions")), label="decision", errors=errors
    )
    if Counter(str(item.get("status")) for item in decisions.values()) != Counter(
        {"approved": 1, "rejected": 1}
    ):
        errors.append("Decision 必须精确覆盖人工批准和业务拒绝。")
    decision_items = _index(
        [
            item
            for decision in decisions.values()
            for item in _objects(decision.get("items"))
        ],
        label="decision item",
        errors=errors,
    )
    for decision in decisions.values():
        decision_id = str(decision.get("id"))
        if decision.get("proposal_id") not in proposals:
            errors.append(f"{decision_id} 引用了未知建议。")
        events = _objects(decision.get("audit_events"))
        statuses = [str(item.get("status")) for item in events]
        if statuses[:3] != ["draft", "in_review", "waiting_human"]:
            errors.append(f"{decision_id} 必须显式经过等待人工。")
        event_times = [
            _datetime(item.get("at"), label=f"{decision_id}.audit", errors=errors)
            for item in events
        ]
        valid_times = [item for item in event_times if item is not None]
        if len(valid_times) == len(event_times) and valid_times != sorted(valid_times):
            errors.append(f"{decision_id} 的审计事件时间必须递增。")
        if statuses and statuses[-1] != decision.get("status"):
            errors.append(f"{decision_id} 的审计终态与业务状态不一致。")
    approved = decisions.get("investment-decision-001", {})
    checklist = _mapping(approved.get("checklist"))
    action_list = _mapping(approved.get("action_list"))
    if (
        set(checklist.values()) != {True}
        or not approved.get("conflicting_evidence")
        or not approved.get("unknowns")
        or not _mapping(approved.get("human_approval")).get("reason")
        or action_list.get("creates_broker_request") is not False
        or action_list.get("requires_external_manual_execution") is not True
    ):
        errors.append(
            "批准 Decision 必须冻结证据、冲突、未知项、人工批准和手工执行边界。"
        )
    approved_item = decision_items.get("decision-item-sell-fund-001", {})
    if (
        approved_item.get("proposal_item_id") != "proposal-item-sell-fund-001"
        or proposal_items.get("proposal-item-sell-fund-001", {}).get("status")
        != "accepted"
    ):
        errors.append("批准 DecisionItem 必须来自已接受建议项。")
    rejected = decisions.get("investment-decision-rejected-002", {})
    if (
        rejected.get("items") != []
        or rejected.get("action_list") is not None
        or not _mapping(rejected.get("human_rejection")).get("reason")
    ):
        errors.append("被拒绝 Decision 不得产生 DecisionItem 或行动清单。")
    boundary = _mapping(document.get("decision_boundary"))
    if boundary != {
        "approved_decision_creates_order": False,
        "rejected_decision_creates_action": False,
        "completed_task_implies_approval": False,
    }:
        errors.append("Decision 必须禁止订单、拒绝后行动和 Task 状态越权。")
    return decisions, decision_items, {*decisions, *decision_items}


def _validate_executions(
    document: Mapping[str, object],
    decisions: Mapping[str, dict[str, object]],
    decision_items: Mapping[str, dict[str, object]],
    errors: list[str],
) -> tuple[dict[str, dict[str, object]], dict[str, dict[str, object]], set[str]]:
    if document.get("case_id") != CASE_ID:
        errors.append("executions 的 case_id 不一致。")
    records = _index(
        _objects(document.get("manual_execution_records")),
        label="manual execution record",
        errors=errors,
    )
    if set(records) != {"manual-execution-record-001"}:
        errors.append("手工执行记录必须精确覆盖已批准主路径。")
    record = records.get("manual-execution-record-001", {})
    if (
        record.get("decision_id") not in decisions
        or record.get("decision_item_id") not in decision_items
        or record.get("execution_channel") != "external_manual"
        or record.get("status") != "verified"
        or not record.get("recorded_by")
    ):
        errors.append("手工执行记录必须关联已批准 DecisionItem 并由用户录入。")
    executed_at = _datetime(
        record.get("executed_at"), label="manual_execution.executed_at", errors=errors
    )
    recorded_at = _datetime(
        record.get("recorded_at"), label="manual_execution.recorded_at", errors=errors
    )
    if (
        executed_at is not None
        and recorded_at is not None
        and recorded_at <= executed_at
    ):
        errors.append("手工执行 recorded_at 必须晚于外部 executed_at。")

    external_import = _mapping(document.get("external_fact_import"))
    if (
        external_import.get("source_type") != "offline_trade_file"
        or external_import.get("read_only") is not True
        or not SHA256_PATTERN.fullmatch(
            str(external_import.get("source_file_sha256", ""))
        )
        or not external_import.get("idempotency_key")
    ):
        errors.append("外部事实导入必须只读并冻结文件 hash 与幂等键。")
    facts = _index(
        _objects(external_import.get("facts")), label="external fact", errors=errors
    )
    if Counter(str(item.get("status")) for item in facts.values()) != Counter(
        {"confirmed": 1, "waiting_human": 1}
    ):
        errors.append("外部事实必须精确覆盖人工确认和等待人工。")
    confirmed = facts.get("external-trade-fact-001", {})
    if (
        confirmed.get("matched_decision_item_id") not in decision_items
        or not _mapping(confirmed.get("human_confirmation")).get("actor")
        or confirmed.get("apply_status") != "applied"
        or confirmed.get("application_effect") != "append_transaction_fact"
    ):
        errors.append("已确认外部事实必须人工匹配后追加交易事实。")
    waiting = facts.get("external-trade-fact-ambiguous-002", {})
    if (
        waiting.get("matched_decision_item_id") is not None
        or waiting.get("apply_status") != "not_applied"
        or waiting.get("application_effect") is not None
        or waiting.get("applied_at") is not None
        or not waiting.get("waiting_reason")
        or not waiting.get("next_action")
    ):
        errors.append("模糊外部事实必须等待人工且不得应用。")
    boundary = _mapping(document.get("execution_boundary"))
    if boundary != {
        "broker_api_requests": 0,
        "generated_orders": 0,
        "automatic_external_fact_confirmation": False,
        "automatic_unmatched_fact_application": False,
    }:
        errors.append("执行边界必须保持零 broker 请求、零订单和零自动事实确认。")
    return records, facts, {*records, *facts, str(external_import.get("id"))}


def _validate_reconciliation(
    document: Mapping[str, object],
    records: Mapping[str, dict[str, object]],
    facts: Mapping[str, dict[str, object]],
    errors: list[str],
) -> tuple[dict[str, dict[str, object]], set[str]]:
    if document.get("case_id") != CASE_ID:
        errors.append("reconciliation 的 case_id 不一致。")
    runs = _index(
        _objects(document.get("runs")), label="reconciliation run", errors=errors
    )
    if set(runs) != {"reconciliation-run-001"}:
        errors.append("对账必须精确覆盖主路径一条运行。")
    run = runs.get("reconciliation-run-001", {})
    if (
        run.get("status") != "completed_with_resolution"
        or run.get("manual_execution_record_id") not in records
        or run.get("external_trade_fact_id") not in facts
    ):
        errors.append("对账运行必须关联手工记录和已确认外部事实。")
    expected = _mapping(run.get("expected"))
    actual = _mapping(run.get("actual"))
    differences = _mapping(run.get("differences"))
    quantity_delta = _decimal(
        actual.get("quantity"), label="reconciliation.actual.quantity", errors=errors
    ) - _decimal(
        expected.get("quantity"),
        label="reconciliation.expected.quantity",
        errors=errors,
    )
    gross_delta = (
        _decimal(
            actual.get("price"), label="reconciliation.actual.price", errors=errors
        )
        - _decimal(
            expected.get("price"), label="reconciliation.expected.price", errors=errors
        )
    ) * _decimal(
        actual.get("quantity"), label="reconciliation.actual.quantity", errors=errors
    )
    fee_delta = _decimal(
        actual.get("fee"), label="reconciliation.actual.fee", errors=errors
    ) - _decimal(
        expected.get("fee"), label="reconciliation.expected.fee", errors=errors
    )
    if (
        quantity_delta
        != _decimal(
            differences.get("quantity"), label="difference.quantity", errors=errors
        )
        or gross_delta
        != _decimal(
            differences.get("gross_value"),
            label="difference.gross_value",
            errors=errors,
        )
        or fee_delta
        != _decimal(differences.get("fee"), label="difference.fee", errors=errors)
    ):
        errors.append("对账差异必须由计划与实际精确计算。")
    issues = _index(
        _objects(run.get("issues")), label="reconciliation issue", errors=errors
    )
    issue = issues.get("reconciliation-issue-cost-001", {})
    if (
        issue.get("status") != "resolved"
        or issue.get("resolution") != "accepted_external_fact"
        or not issue.get("resolved_by")
        or not _mapping(run.get("completion_confirmation")).get("actor")
    ):
        errors.append("对账差异必须由用户解决并确认完成。")
    blocked = _objects(document.get("blocked_facts"))
    if (
        len(blocked) != 1
        or blocked[0].get("external_trade_fact_id")
        != "external-trade-fact-ambiguous-002"
        or blocked[0].get("status") != "waiting_human"
        or blocked[0].get("reconciliation_status") != "not_started"
    ):
        errors.append("未确认外部事实必须阻断在对账之前。")
    recalculations = _index(
        _objects(document.get("recalculation_runs")),
        label="recalculation run",
        errors=errors,
    )
    if (
        {str(item.get("type")) for item in recalculations.values()}
        != {"portfolio", "performance", "risk"}
        or any(item.get("status") != "succeeded" for item in recalculations.values())
        or any(
            item.get("triggered_by") != "reconciliation-run-001"
            for item in recalculations.values()
        )
    ):
        errors.append("对账完成后必须触发组合、绩效和风险三类重算。")
    return runs, {*runs, *issues, *recalculations}


def _validate_review(
    document: Mapping[str, object],
    decisions: Mapping[str, dict[str, object]],
    reconciliation_runs: Mapping[str, dict[str, object]],
    errors: list[str],
) -> tuple[dict[str, dict[str, object]], dict[str, dict[str, object]], set[str]]:
    if document.get("case_id") != CASE_ID:
        errors.append("review 的 case_id 不一致。")
    reviews = _index(_objects(document.get("reviews")), label="review", errors=errors)
    actions = _index(
        _objects(document.get("improvement_actions")),
        label="improvement action",
        errors=errors,
    )
    review = reviews.get("decision-review-001", {})
    if (
        review.get("status") != "completed"
        or review.get("decision_id") not in decisions
        or "reconciliation-run-001"
        not in {
            evidence_id
            for finding in _objects(review.get("attribution_findings"))
            for evidence_id in _strings(finding.get("evidence_refs"))
        }
        or "reconciliation-run-001" not in reconciliation_runs
    ):
        errors.append("复盘必须关联已完成主 Decision 和对账证据。")
    cutoff = _datetime(
        review.get("knowledge_cutoff"), label="review.knowledge_cutoff", errors=errors
    )
    decision_time = _datetime(
        decisions.get("investment-decision-001", {}).get("decided_at"),
        label="decision.decided_at",
        errors=errors,
    )
    if cutoff is not None and decision_time is not None and cutoff != decision_time:
        errors.append("复盘 knowledge_cutoff 必须冻结在原决策时间。")
    if set(_strings(review.get("historical_snapshot_refs"))) != {
        "portfolio-snapshot-decision-001",
        "risk-snapshot-decision-001",
    }:
        errors.append("复盘必须引用当时可知的组合和风险快照。")
    plan = _mapping(review.get("plan_vs_actual"))
    expected_deltas = {
        "quantity_variance": _decimal(
            plan.get("actual_quantity"), label="review.actual_quantity", errors=errors
        )
        - _decimal(
            plan.get("planned_quantity"), label="review.planned_quantity", errors=errors
        ),
        "gross_value_variance": (
            _decimal(
                plan.get("actual_price"), label="review.actual_price", errors=errors
            )
            - _decimal(
                plan.get("planned_price"), label="review.planned_price", errors=errors
            )
        )
        * _decimal(
            plan.get("actual_quantity"), label="review.actual_quantity", errors=errors
        ),
        "fee_variance": _decimal(
            plan.get("actual_fee"), label="review.actual_fee", errors=errors
        )
        - _decimal(plan.get("planned_fee"), label="review.planned_fee", errors=errors),
    }
    for key, expected in expected_deltas.items():
        if _decimal(plan.get(key), label=f"review.{key}", errors=errors) != expected:
            errors.append(f"复盘 {key} 与计划/实际不一致。")
    risk_change = _mapping(review.get("risk_change"))
    if _decimal(
        risk_change.get("after_theme_weight"),
        label="review.after_theme_weight",
        errors=errors,
    ) - _decimal(
        risk_change.get("before_theme_weight"),
        label="review.before_theme_weight",
        errors=errors,
    ) != _decimal(risk_change.get("change"), label="review.risk_change", errors=errors):
        errors.append("复盘风险变化必须由前后快照精确计算。")
    findings = _objects(review.get("attribution_findings"))
    if {str(item.get("classification")) for item in findings} != {
        "effective_practice",
        "estimation_error",
    }:
        errors.append("复盘必须同时记录有效做法和估计错误。")
    if not _mapping(review.get("human_confirmation")).get("actor") or set(
        _strings(review.get("improvement_action_ids"))
    ) != set(actions):
        errors.append("复盘结论必须人工确认并关联改进行动。")
    action = actions.get("improvement-action-fee-model-001", {})
    if (
        action.get("status") != "open"
        or action.get("source_review_id") != "decision-review-001"
        or action.get("task_id") != "task-improvement-fee-model-001"
        or not action.get("next_action")
    ):
        errors.append("改进行动必须保持 open、回链复盘并创建 Task。")
    boundary = _mapping(document.get("review_boundary"))
    if boundary != {
        "uses_hindsight_data_to_rewrite_decision": False,
        "changes_original_decision": False,
        "automatically_executes_improvement_action": False,
    }:
        errors.append("复盘必须禁止后见之明改写和自动执行改进行动。")
    return reviews, actions, {*reviews, *actions}


def _validate_tasks(
    document: Mapping[str, object],
    known_object_ids: set[str],
    errors: list[str],
) -> tuple[dict[str, dict[str, object]], set[str]]:
    if document.get("case_id") != CASE_ID:
        errors.append("tasks 的 case_id 不一致。")
    tasks = _index(_objects(document.get("tasks")), label="task", errors=errors)
    if Counter(str(item.get("status")) for item in tasks.values()) != Counter(
        {"COMPLETED": 3, "WAITING_HUMAN": 2, "OPEN": 1}
    ):
        errors.append("Task 必须精确覆盖完成、等待人工和开放状态。")
    for task in tasks.values():
        task_id = str(task.get("id"))
        object_id = str(_mapping(task.get("business_object")).get("id", ""))
        if object_id not in known_object_ids:
            errors.append(f"{task_id} 引用了未知业务对象。")
        history = _strings(task.get("history"))
        if not history or history[-1] != task.get("status"):
            errors.append(f"{task_id} 的 history 终态与当前状态不一致。")
        if task.get("status") == "WAITING_HUMAN" and (
            not task.get("waiting_reason") or not task.get("next_action")
        ):
            errors.append(f"{task_id} 等待人工时必须提供原因和唯一下一步。")
    rejected_task = tasks.get("task-rejected-decision-002", {})
    if (
        rejected_task.get("status") != "COMPLETED"
        or rejected_task.get("completed_result") != "business_rejected"
    ):
        errors.append("业务拒绝 Task 必须完成但不能冒充业务批准。")
    boundary = _mapping(document.get("state_boundary"))
    if boundary != {
        "task_completed_implies_business_approved": False,
        "business_rejected_is_program_failed": False,
        "waiting_human_is_program_running": False,
    }:
        errors.append("Task、业务和 ProgramRun 状态边界不正确。")
    return tasks, set(tasks)


def _validate_expected(
    document: Mapping[str, object],
    *,
    risk_issues: Mapping[str, dict[str, object]],
    proposals: Mapping[str, dict[str, object]],
    proposal_items: Mapping[str, dict[str, object]],
    decisions: Mapping[str, dict[str, object]],
    records: Mapping[str, dict[str, object]],
    facts: Mapping[str, dict[str, object]],
    reconciliation_runs: Mapping[str, dict[str, object]],
    reconciliation_document: Mapping[str, object],
    reviews: Mapping[str, dict[str, object]],
    actions: Mapping[str, dict[str, object]],
    tasks: Mapping[str, dict[str, object]],
    known_ids: set[str],
    errors: list[str],
) -> None:
    if document.get("case_id") != CASE_ID:
        errors.append("expected contract 的 case_id 不一致。")
    actual_counts = {
        "risk_issues": len(risk_issues),
        "proposals": len(proposals),
        "proposal_items": len(proposal_items),
        "decisions": len(decisions),
        "approved_decisions": sum(
            item.get("status") == "approved" for item in decisions.values()
        ),
        "rejected_decisions": sum(
            item.get("status") == "rejected" for item in decisions.values()
        ),
        "manual_execution_records": len(records),
        "external_trade_facts": len(facts),
        "confirmed_external_facts": sum(
            item.get("status") == "confirmed" for item in facts.values()
        ),
        "waiting_external_facts": sum(
            item.get("status") == "waiting_human" for item in facts.values()
        ),
        "reconciliation_runs": len(reconciliation_runs),
        "recalculation_runs": len(
            _objects(reconciliation_document.get("recalculation_runs"))
        ),
        "reviews": len(reviews),
        "improvement_actions": len(actions),
        "tasks": len(tasks),
        "current_waiting_human_tasks": sum(
            item.get("status") == "WAITING_HUMAN" for item in tasks.values()
        ),
    }
    if dict(_mapping(document.get("expected_counts"))) != actual_counts:
        errors.append("expected_counts 与实际决策复盘图谱不一致。")
    traceability = _strings(document.get("traceability_path"))
    if not traceability or any(item not in known_ids for item in traceability):
        errors.append("主路径必须逐步追溯到风险、决策、执行、对账、复盘和 Task。")
    rejected = _mapping(document.get("rejected_path"))
    rejected_decision = decisions.get(str(rejected.get("decision_id", "")), {})
    if (
        rejected.get("proposal_id") not in proposals
        or rejected_decision.get("status") != "rejected"
        or rejected.get("creates_action_list") is not False
        or rejected.get("creates_execution") is not False
        or any(
            record.get("decision_id") == rejected.get("decision_id")
            for record in records.values()
        )
    ):
        errors.append("被拒绝路径不得产生行动清单或执行事实。")
    waiting_paths = _objects(document.get("waiting_paths"))
    if {
        (str(item.get("object_id")), str(item.get("task_id"))) for item in waiting_paths
    } != {
        ("proposal-item-buy-etf-001", "task-proposal-waiting-001"),
        ("external-trade-fact-ambiguous-002", "task-external-fact-waiting-002"),
    } or any(item.get("next_action_required") is not True for item in waiting_paths):
        errors.append("waiting_paths 必须覆盖建议和外部事实两类人工等待。")
    if _mapping(document.get("hard_boundaries")) != {
        "broker_api_requests": 0,
        "generated_orders": 0,
        "automatic_approvals": 0,
        "automatic_external_fact_applications": 0,
        "hindsight_rewrites": 0,
    }:
        errors.append("hard boundaries 必须保持全部高风险自动化为零。")


def validate(fixture_root: Path) -> list[str]:
    """返回决策复盘 fixture 契约错误；空列表表示通过。"""

    errors: list[str] = []
    manifest = _load_json(fixture_root / "fixture-manifest.json", errors)
    if (
        manifest.get("fixture_id") != "fixture-decision-review-v1"
        or manifest.get("synthetic") is not True
        or manifest.get("contains_personal_data") is not False
        or manifest.get("contains_real_market_data") is not False
        or manifest.get("contains_broker_credentials") is not False
        or manifest.get("license") != "CC0-1.0"
        or manifest.get("target_contract_status") != "REFERENCE_OS_P04_P05"
    ):
        errors.append("manifest 必须声明稳定 fixture、合成、脱敏、无 broker 凭证和参考契约。")
    _validate_files(fixture_root, manifest, errors)

    context = _load_json(fixture_root / "context.json", errors)
    proposal_document = _load_json(fixture_root / "proposals.json", errors)
    decision_document = _load_json(fixture_root / "decisions.json", errors)
    execution_document = _load_json(fixture_root / "executions.json", errors)
    reconciliation_document = _load_json(fixture_root / "reconciliation.json", errors)
    review_document = _load_json(fixture_root / "review.json", errors)
    task_document = _load_json(fixture_root / "tasks.json", errors)
    expected_document = _load_json(fixture_root / "expected-contract.json", errors)
    documents = [
        manifest,
        context,
        proposal_document,
        decision_document,
        execution_document,
        reconciliation_document,
        review_document,
        task_document,
        expected_document,
    ]
    forbidden = [
        item for document in documents for item in _find_forbidden_keys(document)
    ]
    if forbidden:
        errors.append(f"决策复盘样本包含禁止字段：{'、'.join(sorted(forbidden))}。")

    risk_issues, known_ids = _validate_context(context, errors)
    proposals, proposal_items, proposal_ids = _validate_proposals(
        proposal_document, risk_issues, errors
    )
    known_ids.update(proposal_ids)
    decisions, decision_items, decision_ids = _validate_decisions(
        decision_document, proposals, proposal_items, errors
    )
    known_ids.update(decision_ids)
    records, facts, execution_ids = _validate_executions(
        execution_document, decisions, decision_items, errors
    )
    known_ids.update(execution_ids)
    reconciliation_runs, reconciliation_ids = _validate_reconciliation(
        reconciliation_document, records, facts, errors
    )
    known_ids.update(reconciliation_ids)
    reviews, actions, review_ids = _validate_review(
        review_document, decisions, reconciliation_runs, errors
    )
    known_ids.update(review_ids)
    tasks, task_ids = _validate_tasks(task_document, known_ids, errors)
    known_ids.update(task_ids)
    _validate_expected(
        expected_document,
        risk_issues=risk_issues,
        proposals=proposals,
        proposal_items=proposal_items,
        decisions=decisions,
        records=records,
        facts=facts,
        reconciliation_runs=reconciliation_runs,
        reconciliation_document=reconciliation_document,
        reviews=reviews,
        actions=actions,
        tasks=tasks,
        known_ids=known_ids,
        errors=errors,
    )

    readme = (fixture_root / "README.md").read_text(encoding="utf-8")
    for phrase in (
        "WAITING_HUMAN",
        "批准 Decision 仅产生可读手工行动清单，不生成券商 API 请求",
        "明确被拒绝",
        "没有应用",
        "当时可知",
        "Task 完成不等于业务批准",
        "CC0-1.0",
    ):
        if phrase not in readme:
            errors.append(f"README 缺少关键决策复盘语义：{phrase}。")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--fixture-root",
        type=Path,
        default=(
            Path(__file__).resolve().parents[1]
            / "apps/api/tests/fixtures/wealth_os/decision_review"
        ),
    )
    args = parser.parse_args()
    errors = validate(args.fixture_root.resolve())
    if errors:
        print("WealthOS 决策复盘样本校验失败：", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        return 1
    print(
        "WealthOS 决策复盘样本校验通过：风险、人工决策、外部执行、对账和复盘均可追溯。"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
