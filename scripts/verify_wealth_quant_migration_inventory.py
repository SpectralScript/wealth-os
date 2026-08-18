#!/usr/bin/env python3
"""校验 WealthQuant M0 迁移台账的结构、状态与当前源码路径。"""

from __future__ import annotations

import argparse
import glob
import re
import sys
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

INVENTORY_ID_PATTERN = re.compile(r"WQM-(CAP|DATA|SURF|TEST|DEC)-\d{3}")
CODE_TOKEN_PATTERN = re.compile(r"`([^`]+)`")
DISPOSITION_PATTERN = re.compile(
    r"\b(MOVE|REWRITE|KEEP|DELETE_AFTER_CUTOVER|DROP)\b"
)
EXPECTED_COUNTS = {"CAP": 17, "DATA": 10, "SURF": 9, "TEST": 7, "DEC": 6}
EXPECTED_COLUMNS = {"CAP": 8, "DATA": 7, "SURF": 6, "TEST": 5, "DEC": 6}
ALLOWED_STATUSES = {
    "CAP": {"BASELINED", "NEEDS_MEASURE"},
    "DATA": {"NEEDS_MEASURE"},
    "SURF": {"BASELINED"},
    "TEST": {"NEEDS_FIXTURE", "PARTIAL", "FROZEN"},
    "DEC": {"BLOCKED", "FROZEN"},
}
FROZEN_DECISION_EVIDENCE = {
    "WQM-DEC-001": ("WQM-DEC-GREENFIELD-001", "首次非开发"),
    "WQM-DEC-002": ("WQM-DEC-GREENFIELD-001", "首次非开发"),
    "WQM-DEC-003": ("manifest-only", "M2"),
    "WQM-DEC-004": ("greenfield", "首次"),
    "WQM-DEC-005": ("greenfield", "首次"),
    "WQM-DEC-006": ("0 删除候选", "FROZEN"),
}
PATH_PREFIXES = ("apps/", "packages/", "compose", "infra/", "scripts/")
REQUIRED_SECTIONS = {
    "## 源码能力台账",
    "## 数据库与对象存储台账",
    "## 配置、入口与消费者台账",
    "## 测试与黄金样本台账",
    "## 未决事项与阻断条件",
    "## M0 完成度",
}
REQUIRED_BOUNDARY_PHRASES = {
    "wealth-os -> wealth-quant",
    "本台账不授权读取生产 secret、移动真实数据、启停 writer、删表、删除对象或删除源码",
    "对比期只允许新路径 shadow read",
    "生产数据量和活跃 writer | 未测；阻断真实数据切换",
}


@dataclass(frozen=True)
class InventoryRow:
    inventory_id: str
    category: str
    cells: tuple[str, ...]
    line_number: int


def _table_cells(line: str) -> list[str]:
    if not line.startswith("|") or not line.endswith("|"):
        return []
    return [cell.strip() for cell in line.strip("|").split("|")]


def _parse_rows(text: str, errors: list[str]) -> list[InventoryRow]:
    rows: list[InventoryRow] = []
    for line_number, line in enumerate(text.splitlines(), start=1):
        cells = _table_cells(line)
        if not cells or INVENTORY_ID_PATTERN.fullmatch(cells[0]) is None:
            continue
        match = INVENTORY_ID_PATTERN.fullmatch(cells[0])
        assert match is not None
        category = match.group(1)
        expected_columns = EXPECTED_COLUMNS[category]
        if len(cells) != expected_columns:
            errors.append(
                f"{cells[0]} 第 {line_number} 行应有 {expected_columns} 列，"
                f"实际为 {len(cells)} 列。"
            )
        rows.append(
            InventoryRow(
                inventory_id=cells[0],
                category=category,
                cells=tuple(cells),
                line_number=line_number,
            )
        )
    return rows


def _validate_ids(rows: list[InventoryRow], errors: list[str]) -> None:
    id_counts = Counter(row.inventory_id for row in rows)
    duplicate_ids = sorted(item for item, count in id_counts.items() if count > 1)
    if duplicate_ids:
        errors.append(f"台账 ID 重复：{', '.join(duplicate_ids)}。")
    category_counts = Counter(row.category for row in rows)
    for category, expected in EXPECTED_COUNTS.items():
        actual = category_counts[category]
        if actual != expected:
            errors.append(
                f"WQM-{category} 应登记 {expected} 项，实际登记 {actual} 项。"
            )


def _validate_statuses(rows: list[InventoryRow], errors: list[str]) -> None:
    for row in rows:
        status = row.cells[-1] if row.cells else ""
        if status not in ALLOWED_STATUSES[row.category]:
            errors.append(
                f"{row.inventory_id} 的状态 {status or '空'} 不合法；"
                f"允许值为 {', '.join(sorted(ALLOWED_STATUSES[row.category]))}。"
            )
        if row.category in {"CAP", "DATA"}:
            dispositions = set(DISPOSITION_PATTERN.findall(" ".join(row.cells)))
            if not dispositions:
                errors.append(f"{row.inventory_id} 没有登记迁移处置。")
        if row.category == "CAP":
            owner_cell = row.cells[4] if len(row.cells) > 4 else ""
            if "WealthQuant" not in owner_cell and "WealthOS" not in owner_cell:
                errors.append(f"{row.inventory_id} 没有登记明确目标 owner。")
        if row.category == "DEC" and status == "FROZEN":
            evidence = FROZEN_DECISION_EVIDENCE.get(row.inventory_id)
            if evidence is None:
                errors.append(f"{row.inventory_id} 未登记为允许冻结的已决事项。")
            else:
                row_text = " ".join(row.cells)
                missing = tuple(marker for marker in evidence if marker not in row_text)
                if missing:
                    errors.append(
                        f"{row.inventory_id} 缺少冻结证据：{', '.join(missing)}。"
                    )


def _path_matches(repository_root: Path, token: str) -> tuple[str, ...]:
    if Path(token).is_absolute() or ".." in Path(token).parts:
        return ()
    pattern = str(repository_root / token)
    return tuple(
        sorted(
            Path(match).relative_to(repository_root).as_posix()
            for match in glob.glob(pattern, recursive=True)
            if Path(match).is_file()
            and "__pycache__" not in Path(match).parts
            and not Path(match).name.startswith(".")
        )
    )


def _validate_source_paths(
    repository_root: Path,
    rows: list[InventoryRow],
    errors: list[str],
) -> int:
    matched_files: set[str] = set()
    for row in rows:
        if row.category not in {"CAP", "TEST"}:
            continue
        scope_cell = row.cells[1] if len(row.cells) > 1 else ""
        tokens = [
            token
            for token in CODE_TOKEN_PATTERN.findall(scope_cell)
            if token.startswith(PATH_PREFIXES)
        ]
        if row.category == "CAP" and not tokens:
            errors.append(f"{row.inventory_id} 没有登记可校验的源码路径。")
        for token in tokens:
            matches = _path_matches(repository_root, token)
            if not matches and "DROP" not in " ".join(row.cells):
                errors.append(f"{row.inventory_id} 的路径未命中当前文件：{token}。")
            matched_files.update(matches)
    return len(matched_files)


def _validate_document_contract(text: str, errors: list[str]) -> None:
    missing_sections = sorted(section for section in REQUIRED_SECTIONS if section not in text)
    if missing_sections:
        errors.append(f"缺少必需章节：{', '.join(missing_sections)}。")
    missing_phrases = sorted(
        phrase for phrase in REQUIRED_BOUNDARY_PHRASES if phrase not in text
    )
    if missing_phrases:
        errors.append(f"缺少迁移边界声明：{', '.join(missing_phrases)}。")


def _build_parser() -> argparse.ArgumentParser:
    repository_root = Path(__file__).resolve().parent.parent
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--inventory",
        type=Path,
        default=repository_root
        / "docs/project/wealth-quant-migration-inventory.md",
        help="M0 迁移台账路径。",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    repository_root = Path(__file__).resolve().parent.parent
    inventory_path: Path = args.inventory
    errors: list[str] = []
    if not inventory_path.is_file():
        print(f"M0 迁移台账不存在：{inventory_path}。", file=sys.stderr)
        return 1
    text = inventory_path.read_text(encoding="utf-8")
    rows = _parse_rows(text, errors)
    _validate_ids(rows, errors)
    _validate_statuses(rows, errors)
    matched_file_count = _validate_source_paths(repository_root, rows, errors)
    _validate_document_contract(text, errors)
    if errors:
        print("WealthQuant M0 迁移台账校验失败：", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        return 1
    category_counts = Counter(row.category for row in rows)
    summary = "，".join(
        f"{category} {category_counts[category]}"
        for category in ("CAP", "DATA", "SURF", "TEST", "DEC")
    )
    print(
        f"WealthQuant M0 迁移台账校验通过：{len(rows)} 项（{summary}），"
        f"当前命中 {matched_file_count} 个源码/测试文件。"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
