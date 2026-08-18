#!/usr/bin/env python3
"""校验 M6.1 只读盘点证据、源码保护和固定 hash。"""

from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "docs/project/evidence/m6-1/evidence-manifest.json"
PREFLIGHT = ROOT / "docs/project/evidence/m6-1/2026-08-15-local-preflight.json"
GREENFIELD = ROOT / "docs/project/evidence/m6-1/2026-08-18-greenfield-decision.json"
SCHEMA = ROOT / "docs/project/schemas/wealth-quant-migration-readonly-inventory-v1.schema.json"
COLLECTOR = ROOT / "apps/api/app/infrastructure/wealth_quant/migration_inventory.py"
EXPECTED_PATHS = {
    "apps/api/app/infrastructure/wealth_quant/migration_inventory.py",
    "apps/api/app/cli/wealth_quant_migration_inventory.py",
    "apps/api/tests/test_wealth_quant_migration_readonly_inventory.py",
    "docs/project/schemas/wealth-quant-migration-readonly-inventory-v1.schema.json",
    "docs/project/evidence/m6-1/2026-08-15-local-preflight.json",
    "docs/project/evidence/m6-1/2026-08-18-greenfield-decision.json",
}
FORBIDDEN_SOURCE_MARKERS = {
    ".put_object(",
    ".delete_object(",
    ".upload_file(",
    ".create_bucket(",
    "INSERT INTO",
    "UPDATE ",
    "DELETE FROM",
    "CREATE TABLE",
    "DROP TABLE",
    "TRUNCATE ",
}


def _load(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"{path.relative_to(ROOT)} 顶层必须是对象。")
    return value


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def validate() -> list[str]:
    errors: list[str] = []
    try:
        manifest = _load(MANIFEST)
        preflight = _load(PREFLIGHT)
        schema = _load(SCHEMA)
        greenfield = _load(GREENFIELD)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        return [f"M6.1 证据输入无效：{exc}"]

    if manifest.get("schema_version") != "wealth-os.m6-1-evidence-manifest/v1":
        errors.append("M6.1 evidence manifest schema_version 无效。")
    if manifest.get("status") != "NOT_APPLICABLE_GREENFIELD":
        errors.append("已确认仅 development 时 M6.1 必须为 NOT_APPLICABLE_GREENFIELD。")
    if manifest.get("production_report") is not None:
        errors.append("当前 manifest 不得冒充 production 报告。")
    if manifest.get("production_measurement_complete") is not False:
        errors.append("当前 manifest 必须明确 production_measurement_complete=false。")
    if manifest.get("external_state_changed") is not False:
        errors.append("本机 M6.1 证据必须声明 external_state_changed=false。")
    if manifest.get("database_or_object_writes") is not False:
        errors.append("本机 M6.1 证据必须声明 database_or_object_writes=false。")

    artifacts = manifest.get("artifacts")
    if not isinstance(artifacts, list):
        errors.append("M6.1 evidence manifest artifacts 必须是数组。")
        artifacts = []
    paths: list[str] = []
    for item in artifacts:
        if not isinstance(item, dict):
            errors.append("M6.1 artifact 必须是对象。")
            continue
        relative = item.get("path")
        digest = item.get("sha256")
        if not isinstance(relative, str) or relative not in EXPECTED_PATHS:
            errors.append(f"M6.1 artifact 路径未登记：{relative}。")
            continue
        paths.append(relative)
        path = ROOT / relative
        if not path.is_file():
            errors.append(f"M6.1 artifact 不存在：{relative}。")
        elif not isinstance(digest, str) or _sha256(path) != digest:
            errors.append(f"M6.1 artifact hash 漂移：{relative}。")
    if set(paths) != EXPECTED_PATHS or len(paths) != len(set(paths)):
        errors.append("M6.1 artifact 必须完整、唯一覆盖固定六项证据。")

    decision_reference = manifest.get("greenfield_decision")
    if not isinstance(decision_reference, dict):
        errors.append("M6.1 manifest 缺少 greenfield_decision。")
    else:
        if decision_reference.get("path") != GREENFIELD.relative_to(ROOT).as_posix():
            errors.append("M6.1 greenfield_decision 路径无效。")
        if decision_reference.get("sha256") != _sha256(GREENFIELD):
            errors.append("M6.1 greenfield_decision hash 漂移。")

    expected_greenfield = {
        "schema_version": "wealth-os.m6-1-greenfield-decision/v1",
        "assertion_basis": "owner_confirmation",
        "deployment_lifecycle": "development_only",
        "production_ever_deployed": False,
        "staging_ever_deployed": False,
        "production_database_exists": False,
        "production_object_storage_exists": False,
        "production_inventory_applicable": False,
        "production_backup_applicable": False,
        "production_soak_applicable": False,
        "external_state_changed": False,
        "database_or_object_writes": False,
        "local_development_data_disposition": "KEEP",
    }
    for key, expected in expected_greenfield.items():
        if greenfield.get(key) != expected:
            errors.append(f"M6.1 greenfield 决策字段无效：{key}。")
    if greenfield.get("deployed_environments") != ["development"]:
        errors.append("M6.1 greenfield 只能登记 development 环境。")

    if preflight.get("status") != "BLOCKED_NO_TARGET":
        errors.append("本机 preflight 必须保持 BLOCKED_NO_TARGET。")
    if preflight.get("environment") != "development":
        errors.append("本机 preflight 必须明确 environment=development。")
    if preflight.get("secret_values_emitted") is not False:
        errors.append("本机 preflight 必须明确不输出 secret。")
    if preflight.get("database", {}).get("configured") is not False:
        errors.append("本机 preflight 不得声称配置了 production PostgreSQL。")
    if preflight.get("object_storage", {}).get("configured") is not False:
        errors.append("本机 preflight 不得声称配置了 production 对象存储。")

    if schema.get("$schema") != "https://json-schema.org/draft/2020-12/schema":
        errors.append("M6.1 report Schema 必须使用 JSON Schema Draft 2020-12。")
    if schema.get("properties", {}).get("mode", {}).get("const") != "FORCED_READ_ONLY":
        errors.append("M6.1 report Schema 必须固定 mode=FORCED_READ_ONLY。")

    source = COLLECTOR.read_text(encoding="utf-8")
    for marker in sorted(FORBIDDEN_SOURCE_MARKERS):
        if marker in source:
            errors.append(f"M6.1 采集器出现写入原语：{marker}。")
    for marker in (
        "default_transaction_read_only=on",
        '"s3_operations": ["ListObjectsV2", "GetObject"]',
        '"s3_write_operations": []',
        '"orphan_candidates_are_deletion_authority": False',
    ):
        if marker not in source:
            errors.append(f"M6.1 采集器缺少保护标记：{marker}。")
    if re.search(r"print\([^\n]*(secret|password|token)", source, re.IGNORECASE):
        errors.append("M6.1 采集器疑似直接输出 secret/password/token。")
    return errors


def main() -> int:
    errors = validate()
    if errors:
        print("M6.1 只读盘点证据校验失败：", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        return 1
    print(
        "M6.1 证据校验通过：固定六项 hash，当前为 development-only "
        "NOT_APPLICABLE_GREENFIELD；首次非开发部署前必须重新盘点。"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
