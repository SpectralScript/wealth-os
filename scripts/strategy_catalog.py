"""仅从上线清单生成策略页面和前端名称字典。"""

import csv
import io
import json
import re
import sys
from dataclasses import asdict
from pathlib import Path

from app.infrastructure.wealth_quant.series.catalog import lineage

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output/strategy-catalog"
DOC = ROOT / "strategies"


def name_files(rows):
    labels = {}
    table = io.StringIO()
    writer = csv.writer(table, lineterminator="\n")
    writer.writerow(
        (
            "internal_code",
            "internal_series_name",
            "internal_name",
            "source_key",
            "legacy_name",
            "formal_series_name",
            "formal_name",
            "status",
        )
    )
    codes = set()
    titles = set()
    lines = [
        "# 策略名称对照表",
        "",
        "[导出表格](names.csv) · [命名规范](../docs/development/strategy-naming.md) · [代码与数据](README.md)",
        "",
        "仅登记已上架版本，研究编号和历史版本由 WealthQuant 管理。",
        "",
    ]

    def section(title):
        lines.extend(
            [
                f"## {title}",
                "",
                "| 内部代码 | 内部系列名称 | 内部名称 | 原键或对照 | 旧名 | 正式系列名称 | 正式名称 | 状态 |",
                "|---|---|---|---|---|---|---|---|",
            ]
        )

    def add(
        code, series, title, key, status, old=None, formal_series=None, formal=None
    ):
        if not re.fullmatch("[A-Z][A-Z0-9]*(-[A-Z0-9]+)*", code) or code in codes:
            raise ValueError(f"内部代码重复或不规范 {code}")
        if not title or not series or (series, title) in titles:
            raise ValueError(f"内部名称缺失或重复 {code}")
        writer.writerow((code, series, title, key, old, formal_series, formal, status))
        codes.add(code)
        titles.add((series, title))
        lines.append(
            "| "
            + " | ".join(
                v or "—"
                for v in (code, series, title, key, old, formal_series, formal, status)
            )
            + " |"
        )

    section("策略版本")
    for r in sorted(rows, key=lambda v: (v.series, v.branch, v.internal_code)):
        add(
            r.internal_code,
            r.internal_series_name,
            r.internal_name,
            r.code,
            r.status,
            r.legacy_name,
            r.formal_series_name,
            r.formal_name,
        )
        labels[r.code] = {
            k: v
            for k, v in asdict(r).items()
            if k
            in {
                "name",
                "legacy_name",
                "internal_code",
                "internal_name",
                "internal_series_name",
                "formal_series_name",
                "formal_name",
            }
        }
    labels = {r.code: labels[r.code] for r in rows}
    return {
        DOC / "names.csv": table.getvalue(),
        DOC / "names.md": "\n".join(lines) + "\n",
        ROOT / "apps/web/src/features/resonance/strategy-names.json": json.dumps(
            labels, ensure_ascii=False, indent=2
        )
        + "\n",
    }


def main():
    rows = lineage()
    files = name_files(rows)
    by_code = {r.code: r for r in rows}

    def page(entry):
        parts = [entry.code]
        while entry.parent:
            entry = by_code[entry.parent]
            parts.append(entry.code)
        return Path(entry.series, entry.branch, *reversed(parts), "README.md")

    index = [
        "# 已上线策略",
        "",
        "[名称对照表](names.md) · [维护规范](../docs/development/strategy-series.md)",
        "",
    ]
    for series in sorted({r.series for r in rows}):
        entries = [r for r in rows if r.series == series]
        title = entries[0].internal_series_name
        index.append(f"## [{title}]({series}/README.md)")
        index.append("")
        summary = [f"# {title}", "", "[返回总表](../README.md)", ""]
        for r in sorted(entries, key=page):
            if not all(
                re.fullmatch(r"[\w-]+", part) for part in (series, r.branch, r.code)
            ):
                raise ValueError(f"无效的策略路径 {r.code}")
            path = page(r)
            name = f"{r.code} · {r.name}"
            parent = f"（上级 {r.parent}）" if r.parent else ""
            index.append(f"- [{name}]({path}){parent}")
            summary.append(f"- [{name}]({path.relative_to(series)}){parent}")
            links = []
            if r.parent:
                links.append(f"[上级 {r.parent}](../README.md)")
            links.extend(
                f"[下级 {v.code}]({v.code}/README.md)"
                for v in entries
                if v.parent == r.code
            )
            links.append(f"[系列总表]({'../' * (len(path.parts) - 2)}README.md)")
            files[DOC / path] = (
                f"# {r.name}\n\n{r.code} · {r.branch} · {r.status}\n\n{r.internal_series_name} · {r.internal_name}\n\n"
                + " · ".join(links)
                + "\n"
            )
        files[DOC / series / "README.md"] = "\n".join(summary) + "\n"
    files[DOC / "README.md"] = "\n".join(index) + "\n"
    extra = set(DOC.rglob("README.md")) - files.keys()
    if extra:
        raise ValueError(f"请移出未上线策略的页面 {extra}")
    if sys.argv[1:] == ["--check-names"]:
        for path, body in files.items():
            if not path.exists() or path.read_text() != body:
                raise ValueError(f"请执行 make strategy-catalog 更新 {path}")
        return
    files[OUT / "catalog.json"] = (
        json.dumps(
            dict(versions=[asdict(r) for r in rows]), ensure_ascii=False, indent=2
        )
        + "\n"
    )
    for path, body in files.items():
        if not path.exists() or path.read_text() != body:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(body)


if __name__ == "__main__":
    main()
