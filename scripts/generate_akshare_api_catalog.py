#!/usr/bin/env python3
"""从 AKShare 官方数据字典生成本地原始 API 能力目录。"""

from __future__ import annotations

import argparse
import inspect
import json
import re
import urllib.request
from collections import defaultdict, deque
from html.parser import HTMLParser
from importlib import import_module
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = (
    ROOT
    / "apps/api/app/infrastructure/data/catalogs/akshare_api_catalog.json"
)
USER_AGENT = "WealthQuant AKShare catalog generator/1.0"
HEADING_PATTERN = re.compile(r"^(#{2,6})\s+(.+?)\s*$")
INTERFACE_PATTERN = re.compile(r"^接口:\s*([A-Za-z_][A-Za-z0-9_]*)\s*$")
MARKDOWN_LINK_PATTERN = re.compile(r"\[([^]]+)]\([^)]+\)")
MARKDOWN_EMPHASIS_PATTERN = re.compile(r"(\*\*|__)(.+?)\1")
MARKDOWN_CODE_PATTERN = re.compile(r"`([^`]+)`")

SOURCES = (
    {
        "code": "stock",
        "title": "AKShare 股票数据",
        "markdown_url": "https://akshare.akfamily.xyz/_sources/data/stock/stock.md.txt",
        "documentation_url": "https://akshare.akfamily.xyz/data/stock/stock.html",
    },
    {
        "code": "futures",
        "title": "AKShare 期货数据",
        "markdown_url": "https://akshare.akfamily.xyz/_sources/data/futures/futures.md.txt",
        "documentation_url": "https://akshare.akfamily.xyz/data/futures/futures.html",
    },
    {
        "code": "bond",
        "title": "AKShare 债券数据",
        "markdown_url": "https://akshare.akfamily.xyz/_sources/data/bond/bond.md.txt",
        "documentation_url": "https://akshare.akfamily.xyz/data/bond/bond.html",
    },
    {
        "code": "option",
        "title": "AKShare 期权数据",
        "markdown_url": "https://akshare.akfamily.xyz/_sources/data/option/option.md.txt",
        "documentation_url": "https://akshare.akfamily.xyz/data/option/option.html",
    },
    {
        "code": "fx",
        "title": "AKShare 外汇数据",
        "markdown_url": "https://akshare.akfamily.xyz/_sources/data/fx/fx.md.txt",
        "documentation_url": "https://akshare.akfamily.xyz/data/fx/fx.html",
    },
    {
        "code": "currency",
        "title": "AKShare 货币数据",
        "markdown_url": "https://akshare.akfamily.xyz/_sources/data/currency/currency.md.txt",
        "documentation_url": "https://akshare.akfamily.xyz/data/currency/currency.html",
    },
    {
        "code": "spot",
        "title": "AKShare 现货数据",
        "markdown_url": "https://akshare.akfamily.xyz/_sources/data/spot/spot.md.txt",
        "documentation_url": "https://akshare.akfamily.xyz/data/spot/spot.html",
    },
    {
        "code": "interest_rate",
        "title": "AKShare 利率数据",
        "markdown_url": "https://akshare.akfamily.xyz/_sources/data/interest_rate/interest_rate.md.txt",
        "documentation_url": "https://akshare.akfamily.xyz/data/interest_rate/interest_rate.html",
    },
    {
        "code": "fund_private",
        "title": "AKShare 私募基金数据",
        "markdown_url": "https://akshare.akfamily.xyz/_sources/data/fund/fund_private.md.txt",
        "documentation_url": "https://akshare.akfamily.xyz/data/fund/fund_private.html",
    },
    {
        "code": "fund_public",
        "title": "AKShare 公募基金数据",
        "markdown_url": "https://akshare.akfamily.xyz/_sources/data/fund/fund_public.md.txt",
        "documentation_url": "https://akshare.akfamily.xyz/data/fund/fund_public.html",
    },
    {
        "code": "index",
        "title": "AKShare 指数数据",
        "markdown_url": "https://akshare.akfamily.xyz/_sources/data/index/index.md.txt",
        "documentation_url": "https://akshare.akfamily.xyz/data/index/index.html",
    },
    {
        "code": "macro",
        "title": "AKShare 宏观数据",
        "markdown_url": "https://akshare.akfamily.xyz/_sources/data/macro/macro.md.txt",
        "documentation_url": "https://akshare.akfamily.xyz/data/macro/macro.html",
    },
    {
        "code": "dc",
        "title": "AKShare 加密货币数据",
        "markdown_url": "https://akshare.akfamily.xyz/_sources/data/dc/dc.md.txt",
        "documentation_url": "https://akshare.akfamily.xyz/data/dc/dc.html",
    },
    {
        "code": "bank",
        "title": "AKShare 银行数据",
        "markdown_url": "https://akshare.akfamily.xyz/_sources/data/bank/bank.md.txt",
        "documentation_url": "https://akshare.akfamily.xyz/data/bank/bank.html",
    },
    {
        "code": "article",
        "title": "AKShare 专题研究数据",
        "markdown_url": "https://akshare.akfamily.xyz/_sources/data/article/article.md.txt",
        "documentation_url": "https://akshare.akfamily.xyz/data/article/article.html",
    },
    {
        "code": "energy",
        "title": "AKShare 能源数据",
        "markdown_url": "https://akshare.akfamily.xyz/_sources/data/energy/energy.md.txt",
        "documentation_url": "https://akshare.akfamily.xyz/data/energy/energy.html",
    },
    {
        "code": "event",
        "title": "AKShare 迁徙数据",
        "markdown_url": "https://akshare.akfamily.xyz/_sources/data/event/event.md.txt",
        "documentation_url": "https://akshare.akfamily.xyz/data/event/event.html",
    },
    {
        "code": "hf",
        "title": "AKShare 高频数据",
        "markdown_url": "https://akshare.akfamily.xyz/_sources/data/hf/hf.md.txt",
        "documentation_url": "https://akshare.akfamily.xyz/data/hf/hf.html",
    },
    {
        "code": "nlp",
        "title": "AKShare 自然语言处理",
        "markdown_url": "https://akshare.akfamily.xyz/_sources/data/nlp/nlp.md.txt",
        "documentation_url": "https://akshare.akfamily.xyz/data/nlp/nlp.html",
    },
    {
        "code": "qdii",
        "title": "AKShare QDII 数据",
        "markdown_url": "https://akshare.akfamily.xyz/_sources/data/qdii/qdii.md.txt",
        "documentation_url": "https://akshare.akfamily.xyz/data/qdii/qdii.html",
    },
    {
        "code": "others",
        "title": "AKShare 另类数据",
        "markdown_url": "https://akshare.akfamily.xyz/_sources/data/others/others.md.txt",
        "documentation_url": "https://akshare.akfamily.xyz/data/others/others.html",
    },
    {
        "code": "tool",
        "title": "AKShare 工具箱",
        "markdown_url": "https://akshare.akfamily.xyz/_sources/data/tool/tool.md.txt",
        "documentation_url": "https://akshare.akfamily.xyz/data/tool/tool.html",
    },
)

_PACKAGE_GROUP_TITLES = {
    "air": "环境数据",
    "article": "专题研究数据",
    "bank": "银行数据",
    "bond": "债券数据",
    "cal": "指标计算",
    "crypto": "加密货币数据",
    "currency": "货币数据",
    "economic": "宏观数据",
    "energy": "能源数据",
    "event": "事件与迁徙数据",
    "forex": "外汇数据",
    "fortune": "财富榜单数据",
    "fund": "基金数据",
    "futures": "期货数据",
    "futures_derivative": "期货衍生数据",
    "fx": "外汇数据",
    "hf": "高频数据",
    "index": "指数数据",
    "interest_rate": "利率数据",
    "movie": "影视数据",
    "news": "资讯数据",
    "nlp": "自然语言处理",
    "option": "期权数据",
    "other": "另类数据",
    "pro": "AKShare Pro",
    "qdii": "QDII 数据",
    "qhkc_web": "奇货可查",
    "rate": "利率数据",
    "reits": "REITs 数据",
    "spot": "现货数据",
    "stock": "股票数据",
    "stock_feature": "股票专题数据",
    "stock_fundamental": "股票基本面数据",
    "tool": "工具箱",
    "utils": "工具箱",
}
_PACKAGE_COMPATIBILITY_ALIASES = {"stock_zh_a_tick_tx": "stock_zh_a_tick_tx_js"}


class _ApiAnchorParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._sections: list[str] = []
        self._paragraph: list[str] | None = None
        self._paragraph_section: str | None = None
        self.anchors: dict[str, deque[str]] = defaultdict(deque)

    def handle_starttag(
        self,
        tag: str,
        attrs: list[tuple[str, str | None]],
    ) -> None:
        if tag == "section":
            section_id = dict(attrs).get("id")
            self._sections.append(section_id or "")
        elif tag == "p":
            self._paragraph = []
            self._paragraph_section = next(
                (item for item in reversed(self._sections) if item),
                None,
            )

    def handle_data(self, data: str) -> None:
        if self._paragraph is not None:
            self._paragraph.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "p" and self._paragraph is not None:
            text = "".join(self._paragraph).strip()
            matched = INTERFACE_PATTERN.fullmatch(text)
            if matched is not None and self._paragraph_section is not None:
                self.anchors[matched.group(1)].append(self._paragraph_section)
            self._paragraph = None
            self._paragraph_section = None
        elif tag == "section" and self._sections:
            self._sections.pop()


def _fetch(url: str) -> str:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=60) as response:  # noqa: S310
        return response.read().decode("utf-8")


def _plain_heading(value: str) -> str:
    return _plain_text(value)


def _plain_text(value: str) -> str:
    """移除仅用于官方 Markdown 展示的标记，保留可读的接口说明。"""

    text = MARKDOWN_LINK_PATTERN.sub(r"\1", value)
    text = MARKDOWN_EMPHASIS_PATTERN.sub(r"\2", text)
    return MARKDOWN_CODE_PATTERN.sub(r"\1", text).strip()


def _package_functions() -> dict[str, object]:
    package = import_module("akshare")
    functions: dict[str, object] = {}
    for name in dir(package):
        if name.startswith("_"):
            continue
        value = getattr(package, name)
        if inspect.isfunction(value) or inspect.isbuiltin(value):
            functions[name] = value
        elif callable(value) and type(value).__name__ == "_lru_cache_wrapper":
            functions[name] = value
    return functions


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
        description = "包原生接口参数。"
        if default is not inspect.Parameter.empty:
            description = f"包原生接口参数，默认值为 {default!r}。"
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
    module_group = parts[1] if len(parts) > 1 else "other"
    group_title = _PACKAGE_GROUP_TITLES.get(module_group, "其他数据")
    return {
        "api_name": api_name,
        "display_name": summary or api_name,
        "description": summary or f"AKShare 包提供的 {api_name} 原生接口。",
        "documentation_url": "https://akshare.akfamily.xyz/data/index.html",
        "group_code": "package_additions",
        "group_title": "AKShare 包补充接口",
        "category_path": [group_title],
        "parameters": _signature_parameters(function),
    }


def _parse_table_row(line: str) -> list[str] | None:
    if not line.startswith("|") or not line.endswith("|"):
        return None
    return [item.strip() for item in line.strip("|").split("|")]


def _parameters(lines: list[str], start: int) -> tuple[list[dict[str, str]], int]:
    index = start
    while index < len(lines) and not lines[index].startswith("|"):
        if lines[index].strip() and index > start:
            return [], index
        index += 1
    rows: list[list[str]] = []
    while index < len(lines):
        row = _parse_table_row(lines[index])
        if row is None:
            break
        rows.append(row)
        index += 1
    result: list[dict[str, str]] = []
    for row in rows[2:]:
        if len(row) < 3 or row[0] == "-":
            continue
        result.append(
            {
                "name": row[0].strip("`"),
                "type": _plain_text(row[1]),
                "description": _plain_text(row[2]),
            }
        )
    return result, index


def _parse_markdown(
    markdown: str,
    *,
    group_code: str,
    group_title: str,
    documentation_url: str,
    anchors: dict[str, deque[str]],
) -> list[dict[str, object]]:
    lines = markdown.splitlines()
    headings: dict[int, str] = {}
    records: list[dict[str, object]] = []
    current: dict[str, object] | None = None
    index = 0
    while index < len(lines):
        line = lines[index].strip()
        heading = HEADING_PATTERN.fullmatch(line)
        if heading is not None:
            level = len(heading.group(1))
            headings[level] = _plain_heading(heading.group(2))
            for deeper in tuple(key for key in headings if key > level):
                headings.pop(deeper)
            index += 1
            continue
        interface = INTERFACE_PATTERN.fullmatch(line)
        if interface is not None:
            if current is not None:
                records.append(current)
            api_name = interface.group(1)
            path = [headings[level] for level in sorted(headings)]
            if not path or path[0] != group_title:
                path.insert(0, group_title)
            anchor = anchors[api_name].popleft() if anchors[api_name] else None
            current = {
                "api_name": api_name,
                "display_name": path[-1],
                "description": "AKShare 官方数据接口。",
                "documentation_url": (
                    f"{documentation_url}#{anchor}" if anchor else documentation_url
                ),
                "group_code": group_code,
                "group_title": group_title,
                "category_path": path[1:-1],
                "parameters": [],
            }
            index += 1
            continue
        if current is not None and line.startswith("描述:"):
            current["description"] = _plain_text(line.removeprefix("描述:"))
        elif current is not None and line == "输入参数":
            parsed, index = _parameters(lines, index + 1)
            current["parameters"] = parsed
            continue
        index += 1
    if current is not None:
        records.append(current)
    return records


def generate() -> dict[str, object]:
    package_functions = _package_functions()
    locally_supported = set(package_functions) | set(_PACKAGE_COMPATIBILITY_ALIASES)
    groups: list[dict[str, object]] = []
    seen: set[str] = set()
    for source in SOURCES:
        parser = _ApiAnchorParser()
        parser.feed(_fetch(str(source["documentation_url"])))
        documented_apis = _parse_markdown(
            _fetch(str(source["markdown_url"])),
            group_code=str(source["code"]),
            group_title=str(source["title"]),
            documentation_url=str(source["documentation_url"]),
            anchors=parser.anchors,
        )
        apis: list[dict[str, object]] = []
        group_seen: set[str] = set()
        for item in documented_apis:
            api_name = str(item["api_name"])
            if api_name not in locally_supported or api_name in group_seen:
                continue
            group_seen.add(api_name)
            apis.append(item)
        duplicates = seen.intersection(str(item["api_name"]) for item in apis)
        if duplicates:
            names = ", ".join(sorted(duplicates))
            raise RuntimeError(f"不同目录出现重复接口名：{names}")
        seen.update(str(item["api_name"]) for item in apis)
        groups.append(
            {
                "code": source["code"],
                "title": source["title"],
                "documentation_url": source["documentation_url"],
                "apis": apis,
            }
        )
    additions = [
        _package_record(api_name, package_functions[api_name])
        for api_name in sorted(set(package_functions) - seen)
    ]
    if additions:
        groups.append(
            {
                "code": "package_additions",
                "title": "AKShare 包补充接口",
                "documentation_url": "https://akshare.akfamily.xyz/data/index.html",
                "apis": additions,
            }
        )
        seen.update(str(item["api_name"]) for item in additions)
    missing = locally_supported - seen
    if missing:
        raise RuntimeError(f"AKShare 本地接口未进入目录：{', '.join(sorted(missing))}")
    return {
        "source": "AKShare 官方数据字典",
        "source_url": "https://akshare.akfamily.xyz/data/index.html",
        "groups": groups,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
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
