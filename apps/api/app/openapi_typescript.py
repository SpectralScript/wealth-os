import argparse
import json
import re
from pathlib import Path
from typing import Any

from app.main import app

GENERATED_PATH = (
    Path(__file__).resolve().parents[3]
    / "apps"
    / "web"
    / "src"
    / "types"
    / "openapi.generated.ts"
)
IDENTIFIER_PATTERN = re.compile(r"^[A-Za-z_$][A-Za-z0-9_$]*$")


def schema_reference(reference: str) -> str:
    name = reference.rsplit("/", maxsplit=1)[-1]
    return f"OpenApiSchemas[{json.dumps(name, ensure_ascii=False)}]"


def literal_type(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def union_type(items: list[dict[str, Any]], *, indent: int) -> str:
    variants = [schema_to_typescript(item, indent=indent) for item in items]
    return " | ".join(dict.fromkeys(variants)) or "unknown"


def schema_to_typescript(schema: dict[str, Any], *, indent: int = 0) -> str:
    if "$ref" in schema:
        return schema_reference(str(schema["$ref"]))
    if "const" in schema:
        return literal_type(schema["const"])
    if "enum" in schema:
        values = schema.get("enum", [])
        return " | ".join(literal_type(value) for value in values) or "never"
    if "anyOf" in schema:
        return union_type(schema["anyOf"], indent=indent)
    if "oneOf" in schema:
        return union_type(schema["oneOf"], indent=indent)
    if "allOf" in schema:
        parts = [schema_to_typescript(item, indent=indent) for item in schema["allOf"]]
        return " & ".join(parts) or "unknown"

    schema_type = schema.get("type")
    if isinstance(schema_type, list):
        return " | ".join(
            schema_to_typescript({**schema, "type": item}, indent=indent)
            for item in schema_type
        )
    if schema_type == "null":
        return "null"
    if schema_type == "string":
        return "string"
    if schema_type in {"integer", "number"}:
        return "number"
    if schema_type == "boolean":
        return "boolean"
    if schema_type == "array":
        item_type = schema_to_typescript(schema.get("items", {}), indent=indent)
        return f"Array<{item_type}>"

    properties = schema.get("properties")
    if isinstance(properties, dict):
        required = set(schema.get("required", []))
        lines = ["{"]
        child_indent = indent + 2
        prefix = " " * child_indent
        for name, property_schema in sorted(properties.items()):
            field_name = name if IDENTIFIER_PATTERN.fullmatch(name) else json.dumps(name)
            optional = "" if name in required else "?"
            field_type = schema_to_typescript(property_schema, indent=child_indent)
            lines.append(f"{prefix}{field_name}{optional}: {field_type};")
        lines.append(" " * indent + "}")
        return "\n".join(lines)

    additional = schema.get("additionalProperties")
    if isinstance(additional, dict):
        value_type = schema_to_typescript(additional, indent=indent)
        return f"Record<string, {value_type}>"
    if additional is True or schema_type == "object":
        return "Record<string, unknown>"
    return "unknown"


def generated_typescript() -> str:
    schemas = app.openapi().get("components", {}).get("schemas", {})
    lines = [
        "// 此文件由后端 OpenAPI 自动生成，请勿手工编辑。",
        "// 在 apps/api 目录运行：uv run python -m app.openapi_typescript --write",
        "",
        "export type OpenApiSchemas = {",
    ]
    for name, schema in sorted(schemas.items()):
        rendered = schema_to_typescript(schema, indent=2)
        lines.append(f"  {json.dumps(name, ensure_ascii=False)}: {rendered};")
    lines.extend(["};", ""])
    return "\n".join(lines)


def check_generated_typescript() -> bool:
    return (
        GENERATED_PATH.exists()
        and GENERATED_PATH.read_text(encoding="utf-8") == generated_typescript()
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="生成或检查 OpenAPI TypeScript 类型。")
    parser.add_argument(
        "--write",
        action="store_true",
        help="写入生成类型；省略时只检查制品是否同步。",
    )
    args = parser.parse_args()
    current = generated_typescript()
    if args.write:
        GENERATED_PATH.write_text(current, encoding="utf-8")
        print(f"已更新 OpenAPI TypeScript 类型：{GENERATED_PATH}")
        return 0
    if not GENERATED_PATH.exists() or GENERATED_PATH.read_text(encoding="utf-8") != current:
        print("OpenAPI TypeScript 类型未同步，请审查后运行 --write 更新。")
        return 1
    print("OpenAPI TypeScript 类型与当前应用一致。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
