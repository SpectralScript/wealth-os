from __future__ import annotations

import json
import runpy
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
INVENTORY_PATH = REPO_ROOT / "docs/project/data-platform-legacy-inventory.json"
SOURCE_ROOTS = (
    REPO_ROOT / "apps/api/app",
    REPO_ROOT / "apps/web/src",
)
SOURCE_SUFFIXES = frozenset({".py", ".ts", ".tsx"})


def test旧数据包守卫按模块边界拒绝直接父级和动态导入() -> None:
    guard = runpy.run_path(
        str(REPO_ROOT / "scripts/verify_wealth_os_m6_18c_legacy_data_retirement.py")
    )["retired_imports"]
    assert guard("from app.domain.data import DataSpec") == {"app.domain.data"}
    assert guard("from app.domain import data") == {"app.domain.data"}
    assert guard("importlib.import_module('app.application.data.runtime')") == {
        "app.application.data"
    }
    assert guard("from app.domain.data_preparation import DataPreparationSubmission") == set()
    assert guard("from app.application.data_preparation import preparation_source") == set()


FORBIDDEN_RUNTIME_TOKENS = (
    "app.datahub",
    "app.models.datahub",
    "app.models.data_product",
    "app.models.market_data",
    "app.application.data_products",
    "app.application.data_jobs",
    "DataItemRecord",
    "DataProviderRecord",
    "DataSourceSelection",
    "DataRawSnapshot",
    "legacy_hot_projection",
    "execute_now",
    "/api/v1/market-data",
)

FORBIDDEN_RUNTIME_PATHS = (
    "apps/api/app/datahub",
    "apps/api/app/api/v1/data.py",
    "apps/api/app/api/v1/data_products.py",
    "apps/api/app/api/v1/market_data.py",
    "apps/api/app/models/datahub.py",
    "apps/api/app/models/data_product.py",
    "apps/api/app/models/market_data.py",
    "apps/web/src/lib/api-client.ts",
    "apps/web/src/lib/api/data.ts",
    "apps/web/src/lib/api/data-products.ts",
    "apps/web/src/lib/api/market-data.ts",
    "apps/web/src/types/datahub.ts",
    "apps/web/src/types/data-products.ts",
    "apps/web/src/types/market-data.ts",
    "apps/web/src/app/(main)/market-data",
    "apps/web/src/app/(main)/data/items",
    "apps/web/src/app/(main)/data/products",
)


def _source_files() -> list[Path]:
    return sorted(
        path
        for root in SOURCE_ROOTS
        for path in root.rglob("*")
        if path.is_file() and path.suffix in SOURCE_SUFFIXES
    )


def test_g8_removes_every_frozen_legacy_file_and_runtime_path() -> None:
    inventory = json.loads(INVENTORY_PATH.read_text(encoding="utf-8"))
    frozen_files = {
        file_name
        for file_set in inventory["legacy_file_sets"]
        for file_name in file_set["baseline_files"]
    }
    frozen_files.update(item["file"] for item in inventory["legacy_route_modules"])
    frozen_files.update(item["file"] for item in inventory["legacy_celery_tasks"])
    frozen_files.update(group["model_file"] for group in inventory["legacy_database_groups"])
    frozen_files.update(inventory["legacy_frontend_removal_targets"])

    remaining = sorted(
        path
        for path in {*frozen_files, *FORBIDDEN_RUNTIME_PATHS}
        if (REPO_ROOT / path).is_file()
        or (
            (REPO_ROOT / path).is_dir()
            and any(
                candidate.is_file() and candidate.suffix in SOURCE_SUFFIXES
                for candidate in (REPO_ROOT / path).rglob("*")
            )
        )
    )

    assert remaining == []


def test_g8_runtime_denylist_is_zero() -> None:
    violations = [
        f"{path.relative_to(REPO_ROOT)}: {token}"
        for path in _source_files()
        for token in FORBIDDEN_RUNTIME_TOKENS
        if token in path.read_text(encoding="utf-8")
    ]

    assert violations == []


def test_data_platform_names_do_not_recreate_legacy_facades() -> None:
    target_roots = (
        REPO_ROOT / "apps/api/app/application/data",
        REPO_ROOT / "apps/api/app/domain/data",
        REPO_ROOT / "apps/api/app/infrastructure/data",
        REPO_ROOT / "apps/web/src/features/data-platform",
    )
    forbidden_facade_names = {
        "datahub.py",
        "data_products.py",
        "market_data.py",
        "data-items.ts",
        "data-products.ts",
        "market-data.ts",
    }

    recreated = sorted(
        path.relative_to(REPO_ROOT).as_posix()
        for root in target_roots
        for path in root.rglob("*")
        if path.is_file() and path.name in forbidden_facade_names
    )

    assert recreated == []
