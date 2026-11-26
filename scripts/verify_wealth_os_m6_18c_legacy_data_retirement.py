#!/usr/bin/env python3
"""校验 M6.18C：旧 WealthOS L1—L4 内核、ORM 与 migration 已物理删除。"""

from __future__ import annotations

import ast
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP_ROOT = ROOT / "apps/api/app"
DOCUMENT = ROOT / "docs/project/wealth-quant-m6-18c-legacy-data-retirement.md"

RETIRED_PATHS = (
    "apps/api/app/domain/data",
    "apps/api/app/application/data",
    "apps/api/app/application/data_consumers",
    "apps/api/app/infrastructure/data",
    "apps/api/app/workers/data/runtime.py",
    "apps/api/scripts/data_cutover",
    "apps/api/tests/fixtures/data_platform",
    "apps/api/tests/fixtures/datahub",
)
RETIRED_IMPORTS = (
    "app.domain.data",
    "app.application.data",
    "app.application.data_consumers",
    "app.infrastructure.data",
)
RETIRED_MIGRATION_REVISIONS = frozenset(
    {
        "20260728_0093",
        "20260729_0094",
        "20260729_0095",
        "20260729_0096",
        "20260729_0097",
        "20260729_0098",
        "20260729_0099",
        "20260729_0100",
        "20260729_0101",
        "20260729_0102",
        "20260729_0103",
        "20260729_0104",
        "20260729_0105",
        "20260729_0106",
        "20260729_0107",
        "20260729_0108",
        "20260729_0109",
        "20260729_0110",
        "20260730_0111",
        "20260731_0113",
        "20260801_0114",
        "20260801_0115",
        "20260813_0117",
        "20260813_0118",
        "20260814_0119",
        "20260814_0120",
        "20260814_0121",
        "20260814_0122",
        "20260814_0123",
        "20260814_0124",
    }
)


def retired_imports(source: str) -> set[str]:
    """以 Python 模块边界识别旧包，避免误伤 data_preparation 等独立宿主用例。"""
    names: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module)
            names.update(f"{node.module}.{alias.name}" for alias in node.names)
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            names.add(node.value)
    return {
        old for old in RETIRED_IMPORTS
        if any(name == old or name.startswith(old + ".") for name in names)
    }


def main() -> int:
    errors: list[str] = []
    present = [path for path in RETIRED_PATHS if (ROOT / path).exists()]
    if present:
        errors.append("旧 L1—L4 源码/fixture 重新出现：" + "、".join(present) + "。")

    for path in sorted(APP_ROOT.rglob("*.py")):
        source = path.read_text(encoding="utf-8")
        for old_import in sorted(retired_imports(source)):
            errors.append(f"运行时重新导入旧数据内核：{path.relative_to(ROOT)}:{old_import}。")

    migration_dir = ROOT / "apps/api/alembic/versions"
    remaining_revisions = {
        path.name[:13]
        for path in migration_dir.glob("*.py")
        if path.name[:13] in RETIRED_MIGRATION_REVISIONS
    }
    if remaining_revisions:
        errors.append("旧 wealth_data migration 仍存在：" + "、".join(sorted(remaining_revisions)) + "。")

    retained_chain = {
        "20260730_0112_remove_legacy_data_module.py": 'down_revision: str | None = "20260724_0092"',
        "20260809_0116_wealthos_workflow_runtime.py": 'down_revision: str | None = "20260730_0112"',
        "20260818_0125_remove_empty_legacy_quant_orm.py": 'down_revision: str | None = "20260809_0116"',
        "20260819_0126_source_control_plane.py": 'down_revision: str | None = "20260818_0125"',
    }
    for file_name, marker in retained_chain.items():
        migration = migration_dir / file_name
        if not migration.is_file() or marker not in migration.read_text(encoding="utf-8"):
            errors.append(f"M6.18C 绿地迁移链错误：{file_name}。")

    alembic_env = (ROOT / "apps/api/alembic/env.py").read_text(encoding="utf-8")
    for marker in ("DataPlatformBase", "data_platform_execution_options"):
        if marker in alembic_env:
            errors.append(f"Alembic 仍装配旧 wealth_data metadata：{marker}。")
    if "target_metadata = Base.metadata" not in alembic_env:
        errors.append("Alembic 没有收敛到平台 Base.metadata。")

    pyproject = (ROOT / "apps/api/pyproject.toml").read_text(encoding="utf-8")
    if '"duckdb' in pyproject:
        errors.append("WealthOS 仍直接依赖旧数据查询内核 DuckDB。")

    catalog = (ROOT / "apps/api/app/application/standard_data_catalog.py").read_text(
        encoding="utf-8"
    )
    for marker in ('storage_mode="live"', "live_cn_a_quotes", "live_cn_etf_quotes", "live_cn_index_quotes"):
        if marker in catalog:
            errors.append(f"标准数据目录仍发布无 WealthQuant Snapshot 契约的 live 项：{marker}。")

    retired_live_contract_markers = {
        "apps/api/app/schemas/data_platform/__init__.py": ('Literal["persisted", "live"]',),
        "apps/web/src/types/openapi.generated.ts": ('"persisted" | "live"',),
        "apps/web/src/features/data-platform/data-assets-workspace.tsx": (
            'storage_mode === "live"',
            "实时直取",
        ),
        "apps/web/src/features/data-platform/standard-data-item-dialogs.tsx": (
            'storage_mode === "live"',
            "NativeAkshareClient",
            "NativeTushareClient",
        ),
        "apps/web/src/features/data-platform/data-assets-workspace.test.tsx": (
            "liveStandardDataPage",
            "live_cn_a_quotes",
        ),
    }
    for relative_path, markers in retired_live_contract_markers.items():
        source = (ROOT / relative_path).read_text(encoding="utf-8")
        for marker in markers:
            if marker in source:
                errors.append(f"标准数据 live 兼容契约仍存在：{relative_path}:{marker}。")

    manifest = json.loads(
        (ROOT / "apps/api/openapi-schema-manifest.json").read_text(encoding="utf-8")
    )
    paths = set(manifest.get("paths", {}))
    retired_http = {
        "/api/v1/data/assets",
        "/api/v1/data/standard-items/{item_code}/live",
        "/api/v1/data/standard-items/{item_code}/read",
        "/api/v1/data/standard-items/{item_code}/partitions",
    }
    if paths & retired_http:
        errors.append("OpenAPI 重新暴露旧 WealthOS 数据事实入口。")
    for required in ("/api/v1/quant/data/snapshots", "/api/v1/quant/data/read"):
        if required not in paths:
            errors.append(f"缺少 WealthQuant 受控目录/读取入口：{required}。")

    if not DOCUMENT.is_file():
        errors.append("缺少 M6.18C 完成文档。")

    if errors:
        print("WealthOS M6.18C 旧数据内核物理退役门禁失败：", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        return 1
    print(
        "WealthOS M6.18C 门禁通过：旧 L1—L4 源码、ORM、专属测试和 wealth_data migration "
        "已物理删除；来源控制面与 WealthQuant Snapshot 读取边界保留。"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
