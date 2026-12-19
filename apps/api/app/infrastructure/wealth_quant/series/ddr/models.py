"""校验 R1 冻结模型文件并隔离每次任务的年份切片。"""

import gzip
import json
from contextvars import ContextVar
from functools import lru_cache
from hashlib import sha256
from typing import Any

from wealth_quant.strategy.series.api import ddr_trees

from app.infrastructure.wealth_quant.series.ddr import INPUTS

DIGEST = "3d947499f6e26a781d2afd35b46f5c0be0027e1bf00866e0953f43dfe1c0acb6"


PATH_DIGEST = "e0770389064e122d5b5c1c1b295c2c7b251b0dca24aec363bee6e303dcb1c4b5"


_VINTAGES = {
    2014: "868712435c5b562e9b979c99944cf8928b5b753b6c57eff5fd515921290c7ab5",
    2016: "4aa847586f0bf9005a89dee48861b3c654e9f6b7e8239f8dc0597a7010df3cb6",
    2018: "836c44644162cf5ff1426aaacb6772f36c40906ba4cac8c29ffe758ce277c609",
    2020: "d68ef381edcabca70ed6a2d962e4632a17618854f21dd8f7744d4088c6853533",
    2022: "dfec742c62d226f3e9d51015235dbcfda4ff0f007690feab8e3a89add0390046",
    2024: "e063aa2557185a179ea169e68911d4dfef2532ea1ac7a3268202ea271f646879",
}
_scoped: ContextVar[dict[str, dict[str, Any]] | None] = ContextVar("ddr_models", default=None)


def activate_vintage(year: int, payload: bytes) -> None:
    """仅逐日回放进程使用。各期摘要从原版三个受控模型文件派生。"""
    vintage = min(year - year % 2, 2024)
    if _VINTAGES.get(vintage) != sha256(payload).hexdigest():
        raise ValueError("模型切片与当前年份不一致")
    _scoped.set({k: ddr_trees.decode(rows, len(rows)) for k, rows in json.loads(payload).items()})


def registry() -> dict[str, Any]:
    if (scoped := _scoped.get()) is not None:
        return scoped["trees"]
    return _load("ddr23_trees.json.gz", DIGEST, 127)


def path_registry() -> dict[str, Any]:
    if (scoped := _scoped.get()) is not None:
        return scoped["ratio"]
    return _load("ddr23_ratio.json.gz", PATH_DIGEST, 5)


EXTRA_DIGEST = "34144539ba4274127306e50bb9a7e6a73dc62251b6654f391c46824ebde3e274"


def extra_registry() -> dict[str, Any]:
    if (scoped := _scoped.get()) is not None:
        return scoped["extra"]
    return _load("ddr23_extra.json.gz", EXTRA_DIGEST, 30)


@lru_cache(maxsize=3)
def _load(name: str, digest: str, count: int) -> dict[str, Any]:
    raw = (INPUTS / name).read_bytes()
    if sha256(raw).hexdigest() != digest:
        raise ValueError("原版模型指纹不匹配")
    return ddr_trees.decode(json.loads(gzip.decompress(raw)), count)


def predict(key: str, year: int, columns: list[str], values: Any) -> Any:
    model = registry().get(key) or path_registry().get(key) or extra_registry()[key]
    return ddr_trees.predict(model, year, columns, values)


def path_score(year: int, columns: list[str], values: Any) -> Any:
    return ddr_trees.path_score(path_registry(), year, columns, values)
