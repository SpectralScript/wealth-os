from __future__ import annotations

import ast
import importlib
import json
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]
API_APP_ROOT = REPO_ROOT / "apps/api/app"
INVENTORY_PATH = (
    REPO_ROOT
    / "docs/archive/wealthquant/data-platform-transition/data-module-legacy-inventory.json"
)
DATA_LAYER_ROOTS = {
    "domain": API_APP_ROOT / "domain/data",
    "application": API_APP_ROOT / "application/data",
    "infrastructure": API_APP_ROOT / "infrastructure/data",
    "workers": API_APP_ROOT / "workers/data",
}
LAYER_MODULES = {
    "domain": "app.domain.data",
    "application": "app.application.data",
    "infrastructure": "app.infrastructure.data",
    "workers": "app.workers.data",
}
FORBIDDEN_LAYER_PREFIXES = {
    "domain": (
        "fastapi",
        "sqlalchemy",
        "celery",
        "app.api",
        "app.application",
        "app.infrastructure",
        "app.workers",
    ),
    "application": (
        "fastapi",
        "sqlalchemy",
        "celery",
        "app.api",
        "app.infrastructure",
        "app.workers",
    ),
    "infrastructure": (
        "fastapi",
        "celery",
        "app.api",
        "app.workers",
    ),
    "workers": (
        "fastapi",
        "app.api",
    ),
}


def module_name(path: Path) -> str:
    relative = path.relative_to(API_APP_ROOT.parent).with_suffix("")
    parts = list(relative.parts)
    if parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts)


def resolve_import_from(path: Path, node: ast.ImportFrom) -> str:
    if node.level == 0:
        return node.module or ""
    current_module = module_name(path)
    package_parts = current_module.split(".")
    if path.name != "__init__.py":
        package_parts.pop()
    keep = len(package_parts) - node.level + 1
    base_parts = package_parts[: max(keep, 0)]
    if node.module:
        base_parts.extend(node.module.split("."))
    return ".".join(base_parts)


def imported_modules(path: Path, source: str) -> set[str]:
    imports: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            imports.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            base = resolve_import_from(path, node)
            if base:
                imports.add(base)
                if base == "app" or node.module is None:
                    imports.update(
                        f"{base}.{alias.name}" for alias in node.names if alias.name != "*"
                    )
    return imports


def legacy_modules() -> set[str]:
    inventory = json.loads(INVENTORY_PATH.read_text(encoding="utf-8"))
    modules: set[str] = set()
    for file_set in inventory["legacy_file_sets"]:
        for file_name in file_set["baseline_files"]:
            path = REPO_ROOT / file_name
            modules.add(module_name(path))
    return modules


def modules_overlap(left: str, right: str) -> bool:
    return (
        left == right
        or left.startswith(f"{right}.")
        or (left.count(".") >= 1 and right.startswith(f"{left}."))
    )


def boundary_violations(layer: str, path: Path, source: str) -> list[str]:
    violations: list[str] = []
    old_modules = legacy_modules()
    for imported in sorted(imported_modules(path, source)):
        if any(
            imported == prefix or imported.startswith(f"{prefix}.")
            for prefix in FORBIDDEN_LAYER_PREFIXES[layer]
        ):
            violations.append(f"{module_name(path)} -> {imported}")
            continue
        if any(modules_overlap(imported, old_module) for old_module in old_modules):
            violations.append(f"{module_name(path)} -> {imported}")
    return violations


def migration_qualified_names(path: Path, source: str) -> list[str]:
    violations: list[str] = []
    for part in path.parts:
        stem = Path(part).stem
        if (
            stem == "v2"
            or stem.startswith("new_")
            or stem.endswith("_next")
            or stem.startswith("legacy_")
        ):
            violations.append(stem)
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        if (
            node.name == "v2"
            or node.name.startswith("new_")
            or node.name.endswith("_next")
            or node.name.startswith("legacy_")
        ):
            violations.append(node.name)
    return violations


def test_data_platform_packages_are_importable_without_runtime_side_effects() -> None:
    for layer, package in LAYER_MODULES.items():
        imported = importlib.import_module(package)
        assert isinstance(imported.__all__, tuple)
        assert all(hasattr(imported, name) for name in imported.__all__)
        if layer == "domain":
            assert imported.__all__


def test_data_platform_package_initializers_only_publish_local_api() -> None:
    for layer, root in DATA_LAYER_ROOTS.items():
        path = root / "__init__.py"
        source = path.read_text(encoding="utf-8")
        tree = ast.parse(source)
        imports = [node for node in tree.body if isinstance(node, (ast.Import, ast.ImportFrom))]

        assert path.is_file()
        assert boundary_violations(layer, path, source) == []
        assert all(
            isinstance(node, ast.ImportFrom)
            and node.module is not None
            and node.module.startswith(LAYER_MODULES[layer])
            and all(alias.name != "*" for alias in node.names)
            for node in imports
        )


def test_data_platform_layers_follow_the_fixed_dependency_direction() -> None:
    violations: list[str] = []

    for layer, root in DATA_LAYER_ROOTS.items():
        for path in sorted(root.rglob("*.py")):
            violations.extend(boundary_violations(layer, path, path.read_text(encoding="utf-8")))

    assert violations == []


@pytest.mark.parametrize(
    ("layer", "relative_path", "source", "forbidden_import"),
    [
        ("domain", "domain/data/entity.py", "from fastapi import Depends\n", "fastapi"),
        (
            "domain",
            "domain/data/entity.py",
            "from sqlalchemy.orm import Session\n",
            "sqlalchemy.orm",
        ),
        ("domain", "domain/data/entity.py", "from celery import Task\n", "celery"),
        (
            "application",
            "application/data/use_case.py",
            "from app.api.v1.data import router\n",
            "app.api.v1.data",
        ),
        (
            "application",
            "application/data/use_case.py",
            "from app.infrastructure.data import repository\n",
            "app.infrastructure.data",
        ),
        (
            "infrastructure",
            "infrastructure/data/repository.py",
            "from app.workers.data import task\n",
            "app.workers.data",
        ),
        (
            "workers",
            "workers/data/task.py",
            "from app.api.v1.data import router\n",
            "app.api.v1.data",
        ),
        (
            "application",
            "application/data/use_case.py",
            "from app.datahub.registry import DATA_ITEM_REGISTRY\n",
            "app.datahub.registry",
        ),
    ],
)
def test_boundary_guard_rejects_deliberate_dependency_injection(
    layer: str,
    relative_path: str,
    source: str,
    forbidden_import: str,
) -> None:
    path = API_APP_ROOT / relative_path

    assert boundary_violations(layer, path, source) == [
        f"{module_name(path)} -> {forbidden_import}"
    ]


@pytest.mark.parametrize(
    ("relative_path", "source", "expected"),
    [
        ("domain/data/v2/entity.py", "", ["v2"]),
        ("application/data/new_asset.py", "", ["new_asset"]),
        ("infrastructure/data/repository.py", "def asset_next(): ...\n", ["asset_next"]),
        ("workers/data/task.py", "class legacy_task: ...\n", ["legacy_task"]),
    ],
)
def test_naming_guard_rejects_deliberate_migration_qualified_names(
    relative_path: str,
    source: str,
    expected: list[str],
) -> None:
    path = API_APP_ROOT / relative_path

    assert migration_qualified_names(path.relative_to(API_APP_ROOT), source) == expected


def test_new_data_platform_contains_no_migration_qualified_names() -> None:
    violations: list[str] = []

    for root in DATA_LAYER_ROOTS.values():
        for path in sorted(root.rglob("*.py")):
            source = path.read_text(encoding="utf-8")
            violations.extend(
                f"{path.relative_to(REPO_ROOT)}: {name}"
                for name in migration_qualified_names(path.relative_to(root), source)
            )

    assert violations == []
