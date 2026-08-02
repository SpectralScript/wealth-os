#!/usr/bin/env python3
"""从 TuShare Pro 官方文档生成包原生 API 能力目录。"""

from __future__ import annotations

import argparse
import inspect
import json
import re
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from html.parser import HTMLParser
from importlib import import_module
from pathlib import Path
from urllib.parse import urljoin

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = (
    ROOT
    / "apps/api/app/infrastructure/data/catalogs/tushare_api_catalog.json"
)
DOCUMENTATION_URL = "https://tushare.pro/document/2"
USER_AGENT = "WealthQuant TuShare catalog generator/1.0"
INTERFACE_PATTERN = re.compile(r"接口[：:]\s*([A-Za-z_][A-Za-z0-9_]*)")
DESCRIPTION_PATTERN = re.compile(r"描述[：:]\s*([^\n]+)")
DATA_DESCRIPTION_PATTERN = re.compile(r"数据说明[：:]\s*([^\n]+)")

_PACKAGE_GROUP_TITLES = {
    "coins": "数字货币",
    "fund": "基金数据",
    "futures": "期货数据",
    "internet": "行业与互联网数据",
    "pro": "Pro 工具",
    "stock": "股票与宏观数据",
    "util": "包工具",
}


@dataclass(frozen=True, slots=True)
class _DocumentLink:
    title: str
    url: str
    path: tuple[str, ...]


class _NavigationParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._tree_depth = 0
        self._li_stack: list[dict[str, object]] = []
        self._anchor: dict[str, object] | None = None
        self.links: list[_DocumentLink] = []

    def handle_starttag(
        self,
        tag: str,
        attrs: list[tuple[str, str | None]],
    ) -> None:
        attributes = dict(attrs)
        if tag == "div" and attributes.get("id") == "jstree":
            self._tree_depth = 1
            return
        if self._tree_depth == 0:
            return
        if tag == "div":
            self._tree_depth += 1
        elif tag == "li":
            self._li_stack.append({"title": "", "url": ""})
        elif tag == "a" and self._li_stack:
            self._anchor = {"parts": [], "url": attributes.get("href") or ""}

    def handle_data(self, data: str) -> None:
        if self._anchor is not None:
            parts = self._anchor["parts"]
            assert isinstance(parts, list)
            parts.append(data)

    def handle_endtag(self, tag: str) -> None:
        if self._tree_depth == 0:
            return
        if tag == "a" and self._anchor is not None and self._li_stack:
            parts = self._anchor["parts"]
            assert isinstance(parts, list)
            self._li_stack[-1]["title"] = "".join(parts).strip()
            self._li_stack[-1]["url"] = str(self._anchor["url"])
            self._anchor = None
        elif tag == "li" and self._li_stack:
            current = self._li_stack[-1]
            title = str(current["title"])
            relative_url = str(current["url"])
            if title and "doc_id=" in relative_url:
                path = tuple(
                    str(item["title"])
                    for item in self._li_stack
                    if str(item["title"])
                )
                self.links.append(
                    _DocumentLink(
                        title=title,
                        url=urljoin(DOCUMENTATION_URL, relative_url),
                        path=path,
                    )
                )
            self._li_stack.pop()
        elif tag == "div":
            self._tree_depth -= 1


class _DocumentParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._content_depth = 0
        self._capture_tag: str | None = None
        self._parts: list[str] = []
        self._row: list[str] | None = None
        self._cell: list[str] | None = None
        self._next_table_is_input = False
        self._input_table_depth = 0
        self.title = ""
        self.paragraphs: list[str] = []
        self.input_rows: list[list[str]] = []

    def handle_starttag(
        self,
        tag: str,
        attrs: list[tuple[str, str | None]],
    ) -> None:
        attributes = dict(attrs)
        classes = (attributes.get("class") or "").split()
        if tag == "div" and "content" in classes:
            self._content_depth = 1
            return
        if self._content_depth == 0:
            return
        if tag == "div":
            self._content_depth += 1
        elif tag in {"h1", "h2", "h3", "p"}:
            self._capture_tag = tag
            self._parts = []
        elif tag == "br" and self._capture_tag == "p":
            self._parts.append("\n")
        elif tag == "table" and self._next_table_is_input:
            self._input_table_depth = 1
            self._next_table_is_input = False
        elif tag == "table" and self._input_table_depth > 0:
            self._input_table_depth += 1
        elif tag == "tr" and self._input_table_depth > 0:
            self._row = []
        elif tag in {"td", "th"} and self._row is not None:
            self._cell = []

    def handle_data(self, data: str) -> None:
        if self._capture_tag is not None:
            self._parts.append(data)
        if self._cell is not None:
            self._cell.append(data)

    def handle_endtag(self, tag: str) -> None:
        if self._content_depth == 0:
            return
        if tag == self._capture_tag:
            text = "".join(self._parts).strip()
            if self._capture_tag in {"h1", "h2", "h3"} and not self.title:
                self.title = text
            elif self._capture_tag == "p":
                self.paragraphs.append(text)
                if "输入参数" in text:
                    self._next_table_is_input = True
            self._capture_tag = None
            self._parts = []
        elif tag in {"td", "th"} and self._cell is not None and self._row is not None:
            self._row.append("".join(self._cell).strip())
            self._cell = None
        elif tag == "tr" and self._row is not None:
            self.input_rows.append(self._row)
            self._row = None
        elif tag == "table" and self._input_table_depth > 0:
            self._input_table_depth -= 1
        elif tag == "div":
            self._content_depth -= 1


def _fetch(url: str) -> str:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    last_error: Exception | None = None
    for attempt in range(5):
        try:
            with urllib.request.urlopen(request, timeout=45) as response:  # noqa: S310
                return response.read().decode("utf-8")
        except Exception as exc:  # noqa: BLE001
            last_error = exc
            time.sleep(0.5 * (attempt + 1))
    raise RuntimeError(f"无法读取 TuShare 文档：{url}") from last_error


def _document_links(html: str) -> list[_DocumentLink]:
    parser = _NavigationParser()
    parser.feed(html)
    unique: dict[str, _DocumentLink] = {}
    for link in parser.links:
        unique.setdefault(link.url, link)
    return list(unique.values())


def _parse_document(link: _DocumentLink) -> list[dict[str, object]]:
    parser = _DocumentParser()
    parser.feed(_fetch(link.url))
    body = "\n".join(parser.paragraphs)
    api_names = tuple(dict.fromkeys(INTERFACE_PATTERN.findall(body)))
    if not api_names:
        return []
    description_match = DESCRIPTION_PATTERN.search(body)
    if description_match is None:
        description_match = DATA_DESCRIPTION_PATTERN.search(body)
    description = (
        description_match.group(1).strip()
        if description_match is not None
        else f"TuShare Pro 官方提供的{parser.title or link.title}接口。"
    )
    parameters = _input_parameters(parser.input_rows)
    category_path = link.path[1:-1] if len(link.path) > 1 else ()
    return [
        {
            "api_name": api_name,
            "display_name": parser.title or link.title,
            "description": description,
            "documentation_url": link.url,
            "category_path": category_path,
            "parameters": parameters,
        }
        for api_name in api_names
    ]


def _input_parameters(rows: list[list[str]]) -> list[dict[str, str]]:
    result: list[dict[str, str]] = []
    for row in rows:
        if len(row) < 3 or row[0] in {"名称", "参数"}:
            continue
        description = row[3] if len(row) > 3 else row[2]
        result.append(
            {
                "name": row[0],
                "type": row[1],
                "description": description,
            }
        )
    return result


def _package_functions() -> dict[str, object]:
    package = import_module("tushare")
    return {
        name: value
        for name in dir(package)
        if not name.startswith("_")
        and (
            inspect.isfunction(value := getattr(package, name))
            or inspect.isbuiltin(value)
        )
    }


def _signature_parameters(function: object) -> list[dict[str, str]]:
    try:
        signature = inspect.signature(function)
    except (TypeError, ValueError):
        return []
    result: list[dict[str, str]] = []
    for parameter in signature.parameters.values():
        if parameter.name in {"self", "cls"}:
            continue
        annotation = parameter.annotation
        type_name = (
            "未标注"
            if annotation is inspect.Parameter.empty
            else getattr(annotation, "__name__", str(annotation))
        )
        default = parameter.default
        description = "TuShare 包原生接口参数。"
        if default is not inspect.Parameter.empty:
            description = f"TuShare 包原生接口参数，默认值为 {default!r}。"
        result.append(
            {
                "name": parameter.name,
                "type": type_name,
                "description": description,
            }
        )
    return result


def _package_record(api_name: str, function: object) -> dict[str, object]:
    doc = inspect.getdoc(function) or ""
    summary = next((line.strip() for line in doc.splitlines() if line.strip()), "")
    module_name = str(getattr(function, "__module__", ""))
    parts = module_name.split(".")
    module_group = parts[1] if len(parts) > 1 else "util"
    return {
        "api_name": api_name,
        "display_name": summary or api_name,
        "description": summary or f"TuShare 包提供的 {api_name} 原生接口。",
        "documentation_url": "https://tushare.pro/document/1",
        "category_path": [_PACKAGE_GROUP_TITLES.get(module_group, "其他接口")],
        "parameters": _signature_parameters(function),
    }


def _with_package_functions(catalog: dict[str, object]) -> dict[str, object]:
    raw_groups = catalog.get("groups")
    if not isinstance(raw_groups, list):
        raise RuntimeError("TuShare API 目录缺少 groups。")
    groups = [
        group
        for group in raw_groups
        if isinstance(group, dict) and group.get("code") != "package_functions"
    ]
    seen = {
        str(api["api_name"])
        for group in groups
        for api in group.get("apis", [])
        if isinstance(api, dict) and "api_name" in api
    }
    package_functions = _package_functions()
    additions = [
        _package_record(api_name, package_functions[api_name])
        for api_name in sorted(set(package_functions) - seen)
    ]
    if additions:
        groups.append(
            {
                "code": "package_functions",
                "title": "TuShare 包级接口",
                "documentation_url": "https://tushare.pro/document/1",
                "apis": additions,
            }
        )
        seen.update(str(item["api_name"]) for item in additions)
    missing = set(package_functions) - seen
    if missing:
        raise RuntimeError(f"TuShare 本地接口未进入目录：{', '.join(sorted(missing))}")
    return {**catalog, "groups": groups}


def generate() -> dict[str, object]:
    links = _document_links(_fetch(DOCUMENTATION_URL))
    records_by_url: dict[str, list[dict[str, object]]] = {}
    with ThreadPoolExecutor(max_workers=6) as executor:
        futures = {executor.submit(_parse_document, link): link for link in links}
        for future in as_completed(futures):
            link = futures[future]
            records_by_url[link.url] = future.result()

    groups: list[dict[str, object]] = []
    seen: set[str] = set()
    top_level_links = [link for link in links if len(link.path) == 1]
    for group_index, top_level in enumerate(top_level_links, start=1):
        apis: list[dict[str, object]] = []
        for link in links:
            if not link.path or link.path[0] != top_level.title:
                continue
            for api in records_by_url.get(link.url, []):
                api_name = str(api["api_name"])
                if api_name in seen:
                    continue
                seen.add(api_name)
                apis.append(api)
        if apis:
            groups.append(
                {
                    "code": f"section_{group_index}",
                    "title": f"TuShare {top_level.title}",
                    "documentation_url": top_level.url,
                    "apis": apis,
                }
            )
    return _with_package_functions(
        {
            "source": "TuShare Pro 官方文档与本地包接口",
            "source_url": DOCUMENTATION_URL,
            "groups": groups,
        }
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument(
        "--package-only",
        action="store_true",
        help="保留现有官方文档目录，只按当前安装的 TuShare 包补齐接口。",
    )
    args = parser.parse_args()
    if args.package_only:
        if not args.output.exists():
            parser.error("--package-only 需要已有的目录文件。")
        existing = json.loads(args.output.read_text(encoding="utf-8"))
        if not isinstance(existing, dict):
            parser.error("现有目录文件必须是 JSON 对象。")
        catalog = _with_package_functions(existing)
        catalog["source"] = "TuShare Pro 官方文档与本地包接口"
    else:
        catalog = generate()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(catalog, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    counts = {
        str(group["title"]): len(group["apis"])  # type: ignore[arg-type]
        for group in catalog["groups"]  # type: ignore[union-attr]
    }
    print(f"已生成 {sum(counts.values())} 个接口：{counts}")


if __name__ == "__main__":
    main()
