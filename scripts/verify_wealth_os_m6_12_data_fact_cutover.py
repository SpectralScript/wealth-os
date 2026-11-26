#!/usr/bin/env python3
"""验证 M6.12 L1—L4 数据事实已单向切到 WealthQuant。"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    errors: list[str] = []
    manifest = json.loads(
        (ROOT / "apps/api/openapi-schema-manifest.json").read_text(encoding="utf-8")
    )
    paths = set(manifest.get("paths", {}))
    retired_paths = {
        "/api/v1/data/standard-items/{item_code}/read",
        "/api/v1/data/standard-items/{item_code}/partitions",
        "/api/v1/data/standard-items/{item_code}/live",
    }
    required_paths = {
        "/api/v1/data/standard-items",
        "/api/v1/data/sources",
        "/api/v1/quant/data/read",
        "/api/v1/quant/data/snapshots",
        "/api/v1/quant/jobs",
        "/api/v1/data/versions",
        "/api/v1/data/versions/{reference_id}",
        "/api/v1/data/versions/{reference_id}/preview",
    }
    if paths & retired_paths:
        errors.append("OpenAPI 仍暴露 WealthOS 旧 L1/L2 物化或分区读取入口。")
    missing = sorted(required_paths - paths)
    if missing:
        errors.append(f"M6.12 必需平台/Quant 入口缺失：{', '.join(missing)}。")

    data_router = _read("apps/api/app/api/v1/data_platform.py")
    for marker in (
        "MaterializedStandardDataService",
        "get_materialized_standard_data_service",
        '"/standard-items/{item_code}/read"',
        '"/standard-items/{item_code}/partitions"',
    ):
        if marker in data_router:
            errors.append(f"Data API 仍可达旧技术事实实现：{marker}。")

    worker = _read("apps/api/app/workers/data_platform_tasks.py")
    beat = _read("apps/api/app/workers/data_celery_app.py")
    cli = _read("apps/api/app/cli/data_platform.py")
    composition = _read("apps/api/app/workers/data/composition.py")
    retired_tasks = (
        "execute_tasks",
        "publish_outbox",
        "evaluate_automations",
        "release_retries",
        "reclaim_expired_attempts",
    )
    for marker in retired_tasks:
        if marker in worker or marker in beat or marker in cli or marker in composition:
            errors.append(f"Data Worker/Beat/CLI 仍暴露旧数据事实 writer：{marker}。")
    if "check_source_health" not in worker or "check_source_health" not in beat:
        errors.append("WealthOS 来源健康控制面被误删。")
    if (ROOT / "apps/api/app/workers/data/delivery.py").exists():
        errors.append("旧 DataRun outbox 到 L1/L2 task 的 Celery 投递器仍存在。")

    client = _read("apps/web/src/lib/api/data-platform.ts")
    management = _read(
        "apps/web/src/features/data-platform/standard-data-item-management.tsx"
    )
    for marker in ("readStandardData", "listStandardDataPartitions"):
        if marker in client or marker in management:
            errors.append(f"Web 仍调用旧标准数据事实入口：{marker}。")
    for marker in (
        "listFixedDataVersions", "getFixedDataVersion", "previewFixedDataVersion",
    ):
        if marker not in client or marker not in management:
            errors.append(f"Web 缺少固定 DataVersion 消费入口：{marker}。")
    for marker in ("listQuantDataSnapshots", "open_quant", "QuantConfig", "snapshot_id"):
        if marker in management:
            errors.append(f"固定版本页面不得恢复旧 Snapshot 语义：{marker}。")

    gateway = _read("apps/api/app/application/quant_gateway.py")
    adapter = _read("apps/api/app/infrastructure/wealth_quant/gateway.py")
    projection = _read("apps/api/app/infrastructure/wealth_quant/fixed_data.py")
    for marker in ("QuantFixedDataVersion", "QuantFixedDataQuery", "QuantFixedDataResult"):
        if marker not in gateway:
            errors.append(f"QuantGateway 固定版本契约缺少：{marker}。")
    for marker in ("data.catalog_versions", "data.describe", "data.query", "reader.close()"):
        if marker not in adapter + projection:
            errors.append(f"固定数据 adapter 缺少公共读取或资源关闭：{marker}。")

    if errors:
        for error in errors:
            print(f"错误：{error}", file=sys.stderr)
        return 1
    print("M6.12 L1—L4 数据事实切换门禁通过。")
    return 0


def _read(relative: str) -> str:
    return (ROOT / relative).read_text(encoding="utf-8")


if __name__ == "__main__":
    raise SystemExit(main())
