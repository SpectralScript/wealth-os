from __future__ import annotations

import ast
from pathlib import Path

from wealth_quant_data.agent_tools import RestrictedDataTools
from wealth_quant_data.contracts import TARGET_OPERATIONS

PACKAGE_ROOT = Path(__file__).parents[1] / "src" / "wealth_quant_data"


def test_sdk_does_not_import_server_or_legacy_implementation() -> None:
    forbidden_import_prefixes = (
        "app.",
        "sqlalchemy",
        "duckdb",
        "tushare",
        "akshare",
    )
    forbidden_text = (
        "data_products",
        "datahub",
        "source_selection_policy",
        "quality_gate",
    )

    for path in PACKAGE_ROOT.glob("*.py"):
        source = path.read_text()
        tree = ast.parse(source)
        imports = [
            node.module or ""
            for node in ast.walk(tree)
            if isinstance(node, ast.ImportFrom)
        ]
        imports.extend(
            alias.name
            for node in ast.walk(tree)
            if isinstance(node, ast.Import)
            for alias in node.names
        )
        assert not any(
            imported.startswith(forbidden_import_prefixes) for imported in imports
        ), path
        assert not any(value in source.lower() for value in forbidden_text), path


def test_agent_surface_has_no_export_publish_waive_or_sql_tool() -> None:
    public_methods = {
        name
        for name in dir(RestrictedDataTools)
        if not name.startswith("_") and callable(getattr(RestrictedDataTools, name))
    }
    assert public_methods == {
        "create_asset_run",
        "describe_data_asset",
        "evaluate_data_fitness",
        "get_data_lineage",
        "get_data_run_status",
        "list_data_assets",
        "query_data_asset_preview",
    }
    assert all(path.startswith("/api/v1/data/") for path in TARGET_OPERATIONS)
