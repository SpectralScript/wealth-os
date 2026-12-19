"""合并算法谱系和本工程的上架登记。仅供离线查看，不能改变发布状态。"""

from dataclasses import dataclass

from wealth_quant.strategy.series.catalog import variants
from wealth_quant.strategy.series.research_names import HISTORY as HISTORY
from wealth_quant.strategy.series.research_names import REFERENCES as REFERENCES

from app.domain.strategy_core import DESCRIPTIONS, STRATEGIES, naming, published


@dataclass(frozen=True)
class Entry:
    code: str
    name: str
    series: str
    branch: str
    parent: str | None
    status: str
    legacy_name: str
    internal_code: str
    internal_name: str
    internal_series_name: str
    formal_name: str | None
    formal_series_name: str | None


def lineage() -> tuple[Entry, ...]:
    definitions = list(variants())
    by_code = {v.code: v for v in definitions}
    if len(by_code) != len(definitions):
        raise ValueError("量化版本重复")
    missing = STRATEGIES.keys() - by_code.keys()
    if missing:
        raise ValueError(f"量化库缺少上架策略：{sorted(missing)}")
    result = []
    for code, family in STRATEGIES.items():
        if not published(code):
            continue
        item = by_code[code]
        if family.is_ddr:
            valid = item.series == "ddr" and family.value == f"DDR-{item.branch}"
        else:
            valid = family.value == item.series
        if not valid:
            raise ValueError(f"策略分组冲突：{code}")
        parent = item.parent
        seen = {code}
        while parent:
            if parent in seen or parent not in by_code or by_code[parent].series != item.series:
                raise ValueError(f"策略上级无效：{code} → {parent}")
            seen.add(parent)
            parent = by_code[parent].parent
        name = DESCRIPTIONS[family](code)["name"]
        result.append(
            Entry(
                code=code,
                series=item.series,
                branch=item.branch,
                parent=item.parent if item.parent in STRATEGIES else None,
                status="已上架",
                legacy_name=name,
                **naming(code),
            )
        )
    return tuple(result)
