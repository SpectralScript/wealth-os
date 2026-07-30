from __future__ import annotations

import sys
from pathlib import Path

from app.main import create_app

SDK_SRC = Path(__file__).parents[3] / "packages" / "wealth_quant_data" / "src"
sys.path.insert(0, str(SDK_SRC))

from wealth_quant_data.contracts import TARGET_OPERATIONS  # noqa: E402


def test_python_sdk_paths_and_methods_match_target_openapi() -> None:
    openapi = create_app().openapi()
    paths = openapi["paths"]

    for path, expected_methods in TARGET_OPERATIONS.items():
        assert path in paths
        actual_methods = {
            method
            for method in paths[path]
            if method in {"get", "post", "put", "patch", "delete"}
        }
        assert expected_methods <= actual_methods

    query_response = openapi["components"]["schemas"]["DataQueryRead"]["properties"]
    assert {"snapshot_id", "manifest_hash", "receipt"} <= set(query_response)
    receipt = openapi["components"]["schemas"]["QueryReceiptRead"]["properties"]
    assert {
        "snapshot_id",
        "release_id",
        "release_generation",
        "manifest_hash",
        "result_hash",
        "query_hash",
        "receipt_hash",
        "signature",
    } <= set(receipt)
