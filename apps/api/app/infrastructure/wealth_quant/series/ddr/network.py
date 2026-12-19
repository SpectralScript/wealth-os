"""核对社区预热快照，并为量化计算绑定当前环境的图分区实现。"""

from typing import Any

import networkx as nx  # type: ignore[import-untyped]
from wealth_quant.strategy.series.api import ddr_network as kernel

from app.domain.strategy_kernel import ddr

match = kernel.match

NETWORK = "13d61878ff9fb756785ae2650c759956c563b8592b8e63f538a40049092b361f"


def opening() -> ddr.Row:
    import gzip
    import json
    from hashlib import sha256

    from app.infrastructure.wealth_quant.series.ddr import INPUTS

    raw = (INPUTS / "ddr23_network.json.gz").read_bytes()
    if sha256(raw).hexdigest() != NETWORK:
        raise ValueError("社区预热指纹不符")
    result: ddr.Row = json.loads(gzip.decompress(raw))
    return result


def _partition(edges: list[tuple[int, int, float]], resolution: float, seed: int) -> list[set[int]]:
    graph = nx.Graph()
    graph.add_weighted_edges_from(edges)
    return list(nx.community.louvain_communities(graph, resolution=resolution, seed=seed))


def communities(prices: Any) -> list[Any]:
    return kernel.communities(prices, _partition)


def update(state: ddr.Row, day: str, n: int, names: list[str], p: Any) -> tuple[ddr.Row, ddr.Row]:
    return kernel.update(state, day, n, names, p, _partition)


def features(
    stocks: ddr.Row, levels: ddr.Row, record: ddr.Row, prior: ddr.Row
) -> tuple[ddr.Row, list[ddr.Row]]:
    return kernel.features(stocks, levels, record, prior, _partition)
