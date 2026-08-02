"""SDK 使用的目标 OpenAPI 路径；供契约测试核对。"""

from __future__ import annotations

API_PREFIX = "/api/v1/data"

LIST_ASSETS_PATH = f"{API_PREFIX}/assets"
ASSET_DETAIL_PATH = f"{API_PREFIX}/assets/{{asset_key}}"
FITNESS_PATH = f"{API_PREFIX}/assets/{{asset_key}}/fitness-evaluations"
CREATE_RUN_PATH = f"{API_PREFIX}/assets/{{asset_key}}/runs"
RUN_DETAIL_PATH = f"{API_PREFIX}/runs/{{run_id}}"
QUERY_PATH = f"{API_PREFIX}/query"
EXPORTS_PATH = f"{API_PREFIX}/exports"
LINEAGE_PATH = f"{API_PREFIX}/lineage"
LIST_STANDARD_DATA_PATH = f"{API_PREFIX}/standard-items"
STANDARD_DATA_DETAIL_PATH = f"{API_PREFIX}/standard-items/{{item_code}}"
STANDARD_DATA_READ_PATH = f"{API_PREFIX}/standard-items/{{item_code}}/read"
STANDARD_DATA_LIVE_PATH = f"{API_PREFIX}/standard-items/{{item_code}}/live"

TARGET_OPERATIONS: dict[str, frozenset[str]] = {
    LIST_ASSETS_PATH: frozenset({"get"}),
    ASSET_DETAIL_PATH: frozenset({"get"}),
    FITNESS_PATH: frozenset({"post"}),
    CREATE_RUN_PATH: frozenset({"post"}),
    RUN_DETAIL_PATH: frozenset({"get"}),
    QUERY_PATH: frozenset({"post"}),
    EXPORTS_PATH: frozenset({"post"}),
    LINEAGE_PATH: frozenset({"get"}),
    LIST_STANDARD_DATA_PATH: frozenset({"get"}),
    STANDARD_DATA_DETAIL_PATH: frozenset({"get"}),
    STANDARD_DATA_READ_PATH: frozenset({"post"}),
    STANDARD_DATA_LIVE_PATH: frozenset({"post"}),
}
