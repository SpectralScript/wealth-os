#!/usr/bin/env python3
"""校验 WealthOS 当前页面、导航和代码深链均已登记迁移去向。"""

from __future__ import annotations

import argparse
import fnmatch
import re
import sys
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

PAGE_ID_PATTERN = re.compile(r"URL-PAGE-\d{3}")
NAV_ID_PATTERN = re.compile(r"URL-NAV-\d{3}")
WORKSPACE_ID_PATTERN = re.compile(r"URL-WS-[A-Z]+-\d{2}")
LINK_ID_PATTERN = re.compile(r"URL-LINK-\d{3}")
SOURCE_ID_PATTERN = re.compile(r"URL-SRC-\d{3}")
CODE_TOKEN_PATTERN = re.compile(r"`([^`]+)`")
PAGE_PATH_PATTERN = re.compile(r"apps/web/src/app/.+/page\.tsx|apps/web/src/app/page\.tsx")
ROUTE_LITERAL_PATTERN = re.compile(r"""["'`](/(?!api(?:/|$))[^"'`\s]*)["'`]""")
ROUTE_CONSUMER_PATTERN = re.compile(
    r"<Link\b|router\.(?:push|replace)\s*\(|\b(?:redirect|permanentRedirect)\s*\("
)
ROUTE_HINT_PATTERN = re.compile(
    r"\bhref\b|router\.(?:push|replace)|\b(?:redirect|permanentRedirect)\s*\("
)
ALLOWED_AVAILABILITY = {"EXISTING", "PLANNED", "MIXED", "RETIREMENT"}
ALLOWED_PAGE_TYPES = {
    "PUBLIC",
    "AUTH",
    "OVERVIEW",
    "LIST",
    "DETAIL",
    "WORKSPACE",
    "COMPAT_REDIRECT",
    "COMPAT_DISPATCH",
    "RETIREMENT",
}
ALLOWED_STRATEGIES = {
    "KEEP",
    "REBUILD_IN_PLACE",
    "SERVER_REDIRECT",
    "COMPAT_DISPATCH",
    "RETIRE_WITH_RECOVERY",
}
ALLOWED_OBSERVATION = {"OBS-0", "OBS-30", "OBS-90", "OBS-DECISION"}
ALLOWED_TESTS = {
    "TEST-KEEP",
    "TEST-REDIRECT",
    "TEST-SPLIT",
    "TEST-AUTH",
    "TEST-RETIRE",
}
WORKSPACE_BASES = (
    "research",
    "quant",
    "portfolio",
    "risk",
    "decisions",
    "reviews",
    "tasks",
    "settings",
)


@dataclass(frozen=True)
class PageMapping:
    mapping_id: str
    current_url: str
    page_path: str
    current_behavior: str
    target: str
    availability: str
    page_type: str
    fact_module: str
    strategy: str
    observation: str
    test: str
    follow_up: str


def _table_cells(line: str) -> list[str]:
    if not line.startswith("|") or not line.endswith("|"):
        return []
    return [cell.strip() for cell in line.strip("|").split("|")]


def _format_items(items: Iterable[str]) -> str:
    return "、".join(sorted(items))


def _compare_exact(
    *, label: str, discovered: set[str], documented: set[str], errors: list[str]
) -> None:
    missing = discovered - documented
    stale = documented - discovered
    if missing:
        errors.append(f"{label}存在未登记项：{_format_items(missing)}。")
    if stale:
        errors.append(f"{label}存在已失效登记：{_format_items(stale)}。")


def _route_from_page(app_root: Path, path: Path) -> str:
    parts = [
        part
        for part in path.relative_to(app_root).parts[:-1]
        if not (part.startswith("(") and part.endswith(")"))
    ]
    return "/" + "/".join(parts)


def _discover_pages(repository_root: Path) -> dict[str, str]:
    app_root = repository_root / "apps/web/src/app"
    return {
        path.relative_to(repository_root).as_posix(): _route_from_page(app_root, path)
        for path in sorted(app_root.rglob("page.tsx"))
    }


def _parse_page_mapping(cells: list[str], line_number: int, errors: list[str]) -> PageMapping:
    if len(cells) != 12:
        errors.append(f"页面迁移表第 {line_number} 行应有 12 列，实际为 {len(cells)} 列。")
        cells = (cells + [""] * 12)[:12]
    (
        mapping_id,
        current_url_cell,
        page_path_cell,
        current_behavior,
        target,
        availability,
        page_type,
        fact_module,
        strategy,
        observation,
        test,
        follow_up,
    ) = cells
    current_urls = CODE_TOKEN_PATTERN.findall(current_url_cell)
    page_paths = [
        token
        for token in CODE_TOKEN_PATTERN.findall(page_path_cell)
        if PAGE_PATH_PATTERN.fullmatch(token)
    ]
    if len(current_urls) != 1 or not current_urls[0].startswith("/"):
        errors.append(f"{mapping_id} 必须登记一个当前 URL。")
    if len(page_paths) != 1:
        errors.append(f"{mapping_id} 必须登记一个 page.tsx 文件。")
    if availability not in ALLOWED_AVAILABILITY:
        errors.append(f"{mapping_id} 的目标可用性 {availability or '空'} 不合法。")
    if page_type not in ALLOWED_PAGE_TYPES:
        errors.append(f"{mapping_id} 的页面类型 {page_type or '空'} 不合法。")
    if strategy not in ALLOWED_STRATEGIES:
        errors.append(f"{mapping_id} 的迁移策略 {strategy or '空'} 不合法。")
    if observation not in ALLOWED_OBSERVATION:
        errors.append(f"{mapping_id} 的观察策略 {observation or '空'} 不合法。")
    if test not in ALLOWED_TESTS:
        errors.append(f"{mapping_id} 的测试策略 {test or '空'} 不合法。")
    for label, value in (
        ("当前行为", current_behavior),
        ("目标 URL", target),
        ("事实模块", fact_module),
        ("删除/实现任务", follow_up),
    ):
        if not value:
            errors.append(f"{mapping_id} 缺少{label}。")
    return PageMapping(
        mapping_id=mapping_id,
        current_url=current_urls[0] if current_urls else "",
        page_path=page_paths[0] if page_paths else "",
        current_behavior=current_behavior,
        target=target,
        availability=availability,
        page_type=page_type,
        fact_module=fact_module,
        strategy=strategy,
        observation=observation,
        test=test,
        follow_up=follow_up,
    )


def _parse_document(
    document: str, errors: list[str]
) -> tuple[
    list[PageMapping],
    set[str],
    set[str],
    set[str],
    dict[str, str],
]:
    pages: list[PageMapping] = []
    navigation_routes: set[str] = set()
    workspace_routes: set[str] = set()
    link_roots: set[str] = set()
    source_rules: dict[str, str] = {}
    seen_row_ids: list[str] = []

    for line_number, line in enumerate(document.splitlines(), start=1):
        cells = _table_cells(line)
        if not cells:
            continue
        row_id = cells[0]
        if PAGE_ID_PATTERN.fullmatch(row_id):
            seen_row_ids.append(row_id)
            pages.append(_parse_page_mapping(cells, line_number, errors))
        elif NAV_ID_PATTERN.fullmatch(row_id):
            seen_row_ids.append(row_id)
            if len(cells) != 5 or any(not cell for cell in cells):
                errors.append(f"导航迁移表第 {line_number} 行必须有 5 个非空字段。")
                continue
            navigation_routes.update(
                token for token in CODE_TOKEN_PATTERN.findall(cells[2]) if token.startswith("/")
            )
        elif WORKSPACE_ID_PATTERN.fullmatch(row_id):
            seen_row_ids.append(row_id)
            if len(cells) != 6 or any(not cell for cell in cells):
                errors.append(f"workspace 表第 {line_number} 行必须有 6 个非空字段。")
                continue
            workspace_routes.update(
                token for token in CODE_TOKEN_PATTERN.findall(cells[1]) if token.startswith("/")
            )
        elif LINK_ID_PATTERN.fullmatch(row_id):
            seen_row_ids.append(row_id)
            if len(cells) != 3 or any(not cell for cell in cells):
                errors.append(f"深链根路径表第 {line_number} 行必须有 3 个非空字段。")
                continue
            tokens = [
                token for token in CODE_TOKEN_PATTERN.findall(cells[1]) if token.startswith("/")
            ]
            if len(tokens) != 1:
                errors.append(f"{row_id} 必须登记一个当前根路径。")
            else:
                link_roots.add(tokens[0])
        elif SOURCE_ID_PATTERN.fullmatch(row_id):
            seen_row_ids.append(row_id)
            if len(cells) != 4 or any(not cell for cell in cells):
                errors.append(f"路由来源规则表第 {line_number} 行必须有 4 个非空字段。")
                continue
            patterns = CODE_TOKEN_PATTERN.findall(cells[1])
            if len(patterns) != 1:
                errors.append(f"{row_id} 必须登记一个路径规则。")
            else:
                source_rules[row_id] = patterns[0]

    duplicate_ids = {item for item, count in Counter(seen_row_ids).items() if count > 1}
    if duplicate_ids:
        errors.append(f"URL 清单 ID 重复：{_format_items(duplicate_ids)}。")
    return pages, navigation_routes, workspace_routes, link_roots, source_rules


def _discover_navigation_routes(repository_root: Path) -> set[str]:
    path = repository_root / "apps/web/src/components/layout/main-navigation.ts"
    return set(ROUTE_LITERAL_PATTERN.findall(path.read_text(encoding="utf-8")))


def _source_files(repository_root: Path) -> Iterable[Path]:
    root = repository_root / "apps/web/src"
    for path in sorted(root.rglob("*")):
        if path.suffix not in {".ts", ".tsx"}:
            continue
        if ".test." in path.name or path.name == "openapi.generated.ts":
            continue
        relative = path.relative_to(repository_root).as_posix()
        if "/lib/api/" in relative or "/app/api/" in relative:
            continue
        yield path


def _discover_route_sources(repository_root: Path) -> tuple[set[str], set[str], set[str]]:
    consumers: set[str] = set()
    literal_producers: set[str] = set()
    route_literals: set[str] = set()
    for path in _source_files(repository_root):
        source = path.read_text(encoding="utf-8")
        relative = path.relative_to(repository_root).as_posix()
        if ROUTE_CONSUMER_PATTERN.search(source):
            consumers.add(relative)
        literals = set(ROUTE_LITERAL_PATTERN.findall(source))
        if literals and ROUTE_HINT_PATTERN.search(source):
            literal_producers.add(relative)
            route_literals.update(literals)
    return consumers, literal_producers, route_literals


def _route_root(route: str) -> str:
    if route == "/":
        return route
    match = re.match(r"^/([^/?#${}]+)", route)
    return f"/{match.group(1)}" if match is not None else route


def _workspace_segment(source: str, key: str) -> str:
    start_marker = f"  {key}: {{"
    start = source.find(start_marker)
    if start < 0:
        return ""
    next_starts = [
        source.find(f"  {candidate}: {{", start + len(start_marker))
        for candidate in WORKSPACE_BASES
    ]
    ends = [index for index in next_starts if index >= 0]
    end = min(ends) if ends else len(source)
    return source[start:end]


def _discover_workspace_routes(repository_root: Path) -> set[str]:
    path = repository_root / "apps/web/src/components/layout/foundation-modules.ts"
    source = path.read_text(encoding="utf-8")
    result: set[str] = set()
    for key in WORKSPACE_BASES:
        segment = _workspace_segment(source, key)
        for value in re.findall(r'\bvalue:\s*"([^"]+)"', segment):
            result.add(f"/{key}/{value}")
        for aliases in re.findall(r"\baliases:\s*\[([^\]]+)\]", segment):
            for alias in re.findall(r'"([^"]+)"', aliases):
                result.add(f"/{key}/{alias}")
    return result


def _validate_page_coverage(
    repository_root: Path, mappings: list[PageMapping], errors: list[str]
) -> None:
    discovered = _discover_pages(repository_root)
    mapping_by_path: dict[str, PageMapping] = {}
    path_counts = Counter(mapping.page_path for mapping in mappings)
    duplicate_paths = {path for path, count in path_counts.items() if path and count > 1}
    if duplicate_paths:
        errors.append(f"page.tsx 重复登记：{_format_items(duplicate_paths)}。")
    url_counts = Counter(mapping.current_url for mapping in mappings)
    duplicate_urls = {url for url, count in url_counts.items() if url and count > 1}
    if duplicate_urls:
        errors.append(f"当前 URL 重复登记：{_format_items(duplicate_urls)}。")
    mapping_by_path.update(
        {mapping.page_path: mapping for mapping in mappings if mapping.page_path}
    )
    _compare_exact(
        label="App Router 页面",
        discovered=set(discovered),
        documented=set(mapping_by_path),
        errors=errors,
    )
    for path, current_url in discovered.items():
        mapping = mapping_by_path.get(path)
        if mapping is not None and mapping.current_url != current_url:
            errors.append(
                f"{mapping.mapping_id} 的当前 URL 应为 {current_url}，"
                f"实际为 {mapping.current_url}。"
            )
        if (
            mapping is not None
            and mapping.strategy == "SERVER_REDIRECT"
            and f"`{mapping.current_url}`" in mapping.target
        ):
            errors.append(f"{mapping.mapping_id} 的 redirect 目标回到当前 URL，可能形成循环。")


def _validate_source_rules(
    source_rules: dict[str, str], sources: set[str], errors: list[str]
) -> None:
    hits = Counter()
    for source in sorted(sources):
        matched = [
            rule_id for rule_id, pattern in source_rules.items() if fnmatch.fnmatch(source, pattern)
        ]
        if not matched:
            errors.append(f"路由来源文件未被规则覆盖：{source}。")
        elif len(matched) > 1:
            errors.append(f"路由来源文件被多条规则覆盖：{source} -> {', '.join(matched)}。")
        else:
            hits[matched[0]] += 1
    unused = set(source_rules) - set(hits)
    if unused:
        errors.append(f"路由来源规则未命中任何文件：{_format_items(unused)}。")


def validate(repository_root: Path, document_path: Path) -> list[str]:
    errors: list[str] = []
    if not document_path.is_file():
        return [f"URL 迁移清单不存在：{document_path}。"]
    document = document_path.read_text(encoding="utf-8")
    pages, nav_routes, workspace_routes, link_roots, source_rules = _parse_document(
        document, errors
    )
    _validate_page_coverage(repository_root, pages, errors)
    _compare_exact(
        label="主导航内部路径",
        discovered=_discover_navigation_routes(repository_root),
        documented=nav_routes,
        errors=errors,
    )
    known_workspace_routes = {route for route in workspace_routes if "[" not in route}
    unknown_workspace_routes = {route for route in workspace_routes if "[unknown]" in route}
    _compare_exact(
        label="已知 workspace/alias 路径",
        discovered=_discover_workspace_routes(repository_root),
        documented=known_workspace_routes,
        errors=errors,
    )
    required_unknowns = {f"/{base}/[unknown]" for base in WORKSPACE_BASES}
    _compare_exact(
        label="未知 workspace 恢复路径",
        discovered=required_unknowns,
        documented=unknown_workspace_routes,
        errors=errors,
    )
    consumers, literal_producers, route_literals = _discover_route_sources(repository_root)
    _compare_exact(
        label="代码深链根路径",
        discovered={_route_root(route) for route in route_literals},
        documented=link_roots,
        errors=errors,
    )
    _validate_source_rules(source_rules, consumers | literal_producers, errors)
    return errors


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--repository-root",
        type=Path,
        default=Path(__file__).resolve().parents[1],
    )
    parser.add_argument(
        "--document",
        type=Path,
        default=None,
        help="URL 迁移清单路径；默认读取 docs/project/wealth-os-url-migration-inventory.md。",
    )
    args = parser.parse_args(argv)
    repository_root = args.repository_root.resolve()
    document_path = (
        args.document.resolve()
        if args.document is not None
        else repository_root / "docs/project/wealth-os-url-migration-inventory.md"
    )
    errors = validate(repository_root, document_path)
    if errors:
        print("URL 迁移清单校验失败：", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        return 1
    consumers, literal_producers, route_literals = _discover_route_sources(repository_root)
    print(
        f"URL 迁移清单校验通过：{len(_discover_pages(repository_root))} 个页面、"
        f"{len(_discover_navigation_routes(repository_root))} 个主导航路径、"
        f"{len(_discover_workspace_routes(repository_root))} 个 workspace/alias、"
        f"{len({_route_root(route) for route in route_literals})} 个深链根路径、"
        f"{len(consumers)} 个路由消费者和 {len(literal_producers)} 个字面量生产文件均已覆盖。"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
