#!/usr/bin/env python3
"""精确校验 WealthOS 前端消费的 OpenAPI 路径与 HTTP 方法。"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import cast

ROOT = Path(__file__).resolve().parents[1]
HTTP_METHODS = frozenset({"delete", "get", "head", "options", "patch", "post", "put"})
HELPER_METHODS = {
    "getJson": "get",
    "patchJson": "patch",
    "postJson": "post",
    "putJson": "put",
}
RETIRED_PATH_PREFIXES = (
    "/api/v1/strategies",
    "/api/v1/signals",
    "/api/v1/strategy-runs",
    "/api/v1/backtests",
    "/api/v1/portfolio-optimizations",
    "/api/v1/research/factor-models",
)
RETIRED_FILES = (
    "apps/web/src/lib/api/optimization.ts",
    "apps/web/src/types/backtest.ts",
    "apps/web/src/types/optimization.ts",
    "apps/web/src/types/strategy.ts",
    "apps/web/src/features/trading/trading-optimization-panel.tsx",
    "apps/web/src/features/research/research-action-model.ts",
    "apps/web/src/features/research/research-analysis-charts.tsx",
    "apps/web/src/features/research/research-run-review-controls.tsx",
    "apps/web/src/features/research/research-signal-panel.tsx",
    "apps/web/src/features/research/research-strategy-lifecycle-controls.tsx",
    "apps/web/src/features/research/research-strategy-model.ts",
)


@dataclass(frozen=True)
class Expression:
    source: str


@dataclass(frozen=True)
class StringLiteral:
    parts: tuple[str | Expression, ...]
    start: int
    end: int


@dataclass(frozen=True)
class OperationUse:
    literal: StringLiteral
    method: str


def _load_openapi_operations(root: Path) -> dict[str, set[str]]:
    manifest = root / "apps/api/openapi-schema-manifest.json"
    document = cast(dict[str, object], json.loads(manifest.read_text(encoding="utf-8")))
    paths = document.get("paths")
    if not isinstance(paths, dict):
        raise ValueError("OpenAPI manifest 缺少 paths object。")
    operations: dict[str, set[str]] = {}
    for raw_path, raw_item in paths.items():
        if not isinstance(raw_item, dict):
            raise ValueError(f"OpenAPI path item 不是 object：{raw_path}。")
        path = str(raw_path).rstrip("/")
        operations[path] = {str(method).lower() for method in raw_item if method in HTTP_METHODS}
    return operations


def _production_sources(root: Path) -> list[Path]:
    web_source = root / "apps/web/src"
    return [
        path
        for path in sorted(web_source.rglob("*"))
        if path.suffix in {".ts", ".tsx"}
        and ".test." not in path.name
        and path.name != "openapi.generated.ts"
    ]


def _skip_simple_string(source: str, start: int) -> int:
    quote = source[start]
    index = start + 1
    while index < len(source):
        if source[index] == "\\":
            index += 2
        elif source[index] == quote:
            return index + 1
        else:
            index += 1
    return len(source)


def _read_expression(source: str, start: int) -> tuple[str, int]:
    depth = 1
    index = start
    while index < len(source):
        if source.startswith("//", index):
            newline = source.find("\n", index + 2)
            index = len(source) if newline < 0 else newline + 1
        elif source.startswith("/*", index):
            closing = source.find("*/", index + 2)
            index = len(source) if closing < 0 else closing + 2
        elif source[index] in {"'", '"'}:
            index = _skip_simple_string(source, index)
        elif source[index] == "`":
            _literal, index = _read_string_literal(source, index)
        elif source[index] == "{":
            depth += 1
            index += 1
        elif source[index] == "}":
            depth -= 1
            if depth == 0:
                return source[start:index], index + 1
            index += 1
        else:
            index += 1
    return source[start:], len(source)


def _read_string_literal(source: str, start: int) -> tuple[StringLiteral, int]:
    quote = source[start]
    if quote in {"'", '"'}:
        end = _skip_simple_string(source, start)
        content_end = end - 1 if source[end - 1 : end] == quote else end
        return StringLiteral((source[start + 1 : content_end],), start, end), end

    parts: list[str | Expression] = []
    buffer: list[str] = []
    index = start + 1
    while index < len(source):
        if source[index] == "\\":
            buffer.append(source[index : index + 2])
            index += 2
        elif source[index] == "`":
            parts.append("".join(buffer))
            return StringLiteral(tuple(parts), start, index + 1), index + 1
        elif source.startswith("${", index):
            parts.append("".join(buffer))
            buffer = []
            expression, index = _read_expression(source, index + 2)
            parts.append(Expression(expression))
        else:
            buffer.append(source[index])
            index += 1
    parts.append("".join(buffer))
    return StringLiteral(tuple(parts), start, len(source)), len(source)


def _string_literals(source: str) -> list[StringLiteral]:
    literals: list[StringLiteral] = []
    index = 0
    while index < len(source):
        if source.startswith("//", index):
            newline = source.find("\n", index + 2)
            index = len(source) if newline < 0 else newline + 1
        elif source.startswith("/*", index):
            closing = source.find("*/", index + 2)
            index = len(source) if closing < 0 else closing + 2
        elif source[index] in {"'", '"', "`"}:
            literal, index = _read_string_literal(source, index)
            literals.append(literal)
        else:
            index += 1
    return literals


def _is_query_expression(expression: str) -> bool:
    compact = re.sub(r"\s+", "", expression).lower()
    return (
        "?`?" in compact
        or compact in {"query", "params", "params.tostring()", "querystring"}
        or compact.startswith("query?")
    )


def _path_from_parts(parts: tuple[str | Expression, ...], part_index: int, marker: int) -> str:
    allowed = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_./{}:-")
    normalized: list[str] = []
    for index, part in enumerate(parts[part_index:], start=part_index):
        if isinstance(part, str):
            candidate = part[marker:] if index == part_index else part
            accepted: list[str] = []
            for character in candidate:
                if character not in allowed:
                    return "".join(normalized + accepted).rstrip("/")
                accepted.append(character)
            normalized.extend(accepted)
        elif _is_query_expression(part.source):
            break
        else:
            normalized.append("{*}")
    return "".join(normalized).rstrip("/")


def _api_paths(literal: StringLiteral) -> list[str]:
    paths: list[str] = []
    for part_index, part in enumerate(literal.parts):
        if not isinstance(part, str):
            continue
        for match in re.finditer(r"/api/v1/", part):
            path = _path_from_parts(literal.parts, part_index, match.start())
            if path and path not in paths:
                paths.append(path)
    return paths


def _normalize_api_path(literal: StringLiteral) -> str | None:
    paths = _api_paths(literal)
    return paths[0] if paths else None


def _matching_openapi_paths(candidate: str, operations: dict[str, set[str]]) -> list[str]:
    candidate_segments = candidate.split("/")
    matches: list[str] = []
    for path in operations:
        path_segments = path.split("/")
        if len(candidate_segments) != len(path_segments):
            continue
        if all(
            candidate_segment == path_segment
            or (
                path_segment.startswith("{")
                and path_segment.endswith("}")
                and (candidate_segment == "{*}" or "{" not in candidate_segment)
            )
            for candidate_segment, path_segment in zip(candidate_segments, path_segments)
        ):
            matches.append(path)
    return matches


def _skip_space(source: str, index: int) -> int:
    while index < len(source) and source[index].isspace():
        index += 1
    return index


def _find_matching_angle(source: str, start: int) -> int | None:
    depth = 0
    index = start
    while index < len(source):
        if source[index] in {"'", '"', "`"}:
            _literal, index = _read_string_literal(source, index)
        elif source[index] == "<":
            depth += 1
            index += 1
        elif source[index] == ">":
            depth -= 1
            index += 1
            if depth == 0:
                return index
        else:
            index += 1
    return None


def _named_call_openings(source: str, name: str) -> list[int]:
    openings: list[int] = []
    pattern = re.compile(rf"(?<![A-Za-z0-9_$]){re.escape(name)}(?![A-Za-z0-9_$])")
    for match in pattern.finditer(source):
        index = _skip_space(source, match.end())
        if index < len(source) and source[index] == "<":
            angle_end = _find_matching_angle(source, index)
            if angle_end is None:
                continue
            index = _skip_space(source, angle_end)
        if index < len(source) and source[index] == "(":
            openings.append(index)
    return openings


def _find_call_end(source: str, opening: int) -> int:
    depth = 0
    index = opening
    while index < len(source):
        if source.startswith("//", index):
            newline = source.find("\n", index + 2)
            index = len(source) if newline < 0 else newline + 1
        elif source.startswith("/*", index):
            closing = source.find("*/", index + 2)
            index = len(source) if closing < 0 else closing + 2
        elif source[index] in {"'", '"', "`"}:
            _literal, index = _read_string_literal(source, index)
        elif source[index] == "(":
            depth += 1
            index += 1
        elif source[index] == ")":
            depth -= 1
            index += 1
            if depth == 0:
                return index
        else:
            index += 1
    return len(source)


def _call_method(source: str, opening: int, default: str) -> str:
    call = source[opening : _find_call_end(source, opening)]
    match = re.search(r'\bmethod\s*:\s*["\']([A-Za-z]+)["\']', call)
    return match.group(1).lower() if match else default


def _operation_uses(source: str, errors: list[str], relative: str) -> list[OperationUse]:
    uses: list[OperationUse] = []
    if relative != "apps/web/src/lib/api/core.ts":
        for helper, method in HELPER_METHODS.items():
            for opening in _named_call_openings(source, helper):
                start = _skip_space(source, opening + 1)
                if start >= len(source) or source[start] not in {"'", '"', "`"}:
                    line = source.count("\n", 0, opening) + 1
                    errors.append(f"{relative}:{line} 的 {helper} 路径不是可静态审计的字符串。")
                    continue
                literal, _end = _read_string_literal(source, start)
                if _normalize_api_path(literal) is None:
                    line = source.count("\n", 0, start) + 1
                    errors.append(f"{relative}:{line} 的 {helper} 未使用完整 /api/v1 路径。")
                    continue
                uses.append(OperationUse(literal, method))

    for opening in _named_call_openings(source, "this.request"):
        start = _skip_space(source, opening + 1)
        if start >= len(source) or source[start] not in {"'", '"', "`"}:
            line = source.count("\n", 0, opening) + 1
            errors.append(f"{relative}:{line} 的 this.request 路径不是可静态审计的字符串。")
            continue
        literal, _end = _read_string_literal(source, start)
        if _normalize_api_path(literal) is None:
            line = source.count("\n", 0, start) + 1
            errors.append(f"{relative}:{line} 的 this.request 未使用完整 /api/v1 路径。")
            continue
        uses.append(OperationUse(literal, _call_method(source, opening, "get")))

    for opening in _named_call_openings(source, "fetch"):
        start = _skip_space(source, opening + 1)
        if start >= len(source) or source[start] not in {"'", '"', "`"}:
            continue
        literal, _end = _read_string_literal(source, start)
        if _normalize_api_path(literal) is not None:
            uses.append(OperationUse(literal, _call_method(source, opening, "get")))
    return uses


def validate(repository_root: Path = ROOT) -> list[str]:
    root = repository_root.resolve()
    errors: list[str] = []
    operations = _load_openapi_operations(root)
    for relative in RETIRED_FILES:
        if (root / relative).exists():
            errors.append(f"M6.16 已退役前端文件仍存在：{relative}。")

    for source_path in _production_sources(root):
        source = source_path.read_text(encoding="utf-8")
        relative = source_path.relative_to(root).as_posix()
        for literal in _string_literals(source):
            line = source.count("\n", 0, literal.start) + 1
            for candidate in _api_paths(literal):
                if any(candidate.startswith(prefix) for prefix in RETIRED_PATH_PREFIXES):
                    errors.append(f"{relative}:{line} 仍消费 M6.16 已退役 API：{candidate}。")
                elif not _matching_openapi_paths(candidate, operations):
                    errors.append(f"{relative}:{line} 的完整 API 路径未由 OpenAPI 发布：{candidate}。")

        for use in _operation_uses(source, errors, relative):
            candidate = _normalize_api_path(use.literal)
            if candidate is None:
                continue
            matches = _matching_openapi_paths(candidate, operations)
            if matches and not any(use.method in operations[path] for path in matches):
                line = source.count("\n", 0, use.literal.start) + 1
                published = sorted({method.upper() for path in matches for method in operations[path]})
                errors.append(
                    f"{relative}:{line} 的 {use.method.upper()} {candidate} 未由 OpenAPI 发布；"
                    f"该路径仅允许 {','.join(published)}。"
                )
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description="校验前端 API 路径模板与 HTTP 方法契约。")
    parser.add_argument("--repository-root", type=Path, default=ROOT)
    args = parser.parse_args()
    try:
        errors = validate(args.repository_root)
    except (OSError, ValueError, json.JSONDecodeError) as error:
        print(f"M6.21 前端 API 契约校验无法执行：{error}", file=sys.stderr)
        return 1
    if errors:
        print("M6.21 前端 API 契约校验失败：", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        return 1
    print("M6.21 前端 API 路径模板与 HTTP 方法均与当前 OpenAPI 契约一致。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
