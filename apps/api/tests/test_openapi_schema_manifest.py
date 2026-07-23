from app.openapi_contract import check_manifest


def test_openapi_schema_manifest_is_current() -> None:
    """API 路径、请求、响应或 schema 变化必须形成可审查的清单 diff。"""

    assert check_manifest(), (
        "OpenAPI 契约清单与当前应用不一致；请审查 API 兼容性后运行 "
        "`cd apps/api`，再运行 `uv run python -m app.openapi_contract --write`。"
    )
