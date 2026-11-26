#!/usr/bin/env python3
"""校验 WealthOS 当前能力处置清单的路径与需求覆盖。"""

from __future__ import annotations

import argparse
import glob
import re
import sys
from collections import Counter, defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

CAPABILITY_ID_PATTERN = re.compile(r"CAP-(PAGE|API|APP|MODEL|TASK|OPS)-\d{3}")
REQUIREMENT_ID_PATTERN = re.compile(
    r"(HOME|DATA|RES|QNT|PTF|RSK|DEC|REV|AI|CONN|TASK|SYS)-\d{2}"
)
CODE_SCOPE_PATTERN = re.compile(r"`([^`]+)`")
ALLOWED_DISPOSITIONS = {"复用", "改造", "退役", "待定"}
CATEGORY_LABELS = {
    "PAGE": "页面",
    "API": "API",
    "APP": "应用服务",
    "MODEL": "模型",
    "TASK": "任务",
    "OPS": "运维",
}


@dataclass(frozen=True)
class Capability:
    capability_id: str
    category: str
    scopes: tuple[str, ...]
    name: str
    requirement_ids: frozenset[str]
    disposition: str
    rationale: str


def _table_cells(line: str) -> list[str]:
    if not line.startswith("|") or not line.endswith("|"):
        return []
    return [cell.strip() for cell in line.strip("|").split("|")]


def _relative_files(repository_root: Path, paths: Iterable[Path]) -> set[str]:
    return {
        path.relative_to(repository_root).as_posix()
        for path in paths
        if path.is_file() and path.name != "__init__.py"
    }


def _discover_current_files(repository_root: Path) -> dict[str, set[str]]:
    pages = _relative_files(repository_root, repository_root.glob("apps/web/src/app/**/page.tsx"))

    api_paths: list[Path] = [repository_root / "apps/api/app/main.py"]
    api_paths.extend(repository_root.glob("apps/api/app/api/v1/*.py"))
    api_paths.extend(repository_root.glob("apps/web/src/app/**/route.ts"))

    application_paths = list(repository_root.glob("apps/api/app/application/**/*.py"))
    application_paths.extend(repository_root.glob("apps/api/app/services/*.py"))

    model_paths = list(repository_root.glob("apps/api/app/models/*.py"))
    model_paths.extend(repository_root.glob("apps/api/app/domain/*.py"))
    model_paths.extend(repository_root.glob("apps/api/app/domain/data/**/*.py"))
    model_paths.extend(repository_root.glob("apps/api/app/infrastructure/data/*models.py"))
    model_paths.append(
        repository_root / "apps/api/app/infrastructure/data/materialized_standard_data.py"
    )

    task_paths: list[Path] = []
    for directory in ("workers", "jobs", "sandbox"):
        task_paths.extend(repository_root.glob(f"apps/api/app/{directory}/**/*.py"))

    ops_paths = list(repository_root.glob("compose*.yml"))
    ops_paths.extend(repository_root.glob(".github/workflows/*.yml"))
    ops_paths.extend((repository_root / "Makefile", repository_root / "scripts/wealth-os"))
    ops_paths.extend(
        path
        for path in repository_root.glob("scripts/ops/**/*")
        if "__pycache__" not in path.relative_to(repository_root / "scripts/ops").parts
    )
    ops_paths.extend(
        path
        for path in repository_root.glob("infra/**/*")
        if not any(
            part.startswith(".")
            for part in path.relative_to(repository_root / "infra").parts
        )
    )

    return {
        "PAGE": pages,
        "API": _relative_files(repository_root, api_paths),
        "APP": _relative_files(repository_root, application_paths),
        "MODEL": _relative_files(repository_root, model_paths),
        "TASK": _relative_files(repository_root, task_paths),
        "OPS": _relative_files(repository_root, ops_paths),
    }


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


def _parse_capabilities(inventory_path: Path, errors: list[str]) -> list[Capability]:
    if not inventory_path.is_file():
        errors.append(f"当前能力处置清单不存在：{inventory_path}。")
        return []

    capabilities: list[Capability] = []
    seen_ids: set[str] = set()
    for line_number, line in enumerate(
        inventory_path.read_text(encoding="utf-8").splitlines(), start=1
    ):
        cells = _table_cells(line)
        if not cells or CAPABILITY_ID_PATTERN.fullmatch(cells[0]) is None:
            continue
        if len(cells) != 7:
            errors.append(f"清单第 {line_number} 行应有 7 列，实际为 {len(cells)} 列。")
            continue

        (
            capability_id,
            category_label,
            scope_cell,
            name,
            requirements,
            disposition,
            rationale,
        ) = cells
        category_match = CAPABILITY_ID_PATTERN.fullmatch(capability_id)
        assert category_match is not None
        category = category_match.group(1)
        if capability_id in seen_ids:
            errors.append(f"能力 ID 重复：{capability_id}。")
        seen_ids.add(capability_id)
        if category_label != CATEGORY_LABELS[category]:
            errors.append(
                f"{capability_id} 类别应为 {CATEGORY_LABELS[category]}，"
                f"实际为 {category_label or '空'}。"
            )

        scopes = tuple(CODE_SCOPE_PATTERN.findall(scope_cell))
        if not scopes:
            errors.append(f"{capability_id} 没有反引号包裹的代码范围。")
        normalized_requirement_ids = frozenset(
            match.group(0) for match in REQUIREMENT_ID_PATTERN.finditer(requirements)
        )
        if not normalized_requirement_ids:
            errors.append(f"{capability_id} 没有关联需求 ID。")
        if disposition not in ALLOWED_DISPOSITIONS:
            errors.append(f"{capability_id} 的处置 {disposition or '空'} 不合法。")
        if not name:
            errors.append(f"{capability_id} 缺少当前能力说明。")
        if not rationale:
            errors.append(f"{capability_id} 缺少处置依据与下一步。")

        capabilities.append(
            Capability(
                capability_id=capability_id,
                category=category,
                scopes=scopes,
                name=name,
                requirement_ids=normalized_requirement_ids,
                disposition=disposition,
                rationale=rationale,
            )
        )
    return capabilities


def _scope_matches(repository_root: Path, scope: str) -> set[str]:
    if Path(scope).is_absolute() or ".." in Path(scope).parts:
        return set()
    absolute_pattern = str(repository_root / scope)
    return {
        Path(match).relative_to(repository_root).as_posix()
        for match in glob.glob(absolute_pattern, recursive=True)
        if Path(match).is_file()
    }


def _validate_coverage(
    repository_root: Path,
    current_files: dict[str, set[str]],
    capabilities: list[Capability],
    errors: list[str],
) -> None:
    matches_by_category: dict[str, dict[str, set[str]]] = {
        category: defaultdict(set) for category in CATEGORY_LABELS
    }
    for capability in capabilities:
        relevant_matches: set[str] = set()
        for scope in capability.scopes:
            if Path(scope).is_absolute() or ".." in Path(scope).parts:
                errors.append(f"{capability.capability_id} 使用了越界路径规则：{scope}。")
                continue
            relevant_matches.update(
                _scope_matches(repository_root, scope) & current_files[capability.category]
            )
        if not relevant_matches and capability.disposition == "退役":
            continue
        if not relevant_matches:
            errors.append(f"{capability.capability_id} 的代码范围未命中当前文件。")
            continue
        for path in relevant_matches:
            matches_by_category[capability.category][path].add(capability.capability_id)

    for category, files in current_files.items():
        category_matches = matches_by_category[category]
        missing_files = files - set(category_matches)
        if missing_files:
            errors.append(
                f"{CATEGORY_LABELS[category]}存在未登记文件：{', '.join(sorted(missing_files))}。"
            )
        duplicated_files = {
            path: capability_ids
            for path, capability_ids in category_matches.items()
            if len(capability_ids) > 1
        }
        for path, capability_ids in sorted(duplicated_files.items()):
            errors.append(
                f"{CATEGORY_LABELS[category]}文件 {path} 重复归类到："
                f"{', '.join(sorted(capability_ids))}。"
            )


def _validate_requirements(
    capabilities: list[Capability], requirement_ids: set[str], errors: list[str]
) -> None:
    for capability in capabilities:
        unknown_ids = set(capability.requirement_ids) - requirement_ids
        if unknown_ids:
            errors.append(
                f"{capability.capability_id} 引用了不存在的需求 ID："
                f"{', '.join(sorted(unknown_ids))}。"
            )


def _build_parser() -> argparse.ArgumentParser:
    repository_root = Path(__file__).resolve().parent.parent
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--inventory",
        type=Path,
        default=repository_root / "docs/project/wealth-os-current-capability-inventory.md",
        help="当前能力处置清单路径。",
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
    inventory_path: Path = args.inventory
    matrix_path: Path = args.matrix
    repository_root = Path(__file__).resolve().parent.parent
    errors: list[str] = []
    requirement_ids = _parse_requirement_ids(matrix_path, errors)
    capabilities = _parse_capabilities(inventory_path, errors)
    current_files = _discover_current_files(repository_root)
    _validate_requirements(capabilities, requirement_ids, errors)
    _validate_coverage(repository_root, current_files, capabilities, errors)

    if errors:
        print("WealthOS 当前能力处置清单校验失败：", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        return 1

    disposition_counts = Counter(capability.disposition for capability in capabilities)
    file_counts = "，".join(
        f"{CATEGORY_LABELS[category]} {len(current_files[category])}"
        for category in CATEGORY_LABELS
    )
    disposition_summary = "，".join(
        f"{disposition} {disposition_counts[disposition]}"
        for disposition in ("复用", "改造", "退役", "待定")
    )
    print(
        f"WealthOS 当前能力处置清单校验通过：{len(capabilities)} 项能力规则，"
        f"覆盖 {sum(map(len, current_files.values()))} 个文件（{file_counts}）；"
        f"处置分布为 {disposition_summary}。"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
