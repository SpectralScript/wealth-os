#!/usr/bin/env python3
"""校验当前遗留执行数据处置清单的覆盖、外键和授权边界。"""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import re
import sys
from collections import Counter
from collections.abc import Mapping, Sequence
from pathlib import Path

EXPECTED_CLASSIFICATIONS = {"KEEP", "ISOLATE", "MIGRATE", "DELETE_CANDIDATE"}
EXPECTED_GROUPS = {
    "LEG-DATA-001": {"broker_credentials"},
    "LEG-DATA-002": {
        "broker_connections",
        "broker_account_bindings",
        "broker_safety_switches",
        "broker_shadow_observations",
        "broker_live_admissions",
    },
    "LEG-DATA-003": {"order_plans", "orders", "trades", "broker_order_events"},
    "LEG-DATA-004": {
        "fx_conversion_plans",
        "fx_conversion_executions",
        "fx_conversion_submissions",
        "fx_conversion_broker_events",
    },
    "LEG-DATA-005": {
        "target_portfolios",
        "target_positions",
        "target_position_factor_exposures",
        "target_strategy_contributions",
        "rebalance_proposals",
        "rebalance_legs",
        "rebalance_fx_requirements",
        "rebalance_adjustments",
    },
    "LEG-DATA-006": {"reconciliation_runs", "reconciliation_issues"},
    "LEG-DATA-007": {"broker_statement_imports", "broker_statement_entries"},
}
EXPECTED_PROTECTED_DEPENDENTS = {
    "audit_logs",
    "cash_movements",
    "positions",
    "position_lots",
    "trade_lot_allocations",
    "corporate_action_entitlements",
    "corporate_action_ledger_events",
    "corporate_action_lot_allocations",
    "corporate_action_broker_settlements",
}
EXPECTED_FX_DANGEROUS_STATUSES = {
    "pending_submission",
    "submission_unknown",
    "confirmation_pending",
    "submitted",
    "awaiting_settlement",
    "confirmation_required",
    "reconciliation_required",
    "failed",
}
EXPECTED_ACTIVE_ORDER_STATUSES = {
    "pending_submit",
    "submitted",
    "partially_filled",
    "cancel_pending",
}
REQUIRED_TABLE_FIELDS = {
    "id",
    "legacy_data_id",
    "table",
    "model",
    "source",
    "disposition",
    "state_rules",
    "foreign_keys",
    "write_set",
    "read_set",
    "retention",
    "backup",
    "rollback",
    "migration_target",
    "delete_candidate_fields",
}
REQUIRED_SOURCE_FIELDS = {
    "id",
    "path",
    "disposition",
    "rationale",
    "stop_condition",
}
ID_PATTERN = re.compile(r"LEG-DISP-(\d{3})$")
SOURCE_ID_PATTERN = re.compile(r"LEG-SRC-DISP-(\d{3})$")
DELETED_EXTERNAL_EXECUTION_SOURCES = {
    "apps/api/app/connectors/ibkr_agent.py",
    "apps/api/app/orders/fx_connector.py",
    "apps/api/app/api/v1/brokers.py",
    "apps/api/app/services/broker_credentials.py",
    "apps/api/app/services/broker_admissions.py",
    "apps/api/app/services/broker_fx_conversions.py",
    "apps/api/app/workers/broker_tasks.py",
    "apps/api/app/services/broker_accounts.py",
    "apps/api/app/services/broker_safety.py",
}


def _snapshot(root: Path, files: Sequence[str]) -> str:
    digest = hashlib.sha256()
    for relative in sorted(files):
        path = root / relative
        digest.update(relative.encode("utf-8"))
        digest.update(b"\0")
        digest.update(hashlib.sha256(path.read_bytes()).hexdigest().encode("ascii"))
        digest.update(b"\n")
    return digest.hexdigest()


def _literal_string(node: ast.AST | None) -> str | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    return None


def _class_contract(source: str, model_name: str) -> tuple[str | None, set[str]]:
    tree = ast.parse(source)
    for node in tree.body:
        if not isinstance(node, ast.ClassDef) or node.name != model_name:
            continue
        table_name: str | None = None
        foreign_keys: set[str] = set()
        for child in node.body:
            if isinstance(child, ast.Assign) and any(
                isinstance(target, ast.Name) and target.id == "__tablename__"
                for target in child.targets
            ):
                table_name = _literal_string(child.value)
            if not isinstance(child, ast.AnnAssign) or not isinstance(child.target, ast.Name):
                continue
            for call in ast.walk(child.value) if child.value is not None else []:
                if not isinstance(call, ast.Call):
                    continue
                function_name = (
                    call.func.id
                    if isinstance(call.func, ast.Name)
                    else call.func.attr
                    if isinstance(call.func, ast.Attribute)
                    else ""
                )
                if function_name != "ForeignKey" or not call.args:
                    continue
                target = _literal_string(call.args[0])
                if target is None:
                    continue
                ondelete = next(
                    (
                        _literal_string(keyword.value)
                        for keyword in call.keywords
                        if keyword.arg == "ondelete"
                    ),
                    None,
                )
                foreign_keys.add(
                    f"{child.target.id}->{target}:{ondelete or 'NO ACTION'}"
                )
        return table_name, foreign_keys
    return None, set()


def _as_mapping(value: object) -> Mapping[str, object]:
    return value if isinstance(value, dict) else {}


def _as_string_set(value: object) -> set[str]:
    if not isinstance(value, list):
        return set()
    return {item for item in value if isinstance(item, str)}


def validate(root: Path, manifest_path: Path) -> list[str]:
    errors: list[str] = []
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return [f"无法读取遗留执行处置清单：{exc}。"]
    if not isinstance(manifest, dict):
        return ["遗留执行处置清单顶层必须是对象。"]

    if (
        manifest.get("version") != 1
        or manifest.get("record_id") != "legacy-execution-disposition-v1"
    ):
        errors.append("处置清单必须声明 version=1 和稳定 record_id。")
    if _as_string_set(manifest.get("classifications")) != EXPECTED_CLASSIFICATIONS:
        errors.append("四类处置必须精确覆盖 KEEP/ISOLATE/MIGRATE/DELETE_CANDIDATE。")

    document_value = manifest.get("document")
    document = root / str(document_value)
    document_text = ""
    if not document.is_file():
        errors.append(f"处置说明文档不存在：{document_value}。")
    else:
        document_text = document.read_text(encoding="utf-8")

    snapshot = _as_mapping(manifest.get("source_snapshot"))
    snapshot_files = sorted(_as_string_set(snapshot.get("files")))
    if not snapshot_files or any(not (root / item).is_file() for item in snapshot_files):
        errors.append("来源快照文件为空或存在缺失文件。")
    elif snapshot.get("sha256") != _snapshot(root, snapshot_files):
        errors.append("来源模型快照已漂移，请重新审计表和外键。")

    authorization = _as_mapping(manifest.get("destruction_authorization"))
    if authorization.get("required") is not True:
        errors.append("销毁边界必须要求用户明确批准。")
    if authorization.get("automatic_deletion_allowed") is not False:
        errors.append("处置清单不得允许自动删除。")
    authorization_conditions = authorization.get("conditions")
    if not isinstance(authorization_conditions, list) or len(
        authorization_conditions
    ) < 6:
        errors.append("销毁边界缺少备份、核对、恢复和观察条件。")

    retention = _as_mapping(manifest.get("retention_policies"))
    backups = _as_mapping(manifest.get("backup_policies"))
    rollbacks = _as_mapping(manifest.get("rollback_policies"))
    path_sets = _as_mapping(manifest.get("path_sets"))
    source_values = manifest.get("source_dispositions")
    sources = (
        [item for item in source_values if isinstance(item, dict)]
        if isinstance(source_values, list)
        else []
    )
    source_ids = [str(item.get("id", "")) for item in sources]
    source_paths = [str(item.get("path", "")) for item in sources]
    expected_source_ids = {
        f"LEG-SRC-DISP-{index:03d}" for index in range(1, 29)
    }
    if set(source_ids) != expected_source_ids or any(
        SOURCE_ID_PATTERN.fullmatch(item) is None for item in source_ids
    ):
        errors.append("源码处置 ID 必须连续覆盖 LEG-SRC-DISP-001..028。")
    for label, values in (("源码处置 ID", source_ids), ("源码路径", source_paths)):
        duplicates = sorted(
            item for item, count in Counter(values).items() if count > 1
        )
        if duplicates:
            errors.append(f"{label}重复：{'、'.join(duplicates)}。")
    path_set_sources = {
        item.split("（", 1)[0]
        for values in path_sets.values()
        if isinstance(values, list)
        for item in values
        if isinstance(item, str)
    }
    required_external_sources = {
        "apps/api/app/connectors/ibkr_agent.py",
        "apps/api/app/orders/fx_connector.py",
    }
    if set(source_paths) != path_set_sources | required_external_sources:
        errors.append("源码处置必须覆盖全部读写路径和两条真实 FX connector。")
    source_dispositions: set[str] = set()
    for item in sources:
        source_path = str(item.get("path", ""))
        missing = sorted(REQUIRED_SOURCE_FIELDS - set(item))
        if missing:
            errors.append(f"{source_path} 缺少源码处置字段：{'、'.join(missing)}。")
            continue
        disposition = str(item["disposition"])
        source_dispositions.add(disposition)
        if disposition not in EXPECTED_CLASSIFICATIONS:
            errors.append(f"{source_path} 使用未知源码处置：{disposition}。")
        if not item["rationale"] or not item["stop_condition"]:
            errors.append(f"{source_path} 缺少处置理由或停止条件。")
        source_exists = (root / source_path).is_file()
        if source_path in DELETED_EXTERNAL_EXECUTION_SOURCES:
            if source_exists:
                errors.append(f"已批准删除的外部执行源码不得重新出现：{source_path}。")
        elif not source_exists:
            errors.append(f"应保留的源码处置路径不存在：{source_path}。")
        if source_path not in document_text:
            errors.append(f"处置说明文档未覆盖源码：{source_path}。")
    if source_dispositions != EXPECTED_CLASSIFICATIONS:
        errors.append("28 个源码路径必须实际使用全部四类处置。")
    state_rules_list = manifest.get("state_rules")
    state_rules = {
        str(item.get("id")): item
        for item in state_rules_list
        if isinstance(item, dict) and item.get("id")
    } if isinstance(state_rules_list, list) else {}
    for rule_id, rule in state_rules.items():
        if not all(rule.get(field) for field in ("predicate", "action", "stop_condition")):
            errors.append(f"状态规则 {rule_id} 缺少 predicate/action/stop_condition。")

    groups_value = manifest.get("groups")
    actual_groups: dict[str, set[str]] = {}
    if isinstance(groups_value, list):
        for group in groups_value:
            if not isinstance(group, dict):
                continue
            group_id = str(group.get("legacy_data_id", ""))
            if group_id in actual_groups:
                errors.append(f"数据组重复：{group_id}。")
            actual_groups[group_id] = _as_string_set(group.get("tables"))
    if actual_groups != EXPECTED_GROUPS:
        errors.append("LEG-DATA-001..007 的逐表覆盖与审计输入不一致。")

    tables_value = manifest.get("tables")
    tables = (
        [item for item in tables_value if isinstance(item, dict)]
        if isinstance(tables_value, list)
        else []
    )
    ids = [str(item.get("id", "")) for item in tables]
    table_names = [str(item.get("table", "")) for item in tables]
    for label, values in (("处置 ID", ids), ("表", table_names)):
        duplicates = sorted(item for item, count in Counter(values).items() if count > 1)
        if duplicates:
            errors.append(f"{label}重复：{'、'.join(duplicates)}。")
    expected_ids = {f"LEG-DISP-{index:03d}" for index in range(1, 27)}
    if set(ids) != expected_ids or any(
        ID_PATTERN.fullmatch(item) is None for item in ids
    ):
        errors.append("处置 ID 必须连续覆盖 LEG-DISP-001..026。")
    expected_tables = set().union(*EXPECTED_GROUPS.values())
    if set(table_names) != expected_tables:
        errors.append("逐表处置必须精确覆盖 LEG-DATA-001..007 的 26 张表。")

    dispositions: set[str] = set()
    for item in tables:
        table_name = str(item.get("table", ""))
        missing = sorted(REQUIRED_TABLE_FIELDS - set(item))
        if missing:
            errors.append(f"{table_name} 缺少字段：{'、'.join(missing)}。")
            continue
        group_id = str(item["legacy_data_id"])
        if table_name not in EXPECTED_GROUPS.get(group_id, set()):
            errors.append(f"{table_name} 的 {group_id} 归属不正确。")
        disposition = str(item["disposition"])
        dispositions.add(disposition)
        if disposition not in EXPECTED_CLASSIFICATIONS:
            errors.append(f"{table_name} 使用未知处置：{disposition}。")
        for field, registry in (
            ("retention", retention),
            ("backup", backups),
            ("rollback", rollbacks),
            ("write_set", path_sets),
            ("read_set", path_sets),
        ):
            if item[field] not in registry:
                errors.append(f"{table_name} 引用了未知 {field}：{item[field]}。")
        rule_refs = _as_string_set(item["state_rules"])
        if not rule_refs or not rule_refs <= set(state_rules):
            errors.append(f"{table_name} 的状态规则为空或未登记。")
        source_file = root / str(item["source"])
        if not source_file.is_file():
            errors.append(f"{table_name} 的模型来源不存在：{item['source']}。")
            continue
        source = source_file.read_text(encoding="utf-8")
        actual_table, actual_foreign_keys = _class_contract(source, str(item["model"]))
        if actual_table != table_name:
            errors.append(f"{item['model']} 未声明目标表 {table_name}。")
        if _as_string_set(item["foreign_keys"]) != actual_foreign_keys:
            errors.append(f"{table_name} 的外键清单与 ORM 不一致。")
        if table_name not in document_text:
            errors.append(f"处置说明文档未覆盖表：{table_name}。")
    if dispositions != EXPECTED_CLASSIFICATIONS:
        errors.append("26 张表必须实际使用全部四类处置。")

    protected = manifest.get("protected_dependents")
    protected_tables = {
        str(item.get("table"))
        for item in protected
        if isinstance(item, dict) and item.get("reason")
    } if isinstance(protected, list) else set()
    if protected_tables != EXPECTED_PROTECTED_DEPENDENTS:
        errors.append("受保护的成交/现金/持仓/公司行动/审计依赖表不完整。")

    audit = _as_mapping(manifest.get("runtime_audit_requirements"))
    if _as_string_set(audit.get("dangerous_fx_statuses")) != EXPECTED_FX_DANGEROUS_STATUSES:
        errors.append("危险 FX submission 状态覆盖不完整。")
    if _as_string_set(audit.get("active_order_statuses")) != EXPECTED_ACTIVE_ORDER_STATUSES:
        errors.append("活动订单状态覆盖不完整。")
    forbidden = _as_string_set(audit.get("forbidden_output_fields"))
    if not {"encrypted_secret_ref", "token", "password", "raw_payload"} <= forbidden:
        errors.append("只读审计输出的敏感字段禁集不完整。")
    return errors


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--repository-root",
        type=Path,
        default=Path(__file__).resolve().parents[1],
    )
    parser.add_argument(
        "--manifest",
        type=Path,
        default=Path("docs/project/wealth-os-legacy-execution-disposition.json"),
    )
    parser.add_argument(
        "--print-source-snapshot",
        action="store_true",
        help="输出当前五份 ORM 来源的聚合 SHA-256。",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    root = args.repository_root.resolve()
    manifest_path = args.manifest if args.manifest.is_absolute() else root / args.manifest
    errors = validate(root, manifest_path)
    if args.print_source_snapshot:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        files = sorted(_as_string_set(_as_mapping(manifest["source_snapshot"]).get("files")))
        print(_snapshot(root, files))
    if errors:
        print("WealthOS 遗留执行最终处置清单校验失败：", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        return 1
    print(
        "WealthOS 遗留执行最终处置清单校验通过："
        "7 组数据、26 张表、28 个源码路径、4 类处置和 9 张受保护依赖表均已覆盖。"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
