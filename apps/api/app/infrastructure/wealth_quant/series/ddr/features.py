"""冻结模型的单周特征。周末行情、财报与滞后两日的 ETF 数据来自受管盘后截面。"""

import json
from hashlib import sha256

from wealth_quant.strategy.series.api import ddr_features as kernel

from app.domain.strategy_kernel import ddr
from app.infrastructure.wealth_quant.series.ddr import INPUTS
from app.infrastructure.wealth_quant.series.ddr import links as ddr_links
from app.infrastructure.wealth_quant.series.ddr import models as ddr_models
from app.infrastructure.wealth_quant.series.ddr.models import extra_registry as extra_registry
from app.infrastructure.wealth_quant.series.ddr.models import predict as predict
from app.infrastructure.wealth_quant.series.ddr.models import registry as registry


def history() -> ddr.Row:
    raw = (INPUTS / "ddr23_history.json").read_bytes()
    if (
        sha256(raw).hexdigest()
        != "2e7823be9b7313a9e58296418502a45ea7b105ae609d36459abee3465d565c3f"
    ):
        raise ValueError("原版行业预热摘要不符")
    data: ddr.Row = json.loads(raw)
    data["links"] = ddr_links.history()
    return data


market = kernel.market
peers = kernel.peers
network = kernel.network
ranks = kernel.ranks
sectors = kernel.sectors


def infer(
    day: str,
    stocks: ddr.Row,
    levels: ddr.Row,
    paths: ddr.Row,
    flows: ddr.Row,
    prior: ddr.Row,
    *,
    observation: ddr.Row | None = None,
) -> ddr.Row:
    return kernel.infer(
        day, stocks, levels, paths, flows, prior, models=ddr_models, observation=observation
    )
