#!/usr/bin/env python3
"""校验 WealthOS 目标事实所有者与当前 ORM 模型处置矩阵。"""

from __future__ import annotations

import argparse
import re
import sys
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

TARGET_OWNER_PATTERN = re.compile(r"OWN-TGT-[A-Z]+")
CURRENT_MAPPING_PATTERN = re.compile(r"OWN-CUR-\d{3}")
ORM_CLASS_PATTERN = re.compile(
    r"^class\s+(?P<class_name>[A-Za-z_][A-Za-z0-9_]*)"
    r"\((?:Base|DataPlatformBase)\):",
    re.MULTILINE,
)
CODE_TOKEN_PATTERN = re.compile(r"`([^`]+)`")
TARGET_AGGREGATE_PATTERN = re.compile(r"\b[A-Z][A-Za-z0-9]+\b")
REQUIREMENT_ID_PATTERN = re.compile(
    r"(HOME|DATA|RES|QNT|PTF|RSK|DEC|REV|AI|CONN|TASK|SYS)-\d{2}"
)
REQUIRED_TARGET_OWNERS = {
    "OWN-TGT-DATA",
    "OWN-TGT-RESEARCH",
    "OWN-TGT-QUANT",
    "OWN-TGT-PORTFOLIO",
    "OWN-TGT-RISK",
    "OWN-TGT-DECISION",
    "OWN-TGT-REVIEW",
    "OWN-TGT-TASK",
    "OWN-TGT-RUN",
    "OWN-TGT-CONNECTION",
    "OWN-TGT-AI",
    "OWN-TGT-PLATFORM",
}
REQUIRED_MISSING_OWNERS = {
    "OWN-TGT-DECISION",
    "OWN-TGT-CONNECTION",
    "OWN-TGT-AI",
}
REQUIRED_PARTIAL_OWNERS = {"OWN-TGT-TASK", "OWN-TGT-RUN"}
ALLOWED_TARGET_STATUSES = {"已有", "部分", "缺失"}
MODEL_DISPOSITIONS = ("复用", "改造", "拆分", "迁移", "归档", "退役", "待定")
ALLOWED_MODEL_DISPOSITIONS = set(MODEL_DISPOSITIONS)
LEGACY_ARCHIVE_OWNER = "ARCHIVE-LEGACY"


@dataclass(frozen=True)
class TargetOwner:
    owner_id: str
    fact_group: str
    owner: str
    aggregates: tuple[str, ...]
    status: str
    write_boundary: str
    read_projection: str
    requirement_ids: frozenset[str]
    follow_up: str


@dataclass(frozen=True)
class CurrentModelMapping:
    mapping_id: str
    source_file: str
    class_names: tuple[str, ...]
    current_fact: str
    target_owner_id: str
    overlap: str
    disposition: str
    write_entry: str
    read_projection: str
    migration_task: str


def _table_cells(line: str) -> list[str]:
    if not line.startswith("|") or not line.endswith("|"):
        return []
    return [cell.strip() for cell in line.strip("|").split("|")]


def _parse_requirement_ids(matrix_path: Path, errors: list[str]) -> set[str]:
    if not matrix_path.is_file():
        errors.append(f"需求追踪矩阵不存在：{matrix_path}。")
        return set()
    requirement_ids: set[str] = set()
    for line in matrix_path.read_text(encoding="utf-8").splitlines():
        cells = _table_cells(line)
        if cells and REQUIREMENT_ID_PATTERN.fullmatch(cells[0]) is not None:
            requirement_ids.add(cells[0])
    return requirement_ids


def _parse_target_owner(cells: list[str], line_number: int, errors: list[str]) -> TargetOwner:
    if len(cells) != 9:
        errors.append(f"所有权矩阵第 {line_number} 行应有 9 列，实际为 {len(cells)} 列。")
        cells = (cells + [""] * 9)[:9]
    (
        owner_id,
        fact_group,
        owner,
        aggregates_cell,
        status,
        write_boundary,
        read_projection,
        requirements_cell,
        follow_up,
    ) = cells
    aggregates = tuple(TARGET_AGGREGATE_PATTERN.findall(aggregates_cell))
    requirement_ids = frozenset(
        match.group(0) for match in REQUIREMENT_ID_PATTERN.finditer(requirements_cell)
    )
    if not fact_group:
        errors.append(f"{owner_id} 缺少事实组。")
    if not owner or "/" in owner or "、" in owner:
        errors.append(f"{owner_id} 必须登记一个明确的唯一 owner。")
    if not aggregates:
        errors.append(f"{owner_id} 缺少目标聚合。")
    if status not in ALLOWED_TARGET_STATUSES:
        errors.append(f"{owner_id} 的当前状态 {status or '空'} 不合法。")
    if not write_boundary:
        errors.append(f"{owner_id} 缺少唯一写入口。")
    if not read_projection:
        errors.append(f"{owner_id} 缺少允许的只读投影。")
    if not requirement_ids:
        errors.append(f"{owner_id} 缺少需求 ID。")
    if not follow_up:
        errors.append(f"{owner_id} 缺少后续任务。")
    return TargetOwner(
        owner_id=owner_id,
        fact_group=fact_group,
        owner=owner,
        aggregates=aggregates,
        status=status,
        write_boundary=write_boundary,
        read_projection=read_projection,
        requirement_ids=requirement_ids,
        follow_up=follow_up,
    )


def _parse_current_mapping(
    cells: list[str], line_number: int, errors: list[str]
) -> CurrentModelMapping:
    if len(cells) != 10:
        errors.append(f"模型处置矩阵第 {line_number} 行应有 10 列，实际为 {len(cells)} 列。")
        cells = (cells + [""] * 10)[:10]
    (
        mapping_id,
        source_file_cell,
        class_names_cell,
        current_fact,
        target_owner_id,
        overlap,
        disposition,
        write_entry,
        read_projection,
        migration_task,
    ) = cells
    source_files = tuple(CODE_TOKEN_PATTERN.findall(source_file_cell))
    class_names = tuple(CODE_TOKEN_PATTERN.findall(class_names_cell))
    if len(source_files) != 1:
        errors.append(f"{mapping_id} 必须登记一个当前模型文件。")
    if not class_names:
        errors.append(f"{mapping_id} 没有登记 ORM 类。")
    if not current_fact:
        errors.append(f"{mapping_id} 缺少当前事实说明。")
    if not overlap:
        errors.append(f"{mapping_id} 缺少重叠或风险说明。")
    if disposition not in ALLOWED_MODEL_DISPOSITIONS:
        errors.append(f"{mapping_id} 的处置 {disposition or '空'} 不合法。")
    if not write_entry:
        errors.append(f"{mapping_id} 缺少当前写入口。")
    if not read_projection:
        errors.append(f"{mapping_id} 缺少当前只读投影。")
    if not migration_task:
        errors.append(f"{mapping_id} 缺少消除或迁移任务。")
    return CurrentModelMapping(
        mapping_id=mapping_id,
        source_file=source_files[0] if source_files else "",
        class_names=class_names,
        current_fact=current_fact,
        target_owner_id=target_owner_id,
        overlap=overlap,
        disposition=disposition,
        write_entry=write_entry,
        read_projection=read_projection,
        migration_task=migration_task,
    )


def _parse_ownership_document(
    ownership_path: Path, errors: list[str]
) -> tuple[list[TargetOwner], list[CurrentModelMapping]]:
    if not ownership_path.is_file():
        errors.append(f"事实所有权矩阵不存在：{ownership_path}。")
        return [], []
    target_owners: list[TargetOwner] = []
    current_mappings: list[CurrentModelMapping] = []
    for line_number, line in enumerate(
        ownership_path.read_text(encoding="utf-8").splitlines(), start=1
    ):
        cells = _table_cells(line)
        if not cells:
            continue
        if TARGET_OWNER_PATTERN.fullmatch(cells[0]) is not None:
            target_owners.append(_parse_target_owner(cells, line_number, errors))
        elif CURRENT_MAPPING_PATTERN.fullmatch(cells[0]) is not None:
            current_mappings.append(_parse_current_mapping(cells, line_number, errors))
    return target_owners, current_mappings


def _discover_orm_classes(repository_root: Path) -> dict[str, set[str]]:
    api_app_root = repository_root / "apps/api/app"
    classes_by_file: dict[str, set[str]] = {}
    for directory in (api_app_root / "models", api_app_root / "infrastructure/data"):
        for path in sorted(directory.rglob("*.py")):
            class_names = set(ORM_CLASS_PATTERN.findall(path.read_text(encoding="utf-8")))
            if class_names:
                relative_path = path.relative_to(api_app_root).as_posix()
                classes_by_file[relative_path] = class_names
    return classes_by_file


def _validate_target_owners(
    target_owners: list[TargetOwner], requirement_ids: set[str], errors: list[str]
) -> set[str]:
    owner_id_counts = Counter(owner.owner_id for owner in target_owners)
    duplicate_owner_ids = {owner_id for owner_id, count in owner_id_counts.items() if count > 1}
    if duplicate_owner_ids:
        errors.append(f"目标 Owner ID 重复：{', '.join(sorted(duplicate_owner_ids))}。")
    actual_owner_ids = set(owner_id_counts)
    missing_owner_ids = REQUIRED_TARGET_OWNERS - actual_owner_ids
    extra_owner_ids = actual_owner_ids - REQUIRED_TARGET_OWNERS
    if missing_owner_ids:
        errors.append(f"缺少目标事实 owner：{', '.join(sorted(missing_owner_ids))}。")
    if extra_owner_ids:
        errors.append(f"存在未登记目标事实 owner：{', '.join(sorted(extra_owner_ids))}。")

    aggregate_owners: dict[str, str] = {}
    for target_owner in target_owners:
        unknown_requirement_ids = set(target_owner.requirement_ids) - requirement_ids
        if unknown_requirement_ids:
            errors.append(
                f"{target_owner.owner_id} 引用了不存在的需求 ID："
                f"{', '.join(sorted(unknown_requirement_ids))}。"
            )
        for aggregate in target_owner.aggregates:
            previous_owner = aggregate_owners.get(aggregate)
            if previous_owner is not None and previous_owner != target_owner.owner_id:
                errors.append(
                    f"目标聚合 {aggregate} 同时归属 {previous_owner} 和 "
                    f"{target_owner.owner_id}。"
                )
            aggregate_owners[aggregate] = target_owner.owner_id

    statuses_by_owner = {owner.owner_id: owner.status for owner in target_owners}
    incorrectly_implemented = {
        owner_id
        for owner_id in REQUIRED_MISSING_OWNERS
        if statuses_by_owner.get(owner_id) != "缺失"
    }
    if incorrectly_implemented:
        errors.append(
            "以下目标对象必须显式标记缺失，不能用相邻旧模型冒充："
            f"{', '.join(sorted(incorrectly_implemented))}。"
        )
    incorrectly_partial = {
        owner_id
        for owner_id in REQUIRED_PARTIAL_OWNERS
        if statuses_by_owner.get(owner_id) != "部分"
    }
    if incorrectly_partial:
        errors.append(
            "以下目标对象已有独立领域契约，必须显式标记部分："
            f"{', '.join(sorted(incorrectly_partial))}。"
        )
    return actual_owner_ids


def _validate_current_models(
    repository_root: Path,
    current_mappings: list[CurrentModelMapping],
    allowed_owner_ids: set[str],
    errors: list[str],
) -> int:
    classes_by_file = _discover_orm_classes(repository_root)
    discovered_pairs = {
        (source_file, class_name)
        for source_file, class_names in classes_by_file.items()
        for class_name in class_names
    }
    mapped_pairs: list[tuple[str, str]] = []
    mapping_id_counts = Counter(mapping.mapping_id for mapping in current_mappings)
    duplicate_mapping_ids = {
        mapping_id for mapping_id, count in mapping_id_counts.items() if count > 1
    }
    if duplicate_mapping_ids:
        errors.append(f"当前模型映射 ID 重复：{', '.join(sorted(duplicate_mapping_ids))}。")

    valid_owner_ids = allowed_owner_ids | {LEGACY_ARCHIVE_OWNER}
    api_app_root = repository_root / "apps/api/app"
    for mapping in current_mappings:
        if mapping.target_owner_id not in valid_owner_ids:
            errors.append(
                f"{mapping.mapping_id} 引用了无效目标 owner："
                f"{mapping.target_owner_id or '空'}。"
            )
        source_path = api_app_root / mapping.source_file
        if not source_path.is_file():
            errors.append(f"{mapping.mapping_id} 的当前模型文件不存在：{mapping.source_file}。")
        actual_classes = classes_by_file.get(mapping.source_file, set())
        for class_name in mapping.class_names:
            mapped_pairs.append((mapping.source_file, class_name))
            if class_name not in actual_classes:
                errors.append(
                    f"{mapping.mapping_id} 登记的 {class_name} 不在 "
                    f"{mapping.source_file} 的 ORM 类中。"
                )

    pair_counts = Counter(mapped_pairs)
    duplicated_pairs = {pair for pair, count in pair_counts.items() if count > 1}
    if duplicated_pairs:
        formatted_pairs = ", ".join(
            f"{source_file}:{class_name}" for source_file, class_name in sorted(duplicated_pairs)
        )
        errors.append(f"当前 ORM 类重复归类：{formatted_pairs}。")
    missing_pairs = discovered_pairs - set(mapped_pairs)
    extra_pairs = set(mapped_pairs) - discovered_pairs
    if missing_pairs:
        formatted_pairs = ", ".join(
            f"{source_file}:{class_name}" for source_file, class_name in sorted(missing_pairs)
        )
        errors.append(f"当前 ORM 类未归类：{formatted_pairs}。")
    if extra_pairs:
        formatted_pairs = ", ".join(
            f"{source_file}:{class_name}" for source_file, class_name in sorted(extra_pairs)
        )
        errors.append(f"矩阵包含不存在的 ORM 类：{formatted_pairs}。")
    return len(discovered_pairs)


def _build_parser() -> argparse.ArgumentParser:
    repository_root = Path(__file__).resolve().parent.parent
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--ownership",
        type=Path,
        default=repository_root / "docs/project/wealth-os-fact-ownership.md",
        help="事实所有权与当前模型处置矩阵路径。",
    )
    parser.add_argument(
        "--matrix",
        type=Path,
        default=repository_root / "docs/project/wealth-os-requirement-traceability.md",
        help="需求追踪矩阵路径。",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    ownership_path: Path = args.ownership
    matrix_path: Path = args.matrix
    repository_root = Path(__file__).resolve().parent.parent
    errors: list[str] = []
    requirement_ids = _parse_requirement_ids(matrix_path, errors)
    target_owners, current_mappings = _parse_ownership_document(ownership_path, errors)
    owner_ids = _validate_target_owners(target_owners, requirement_ids, errors)
    orm_class_count = _validate_current_models(
        repository_root, current_mappings, owner_ids, errors
    )

    if errors:
        print("WealthOS 事实所有权矩阵校验失败：", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        return 1

    disposition_counts = Counter(mapping.disposition for mapping in current_mappings)
    disposition_summary = "，".join(
        f"{disposition} {disposition_counts[disposition]}"
        for disposition in MODEL_DISPOSITIONS
        if disposition_counts[disposition]
    )
    print(
        f"WealthOS 事实所有权矩阵校验通过：{len(target_owners)} 个目标事实组，"
        f"{len(current_mappings)} 项当前模型映射覆盖 {orm_class_count} 个 ORM 类；"
        f"处置分布为 {disposition_summary}。"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
