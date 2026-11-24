#!/usr/bin/env python3
"""校验 WealthOS 状态语义目录与源码状态符号的覆盖关系。"""

from __future__ import annotations

import argparse
import re
import sys
from collections import Counter
from collections.abc import Iterable, Sequence
from pathlib import Path

REQUIRED_LAYERS = {
    "STATE-LAYER-OBJECT",
    "STATE-LAYER-TASK",
    "STATE-LAYER-PROGRAM-RUN",
    "STATE-LAYER-BUSINESS",
    "STATE-LAYER-CONFIRMATION",
    "STATE-LAYER-CONNECTION",
    "STATE-LAYER-DATA-QUALITY",
}
SOURCE_REF_PATTERN = re.compile(
    r"`(?P<path>apps/api/app/[A-Za-z0-9_./]+\.py)::"
    r"(?P<symbol>[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)?)`"
)
WEB_PATH_PATTERN = re.compile(r"`(?P<path>apps/web/src/[A-Za-z0-9_./-]+\.ts)`")
ENUM_CLASS_PATTERN = re.compile(
    r"^class\s+(?P<name>[A-Za-z_][A-Za-z0-9_]*)\([^\n)]*\b(?:Enum|StrEnum)\):",
    re.MULTILINE,
)
TOP_LEVEL_CLASS_PATTERN = re.compile(r"^class\s+(?P<name>[A-Za-z_][A-Za-z0-9_]*)\b")
STATUS_FIELD_PATTERN = re.compile(r"^ {4}(?P<name>status|[A-Za-z_][A-Za-z0-9_]*_status)\s*:")
LITERAL_ALIAS_PATTERN = re.compile(
    r"^(?P<name>[A-Za-z_][A-Za-z0-9_]*)\s*=\s*Literal\[",
    re.MULTILINE,
)
REQUIRED_LITERAL_NAMES = {
    "DashboardWorkflowStatus",
    "SystemStatusCode",
}
DOMAIN_API_PROJECTIONS = ("apps/api/app/domain/strategy_comparison.py",)


def _table_cells(line: str) -> list[str]:
    if not line.startswith("|") or not line.endswith("|"):
        return []
    return [cell.strip() for cell in line.strip("|").split("|")]


def _relative(repository_root: Path, path: Path) -> str:
    return path.relative_to(repository_root).as_posix()


def _discover_enums(repository_root: Path) -> set[str]:
    result: set[str] = set()
    api_root = repository_root / "apps/api/app"
    for path in sorted(api_root.rglob("*.py")):
        source = path.read_text(encoding="utf-8")
        relative = _relative(repository_root, path)
        for match in ENUM_CLASS_PATTERN.finditer(source):
            result.add(f"{relative}::{match.group('name')}")
    return result


def _discover_literal_aliases(repository_root: Path) -> set[str]:
    result: set[str] = set()
    schema_root = repository_root / "apps/api/app/schemas"
    for path in sorted(schema_root.rglob("*.py")):
        source = path.read_text(encoding="utf-8")
        relative = _relative(repository_root, path)
        for match in LITERAL_ALIAS_PATTERN.finditer(source):
            name = match.group("name")
            if name in REQUIRED_LITERAL_NAMES:
                result.add(f"{relative}::{name}")
    return result


def _discover_status_fields(paths: Iterable[Path], repository_root: Path) -> set[str]:
    result: set[str] = set()
    for root in paths:
        for path in ([root] if root.is_file() else sorted(root.rglob("*.py"))):
            relative = _relative(repository_root, path)
            current_class: str | None = None
            for line in path.read_text(encoding="utf-8").splitlines():
                class_match = TOP_LEVEL_CLASS_PATTERN.match(line)
                if class_match is not None:
                    current_class = class_match.group("name")
                    continue
                if line and not line[0].isspace():
                    current_class = None
                    continue
                field_match = STATUS_FIELD_PATTERN.match(line)
                if current_class is not None and field_match is not None:
                    result.add(f"{relative}::{current_class}.{field_match.group('name')}")
    return result


def _discover_web_status_files(repository_root: Path) -> set[str]:
    result: set[str] = set()
    for root in (
        repository_root / "apps/web/src/types",
        repository_root / "apps/web/src/lib/api",
    ):
        for path in sorted(root.rglob("*.ts")):
            if path.name.endswith(".test.ts"):
                continue
            if "status" in path.read_text(encoding="utf-8").lower():
                result.add(_relative(repository_root, path))
    return result


def _format_items(items: set[str]) -> str:
    return "、".join(sorted(items))


def _compare_exact(
    *,
    label: str,
    discovered: set[str],
    documented: set[str],
    errors: list[str],
) -> None:
    missing = discovered - documented
    stale = documented - discovered
    if missing:
        errors.append(f"{label}存在未登记项：{_format_items(missing)}。")
    if stale:
        errors.append(f"{label}存在已失效登记：{_format_items(stale)}。")


def _validate_tables(document: str, errors: list[str]) -> None:
    layers: list[str] = []
    lifecycle_ids: list[str] = []
    literal_ids: list[str] = []
    for line_number, line in enumerate(document.splitlines(), start=1):
        cells = _table_cells(line)
        if not cells:
            continue
        row_id = cells[0]
        if row_id.startswith("STATE-LAYER-"):
            layers.append(row_id)
            if len(cells) != 9:
                errors.append(f"状态层表第 {line_number} 行应有 9 列，实际为 {len(cells)} 列。")
            elif any(not cell for cell in cells):
                errors.append(f"状态层 {row_id} 存在空字段。")
        elif row_id.startswith("ST-CUR-"):
            lifecycle_ids.append(row_id)
            if len(cells) != 8:
                errors.append(f"当前枚举表第 {line_number} 行应有 8 列，实际为 {len(cells)} 列。")
            elif any(not cell for cell in cells):
                errors.append(f"当前枚举 {row_id} 存在空字段。")
        elif row_id.startswith("ST-LIT-"):
            literal_ids.append(row_id)
            if len(cells) != 7:
                errors.append(f"Literal 表第 {line_number} 行应有 7 列，实际为 {len(cells)} 列。")
            elif any(not cell for cell in cells):
                errors.append(f"Literal {row_id} 存在空字段。")

    layer_counts = Counter(layers)
    duplicates = {name for name, count in layer_counts.items() if count > 1}
    if duplicates:
        errors.append(f"状态层重复：{_format_items(duplicates)}。")
    _compare_exact(
        label="目标状态层",
        discovered=REQUIRED_LAYERS,
        documented=set(layers),
        errors=errors,
    )
    if len(lifecycle_ids) != 5 or len(set(lifecycle_ids)) != 5:
        errors.append("当前生命周期/结果/健康枚举必须恰好登记 5 项且 ID 唯一。")
    if len(literal_ids) != 2 or len(set(literal_ids)) != 2:
        errors.append("当前 API Literal 状态必须恰好登记 2 项且 ID 唯一。")


def validate(repository_root: Path, document_path: Path) -> list[str]:
    errors: list[str] = []
    if not document_path.is_file():
        return [f"状态语义目录不存在：{document_path}。"]

    document = document_path.read_text(encoding="utf-8")
    _validate_tables(document, errors)

    documented_ref_counts = Counter(
        f"{match.group('path')}::{match.group('symbol')}"
        for match in SOURCE_REF_PATTERN.finditer(document)
    )
    duplicate_refs = {ref for ref, count in documented_ref_counts.items() if count > 1}
    if duplicate_refs:
        errors.append(f"源码状态符号重复登记：{_format_items(duplicate_refs)}。")
    documented_refs = set(documented_ref_counts)
    documented_field_refs = {
        ref for ref in documented_refs if ref.rsplit("::", 1)[1].count(".") == 1
    }
    documented_symbol_refs = documented_refs - documented_field_refs

    discovered_literals = _discover_literal_aliases(repository_root)
    if len(discovered_literals) != len(REQUIRED_LITERAL_NAMES):
        errors.append(
            f"源码中的受管 Pydantic Literal 状态不完整：{_format_items(discovered_literals)}。"
        )
    documented_literals = documented_symbol_refs & discovered_literals
    _compare_exact(
        label="Pydantic Literal 状态",
        discovered=discovered_literals,
        documented=documented_literals,
        errors=errors,
    )

    discovered_enums = _discover_enums(repository_root)
    documented_enums = documented_symbol_refs - discovered_literals
    _compare_exact(
        label="Python Enum/StrEnum",
        discovered=discovered_enums,
        documented=documented_enums,
        errors=errors,
    )

    orm_fields = _discover_status_fields(
        (
            repository_root / "apps/api/app/models",
            repository_root / "apps/api/app/infrastructure/data",
        ),
        repository_root,
    )
    schema_fields = _discover_status_fields(
        (
            repository_root / "apps/api/app/schemas",
            *(repository_root / path for path in DOMAIN_API_PROJECTIONS),
        ),
        repository_root,
    )
    documented_orm_fields = {
        ref
        for ref in documented_field_refs
        if ref.startswith("apps/api/app/models/")
        or ref.startswith("apps/api/app/infrastructure/data/")
    }
    documented_schema_fields = {
        ref
        for ref in documented_field_refs
        if ref.startswith("apps/api/app/schemas/")
        or ref.split("::", 1)[0] in DOMAIN_API_PROJECTIONS
    }
    _compare_exact(
        label="ORM status 字段",
        discovered=orm_fields,
        documented=documented_orm_fields,
        errors=errors,
    )
    _compare_exact(
        label="Pydantic status 字段",
        discovered=schema_fields,
        documented=documented_schema_fields,
        errors=errors,
    )

    discovered_web_files = _discover_web_status_files(repository_root)
    documented_web_files = {match.group("path") for match in WEB_PATH_PATTERN.finditer(document)}
    _compare_exact(
        label="Web status-bearing 类型/API 文件",
        discovered=discovered_web_files,
        documented=documented_web_files,
        errors=errors,
    )
    return errors


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--repository-root",
        type=Path,
        default=Path(__file__).resolve().parents[1],
    )
    parser.add_argument(
        "--document",
        type=Path,
        default=None,
        help="状态语义目录路径；默认读取 docs/project/wealth-os-state-semantics.md。",
    )
    args = parser.parse_args(argv)
    repository_root = args.repository_root.resolve()
    document_path = (
        args.document.resolve()
        if args.document is not None
        else repository_root / "docs/project/wealth-os-state-semantics.md"
    )
    errors = validate(repository_root, document_path)
    if errors:
        print("状态语义目录校验失败：", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        return 1

    enum_count = len(_discover_enums(repository_root))
    literal_count = len(_discover_literal_aliases(repository_root))
    orm_field_count = len(
        _discover_status_fields(
            (
                repository_root / "apps/api/app/models",
                repository_root / "apps/api/app/infrastructure/data",
            ),
            repository_root,
        )
    )
    schema_field_count = len(
        _discover_status_fields((repository_root / "apps/api/app/schemas",), repository_root)
    )
    web_file_count = len(_discover_web_status_files(repository_root))
    print(
        f"状态语义目录校验通过：{len(REQUIRED_LAYERS)} 个目标状态层、"
        f"{enum_count} 个 Python Enum/StrEnum、{literal_count} 个 API Literal、"
        f"{orm_field_count} 个 ORM 字段、{schema_field_count} 个 schema 字段和 "
        f"{web_file_count} 个 Web 文件均已登记。"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
