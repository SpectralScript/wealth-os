import argparse
import json
from pathlib import Path
from typing import Any

from app.main import app

MANIFEST_VERSION = 1
MANIFEST_PATH = Path(__file__).resolve().parents[1] / "openapi-schema-manifest.json"
SCHEMA_PRESENTATION_KEYS = {"description", "example", "examples", "title"}


def normalize_schema(value: Any) -> Any:
    if isinstance(value, list):
        return [normalize_schema(item) for item in value]
    if not isinstance(value, dict):
        return value
    return {
        key: normalize_schema(item)
        for key, item in sorted(value.items())
        if key not in SCHEMA_PRESENTATION_KEYS
    }


def normalize_parameter(parameter: dict[str, Any]) -> dict[str, Any]:
    if "$ref" in parameter:
        return {"$ref": parameter["$ref"]}
    return {
        "in": parameter.get("in"),
        "name": parameter.get("name"),
        "required": bool(parameter.get("required", False)),
        "schema": normalize_schema(parameter.get("schema", {})),
    }


def normalize_content(content: dict[str, Any]) -> dict[str, Any]:
    return {
        media_type: normalize_schema(media.get("schema", {}))
        for media_type, media in sorted(content.items())
    }


def normalize_operation(operation: dict[str, Any]) -> dict[str, Any]:
    result: dict[str, Any] = {
        "deprecated": bool(operation.get("deprecated", False)),
        "operation_id": operation.get("operationId"),
        "parameters": [
            normalize_parameter(parameter)
            for parameter in operation.get("parameters", [])
        ],
        "responses": {},
        "security": operation.get("security", []),
    }
    request_body = operation.get("requestBody")
    if isinstance(request_body, dict):
        result["request_body"] = {
            "required": bool(request_body.get("required", False)),
            "content": normalize_content(request_body.get("content", {})),
        }
    result["responses"] = {
        status_code: normalize_content(response.get("content", {}))
        for status_code, response in sorted(operation.get("responses", {}).items())
    }
    return result


def build_openapi_manifest(openapi: dict[str, Any] | None = None) -> dict[str, Any]:
    document = openapi or app.openapi()
    methods = {"delete", "get", "head", "options", "patch", "post", "put"}
    paths = {
        path: {
            method: normalize_operation(operation)
            for method, operation in sorted(path_item.items())
            if method in methods
        }
        for path, path_item in sorted(document.get("paths", {}).items())
    }
    schemas = {
        name: normalize_schema(schema)
        for name, schema in sorted(
            document.get("components", {}).get("schemas", {}).items()
        )
    }
    return {
        "manifest_version": MANIFEST_VERSION,
        "openapi_version": document.get("openapi"),
        "paths": paths,
        "schemas": schemas,
    }


def manifest_text() -> str:
    return json.dumps(
        build_openapi_manifest(),
        ensure_ascii=False,
        indent=2,
        sort_keys=True,
    ) + "\n"


def check_manifest() -> bool:
    return MANIFEST_PATH.exists() and MANIFEST_PATH.read_text(encoding="utf-8") == manifest_text()


def main() -> int:
    parser = argparse.ArgumentParser(description="生成或检查 OpenAPI 契约清单。")
    parser.add_argument(
        "--write",
        action="store_true",
        help="写入当前 OpenAPI 契约清单；省略时只检查是否同步。",
    )
    args = parser.parse_args()
    current = manifest_text()
    if args.write:
        MANIFEST_PATH.write_text(current, encoding="utf-8")
        print(f"已更新 OpenAPI 契约清单：{MANIFEST_PATH}")
        return 0
    if not MANIFEST_PATH.exists():
        print("缺少 OpenAPI 契约清单，请运行 --write 生成。")
        return 1
    if MANIFEST_PATH.read_text(encoding="utf-8") != current:
        print("OpenAPI 契约已变化，请审查差异后运行 --write 更新。")
        return 1
    print("OpenAPI 契约清单与当前应用一致。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
