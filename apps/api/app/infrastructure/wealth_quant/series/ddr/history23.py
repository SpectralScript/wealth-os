"""DDR-23 固定历史回放。每次核验授权与版本，按选择的现金和日期独立建账。"""

import json
from functools import lru_cache
from hashlib import sha256
from io import BytesIO

import numpy as np
from sqlalchemy.orm import Session

from app.domain.strategy_kernel import FeedError, ddr, ddr_dynamic, ddr_overlay
from app.infrastructure.wealth_quant.series.ddr import INPUTS
from app.infrastructure.wealth_quant.series.ddr import history as ddr_history
from app.infrastructure.wealth_quant.series.ddr.r1_replay import R1Replay

FILE = INPUTS / "ddr23_replay.npz"
VERSION = "e9343791591526bdd7ebe9c00f55317a9e3c22a2e04e4faa64288edfed39674c"


@lru_cache(maxsize=1)
def decode(raw: bytes) -> ddr.Row:
    if sha256(raw).hexdigest() != VERSION:
        raise FeedError("DDR-23 回放文件校验失败")
    with np.load(BytesIO(raw), allow_pickle=False) as z:
        data = {k: z[k] for k in z.files}
    for x in data.values():
        x.flags.writeable = False
    for k in ("dates", "names", "signal", "source"):
        data[k] = data[k].tolist()
    data["order"], data["goal"] = json.loads(str(data.pop("decisions")))
    data["bars"] = data["bars"].T
    data["decisions_sorted"] = True
    data["version"] = VERSION
    return data


def replay(
    code: str,
    capital: float,
    limit: int,
    start: str | None,
    end: str | None,
    phase: int,
    missed: str | None,
    db: Session | None = None,
) -> ddr.Row:
    source = ddr_history.enabled_tushare_source()
    if not source:
        raise FeedError("行情来源未启用或未授权，无法运行深跌反弹策略")
    try:
        data = decode(FILE.read_bytes())
    except OSError as ex:
        raise FeedError("缺少 DDR-23 固定历史输入") from ex
    if source.key != data["source"]:
        raise FeedError("当前行情来源与 DDR-23 核验版本不符")
    first, last = data["dates"][0], data["dates"][-1]
    strategy = code.removesuffix("-R1") + "-R1"
    if strategy.removesuffix("-R1") in ddr_dynamic.UNLIMITED:
        from app.infrastructure.wealth_quant.series.ddr import history83 as ddr83_history

        data = ddr83_history.extend(source.key)
        last = data["dates"][-1]
    elif strategy.removesuffix("-R1") in ddr_overlay.PROFILES:
        from app.infrastructure.wealth_quant.series.ddr import sector44 as ddr44

        data = (
            ddr44.sector_data(source.key)
            if strategy[:-3] in ddr_overlay.SECTOR_PROFILES
            else ddr44.extend(ddr44.VERSION, source.key)
        )
    if db is not None:
        from app.infrastructure.wealth_quant.series.ddr import daily as ddr_daily
        from app.infrastructure.wealth_quant.series.history import frames

        data = ddr_daily.extend(data, strategy.removesuffix("-R1"), frames(db, "ddr", source.key))
        last = data["dates"][-1]
    book = R1Replay(data, strategy, capital, limit)
    result = book.run(start or first, end or last, phase, missed)
    result.update(code=code, strategy=strategy, coverage=dict(start=first, end=last))
    return result
