#!/usr/bin/env python3
"""校验 M6.5 清理台账、当前阻断和只读实现边界。"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, cast

from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[1]
API_ROOT = ROOT / "apps/api"
MANIFEST = ROOT / "docs/project/wealth-quant-m6-5-retirement-manifest.json"
SCHEMA = ROOT / "docs/project/schemas/wealth-quant-retirement-manifest-v1.schema.json"
M6_1_EVIDENCE = ROOT / "docs/project/evidence/m6-1/evidence-manifest.json"
APPLICATION = API_ROOT / "app/application/quant_retirement.py"
CLI = API_ROOT / "app/cli/wealth_quant_retirement.py"
FORBIDDEN_DESTRUCTIVE_MARKERS = (
    ".delete_object(",
    ".unlink(",
    "delete from",
    "drop table",
    "shutil.rmtree",
    "truncate table",
)


def _load(path: Path) -> dict[str, Any]:
    value: object = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"{path.relative_to(ROOT)} 顶层必须是对象。")
    return cast(dict[str, Any], value)


def validate() -> list[str]:
    errors: list[str] = []
    try:
        manifest = _load(MANIFEST)
        schema = _load(SCHEMA)
        m6_1 = _load(M6_1_EVIDENCE)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        return [f"M6.5 输入无效：{exc}"]

    for error in Draft202012Validator(schema).iter_errors(manifest):
        errors.append(f"manifest Schema 失败：{error.json_path} {error.message}")

    if m6_1.get("status") != "NOT_APPLICABLE_GREENFIELD":
        errors.append("development-only 基线要求 M6.1 为 NOT_APPLICABLE_GREENFIELD。")
    if manifest.get("phase_status") != "COMPLETE":
        errors.append("绿地边界重审后 M6.5 必须为 COMPLETE。")
    if manifest.get("production_cleanup_executed") is not False:
        errors.append("当前不得声称已执行 production cleanup。")
    if manifest.get("database_or_object_writes") is not False:
        errors.append("当前 M6.5 不得执行数据库或对象写入。")

    targets = cast(list[dict[str, Any]], manifest.get("targets", []))
    ids = [str(item.get("target_id")) for item in targets]
    if len(ids) != len(set(ids)):
        errors.append("M6.5 target_id 必须唯一。")
    if len(targets) != 10:
        errors.append(f"M6.5 必须完整登记 10 个目标组，当前为 {len(targets)}。")

    retired_count = 0
    retained_count = 0
    for target in targets:
        target_id = str(target.get("target_id"))
        kind = target.get("kind")
        disposition = target.get("disposition")
        locations = cast(list[str], target.get("locations", []))
        evidence = cast(dict[str, Any], target.get("evidence", {}))

        if disposition == "retired":
            retired_count += 1
            for location in locations:
                if (ROOT / location).exists():
                    errors.append(f"{target_id} 声称 retired 但路径仍存在：{location}。")
        elif disposition == "keep":
            retained_count += 1
            if kind in {"code", "migration_history"}:
                for location in locations:
                    if not (ROOT / location).exists():
                        errors.append(f"{target_id} 平台保留路径不得缺失：{location}。")

        if disposition == "delete_after_cutover":
            errors.append(f"绿地边界重审后不得保留宽泛删除候选：{target_id}。")

        if evidence.get("m6_1_status") != "NOT_APPLICABLE_GREENFIELD":
            errors.append(f"{target_id} 未绑定 greenfield M6.1 状态。")
        if evidence.get("greenfield_decision_hash") != (
            "sha256:f78d1570ddae4276f2227111df627bb2f2c68630afb3e40e9c62bc01745698a4"
        ):
            errors.append(f"{target_id} greenfield 决策 hash 无效。")

        if kind == "migration_history":
            if disposition != "keep" or target.get("preserve_migration_history") is not True:
                errors.append("Alembic migration history 必须永久 KEEP。")

        for reference in cast(list[dict[str, str]], target.get("reference_evidence", [])):
            path = ROOT / reference["path"]
            if not path.is_file():
                errors.append(f"{target_id} 引用证据文件不存在：{reference['path']}。")
                continue
            if reference["marker"] not in path.read_text(encoding="utf-8"):
                errors.append(
                    f"{target_id} 引用证据漂移：{reference['path']} 缺少 "
                    f"{reference['marker']}。"
                )

    if retired_count != 3:
        errors.append(f"源码物理收口后应有 3 个 retired 目标组，当前为 {retired_count}。")
    if retained_count != 7:
        errors.append(f"平台边界与待执行数据清理应保留 7 个目标组，当前为 {retained_count}。")

    for source_path in (APPLICATION, CLI):
        source = source_path.read_text(encoding="utf-8").lower()
        for marker in FORBIDDEN_DESTRUCTIVE_MARKERS:
            if marker in source:
                errors.append(f"M6.5 只读实现出现破坏性原语：{source_path.name}:{marker}。")
    cli_source = CLI.read_text(encoding="utf-8")
    if 'choices=("plan",)' not in cli_source:
        errors.append("M6.5 CLI 当前只能暴露 plan，不能暴露 apply/delete。")
    gateway_source = (API_ROOT / "app/infrastructure/wealth_quant/gateway.py").read_text(
        encoding="utf-8"
    )
    if "class WealthQuantGateway(QuantGateway)" not in gateway_source:
        errors.append("M6.5 缺少 WealthOS 到 WealthQuant 的单向适配边界。")
    return errors


def main() -> int:
    errors = validate()
    if errors:
        print("WealthQuant M6.5 清理门禁校验失败：", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        return 1
    print(
        "WealthQuant M6.5 绿地清理门禁通过：10 个目标组已登记，"
        "3 组已退役、7 组按平台边界或待执行数据清理保留、0 组阻断；"
        "未执行 production 数据库或对象写入。"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
