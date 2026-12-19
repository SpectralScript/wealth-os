"""原版观察池过去 42 日共同出现的跨行业近邻关系。"""

import gzip
import json
from hashlib import sha256

from wealth_quant.strategy.series.api import ddr_links as kernel

from app.domain.strategy_kernel import ddr
from app.infrastructure.wealth_quant.series.ddr import INPUTS

SEED = "e09d776423c6b660eabf058bcf3e23f3754a8204ad1b7567035f33ecfc96175e"


def history() -> ddr.Row:
    raw = (INPUTS / "ddr23_links.json.gz").read_bytes()
    if sha256(raw).hexdigest() != SEED:
        raise ValueError("近邻预热版本不符")
    values: ddr.Row = json.loads(gzip.decompress(raw))
    return values


enrich = kernel.enrich
