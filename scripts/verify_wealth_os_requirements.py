#!/usr/bin/env python3
"""校验 WealthOS 需求台账及其权威产品来源。"""

from __future__ import annotations

import argparse
import re
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

REQUIREMENT_ID_PATTERN = re.compile(
    r"(HOME|DATA|RES|QNT|PTF|RSK|DEC|REV|AI|CONN|TASK|SYS)-\d{2}"
)
ALLOWED_PRIORITIES = {"P0", "P1", "P2"}
ALLOWED_STATUSES = {"STRONG", "PARTIAL", "MISSING", "MISALIGNED"}
TASK_PATTERN = re.compile(r"P\d{2}-G\d{2}-T\d{2}")


@dataclass(frozen=True)
class DomainSpec:
    prefix: str
    source_file: str
    requirement_numbers: tuple[int, ...]

    @property
    def requirement_ids(self) -> set[str]:
        return {f"{self.prefix}-{number:02d}" for number in self.requirement_numbers}

    @property
    def source_reference(self) -> str:
        return f"{self.source_file}#功能清单"


DOMAIN_SPECS = (
    DomainSpec("HOME", "01_工作台.md", (1, 2, 3, 5, 6)),
    DomainSpec("DATA", "02_数据管理.md", tuple(range(1, 13))),
    DomainSpec("RES", "03_投资研究.md", (*range(1, 10), 11, 12)),
    DomainSpec("QNT", "04_量化分析.md", tuple(range(1, 13))),
    DomainSpec("PTF", "05_组合管理.md", tuple(range(1, 14))),
    DomainSpec("RSK", "06_风险管理.md", tuple(range(1, 12))),
    DomainSpec("DEC", "07_投资决策.md", tuple(range(1, 12))),
    DomainSpec("REV", "08_复盘.md", tuple(range(1, 10))),
    DomainSpec("AI", "09_AI助手.md", tuple(range(1, 12))),
    DomainSpec("CONN", "10_连接管理.md", tuple(range(1, 13))),
    DomainSpec("TASK", "11_任务管理.md", tuple(range(1, 13))),
    DomainSpec("SYS", "12_平台公共功能.md", tuple(range(1, 11))),
)
SPECS_BY_PREFIX = {spec.prefix: spec for spec in DOMAIN_SPECS}
EXPECTED_IDS = set().union(*(spec.requirement_ids for spec in DOMAIN_SPECS))


@dataclass(frozen=True)
class Requirement:
    requirement_id: str
    title: str
    priority: str
    status: str | None = None
    tasks: str | None = None


def _table_cells(line: str) -> list[str]:
    if not line.startswith("|") or not line.endswith("|"):
        return []
    return [cell.strip() for cell in line.strip("|").split("|")]


def _parse_matrix_requirements(matrix_text: str, errors: list[str]) -> list[Requirement]:
    requirements: list[Requirement] = []
    for line_number, line in enumerate(matrix_text.splitlines(), start=1):
        cells = _table_cells(line)
        if not cells or REQUIREMENT_ID_PATTERN.fullmatch(cells[0]) is None:
            continue
        if len(cells) != 5:
            errors.append(f"台账第 {line_number} 行应有 5 列，实际为 {len(cells)} 列。")
            continue
        requirement_id, title, priority, status, tasks = cells
        requirements.append(Requirement(requirement_id, title, priority, status, tasks))
    return requirements


def _validate_registry(matrix_text: str, errors: list[str]) -> None:
    registry: dict[str, list[str]] = {}
    for line_number, line in enumerate(matrix_text.splitlines(), start=1):
        cells = _table_cells(line)
        if not cells or cells[0] not in SPECS_BY_PREFIX:
            continue
        if cells[0] in registry:
            errors.append(f"登记索引中的 {cells[0]} 在第 {line_number} 行重复。")
            continue
        registry[cells[0]] = cells

    missing_prefixes = set(SPECS_BY_PREFIX) - set(registry)
    if missing_prefixes:
        errors.append(f"登记索引缺少命名空间：{', '.join(sorted(missing_prefixes))}。")

    for prefix, cells in registry.items():
        spec = SPECS_BY_PREFIX[prefix]
        if len(cells) != 5:
            errors.append(f"{prefix} 登记索引应有 5 列，实际为 {len(cells)} 列。")
            continue
        source = cells[1].strip("`")
        code_evidence = cells[2]
        owner = cells[3]
        count = cells[4]
        if source != spec.source_reference:
            errors.append(
                f"{prefix} 产品来源应为 {spec.source_reference}，实际为 {source or '空'}。"
            )
        if "wealth-os-implementation-map.md#" not in code_evidence:
            errors.append(f"{prefix} 缺少可回链的当前代码证据。")
        if not owner or not owner.endswith("负责人"):
            errors.append(f"{prefix} 缺少明确的需求负责人角色。")
        if count != str(len(spec.requirement_ids)):
            errors.append(
                f"{prefix} 登记需求数应为 {len(spec.requirement_ids)}，实际为 {count or '空'}。"
            )


def _validate_matrix_requirements(
    requirements: list[Requirement], errors: list[str]
) -> dict[str, Requirement]:
    requirements_by_id: dict[str, Requirement] = {}
    duplicate_ids: set[str] = set()
    for requirement in requirements:
        if requirement.requirement_id in requirements_by_id:
            duplicate_ids.add(requirement.requirement_id)
        requirements_by_id[requirement.requirement_id] = requirement

        if requirement.priority not in ALLOWED_PRIORITIES:
            errors.append(
                f"{requirement.requirement_id} 的优先级 {requirement.priority or '空'} 不合法。"
            )
        statuses = set((requirement.status or "").split("/"))
        if not statuses or not statuses <= ALLOWED_STATUSES:
            errors.append(
                f"{requirement.requirement_id} 的状态 {requirement.status or '空'} 不合法。"
            )
        if TASK_PATTERN.search(requirement.tasks or "") is None:
            errors.append(f"{requirement.requirement_id} 没有可回链的主要任务。")

    if duplicate_ids:
        errors.append(f"需求 ID 重复：{', '.join(sorted(duplicate_ids))}。")

    actual_ids = set(requirements_by_id)
    missing_ids = EXPECTED_IDS - actual_ids
    extra_ids = actual_ids - EXPECTED_IDS
    if missing_ids:
        errors.append(f"台账缺少需求 ID：{', '.join(sorted(missing_ids))}。")
    if extra_ids:
        errors.append(f"台账存在未登记需求 ID：{', '.join(sorted(extra_ids))}。")
    if len(requirements) != 129:
        errors.append(f"台账应有 129 条需求，实际为 {len(requirements)} 条。")
    return requirements_by_id


def _parse_source_requirements(
    source_root: Path, errors: list[str]
) -> dict[str, Requirement]:
    source_requirements: dict[str, Requirement] = {}
    for spec in DOMAIN_SPECS:
        source_path = source_root / spec.source_file
        if not source_path.is_file():
            errors.append(f"权威产品文件不存在：{source_path}。")
            continue
        source_ids: set[str] = set()
        for line_number, line in enumerate(
            source_path.read_text(encoding="utf-8").splitlines(), start=1
        ):
            cells = _table_cells(line)
            if not cells or REQUIREMENT_ID_PATTERN.fullmatch(cells[0]) is None:
                continue
            if len(cells) != 4:
                errors.append(
                    f"{source_path.name} 第 {line_number} 行应有 4 列，实际为 {len(cells)} 列。"
                )
                continue
            requirement_id, title, _description, priority = cells
            if requirement_id in source_requirements:
                errors.append(f"权威产品来源中的需求 ID 重复：{requirement_id}。")
            source_ids.add(requirement_id)
            source_requirements[requirement_id] = Requirement(
                requirement_id=requirement_id,
                title=title,
                priority=priority,
            )
        if source_ids != spec.requirement_ids:
            missing_ids = spec.requirement_ids - source_ids
            extra_ids = source_ids - spec.requirement_ids
            if missing_ids:
                errors.append(
                    f"{source_path.name} 缺少需求 ID：{', '.join(sorted(missing_ids))}。"
                )
            if extra_ids:
                errors.append(
                    f"{source_path.name} 包含错误命名空间或未登记 ID："
                    f"{', '.join(sorted(extra_ids))}。"
                )
    return source_requirements


def _validate_product_sources(
    matrix_requirements: dict[str, Requirement], source_root: Path, errors: list[str]
) -> None:
    source_requirements = _parse_source_requirements(source_root, errors)
    source_ids = set(source_requirements)
    if source_ids != EXPECTED_IDS:
        missing_ids = EXPECTED_IDS - source_ids
        extra_ids = source_ids - EXPECTED_IDS
        if missing_ids:
            errors.append(f"权威产品来源缺少需求 ID：{', '.join(sorted(missing_ids))}。")
        if extra_ids:
            errors.append(f"权威产品来源新增需求 ID：{', '.join(sorted(extra_ids))}。")

    for requirement_id in sorted(EXPECTED_IDS & source_ids & set(matrix_requirements)):
        matrix_requirement = matrix_requirements[requirement_id]
        source_requirement = source_requirements[requirement_id]
        if matrix_requirement.title != source_requirement.title:
            errors.append(
                f"{requirement_id} 标题不一致：台账为“{matrix_requirement.title}”，"
                f"产品来源为“{source_requirement.title}”。"
            )
        if matrix_requirement.priority != source_requirement.priority:
            errors.append(
                f"{requirement_id} 优先级不一致：台账为 {matrix_requirement.priority}，"
                f"产品来源为 {source_requirement.priority}。"
            )


def _build_parser() -> argparse.ArgumentParser:
    repository_root = Path(__file__).resolve().parent.parent
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--matrix",
        type=Path,
        default=repository_root / "docs/project/wealth-os-requirement-traceability.md",
        help="需求追踪矩阵路径。",
    )
    parser.add_argument(
        "--source-root",
        type=Path,
        help="可选：WealthAtlas/50_WealthOS/20_功能设计 目录，用于权威来源对照。",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    matrix_path: Path = args.matrix
    source_root: Path | None = args.source_root
    if not matrix_path.is_file():
        print(f"校验失败：需求追踪矩阵不存在：{matrix_path}。", file=sys.stderr)
        return 1

    errors: list[str] = []
    matrix_text = matrix_path.read_text(encoding="utf-8")
    _validate_registry(matrix_text, errors)
    matrix_requirements = _validate_matrix_requirements(
        _parse_matrix_requirements(matrix_text, errors), errors
    )
    if source_root is not None:
        _validate_product_sources(matrix_requirements, source_root, errors)

    if errors:
        print("WealthOS 需求台账校验失败：", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        return 1

    source_message = "，并与 12 份权威产品文件一致" if source_root is not None else ""
    print(
        f"WealthOS 需求台账校验通过：12 个命名空间，{len(matrix_requirements)} 个唯一 ID"
        f"{source_message}。"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
