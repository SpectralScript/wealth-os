from app.openapi_typescript import check_generated_typescript


def test_openapi_typescript_generated_file_is_current() -> None:
    assert check_generated_typescript(), (
        "OpenAPI TypeScript 生成类型未同步；请在 `apps/api` 目录运行 "
        "`uv run python -m app.openapi_typescript --write`。"
    )
