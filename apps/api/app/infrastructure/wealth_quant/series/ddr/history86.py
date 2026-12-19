"""开盘竞价成交情景只约束历史撮合，不进入实盘计划或持仓信号。"""

from functools import lru_cache
from hashlib import sha256
from io import BytesIO

import numpy as np
from sqlalchemy.orm import Session

from app.domain.strategy_kernel import FeedError, ddr, ddr_dynamic
from app.infrastructure.wealth_quant.series.ddr import INPUTS
from app.infrastructure.wealth_quant.series.ddr import history as ddr_history
from app.infrastructure.wealth_quant.series.ddr import history83 as ddr83_history
from app.infrastructure.wealth_quant.series.ddr import original as ddr_original
from app.infrastructure.wealth_quant.series.ddr import sector44 as ddr44
from app.infrastructure.wealth_quant.series.replay import depth_replay

FILE = INPUTS / "ddr86_depth.npz"
VERSION = "da5fc29b792a3291d8ef146d9fd4e392cb54cef0eec55a77d39d73e3fd1001b8"


@lru_cache(maxsize=1)
def decode(raw: bytes) -> ddr.Row:
    if sha256(raw).hexdigest() != VERSION:
        raise FeedError("竞价历史快照与冻结版本不符")
    with np.load(BytesIO(raw), allow_pickle=False) as z:
        data = {k: z[k] for k in z.files}
    for a in data.values():
        a.flags.writeable = False
    return data


class AuctionReplay(depth_replay.AuctionReplay):
    def __init__(
        self, data: ddr.Row, strategy: str, capital: float, limit: int, scenario: str
    ) -> None:
        if strategy not in ddr_original.ORIGINAL:
            raise ValueError("只允许原版 R1 代码")
        if (
            scenario not in ("E1", "E2")
            or strategy.removesuffix("-R1") not in ddr_dynamic.UNLIMITED
        ):
            raise ValueError("竞价压力回放只适用于 B、J 及 D63 主基准")
        try:
            depth = decode(FILE.read_bytes())
        except OSError as exc:
            raise FeedError("缺少已核验的竞价历史快照") from exc
        super().__init__(
            data,
            strategy,
            capital,
            limit,
            scenario,
            depth=depth,
            sector_version=ddr44.SECTOR_VERSION,
            as_of=ddr44.as_of,
            planner=ddr_original.plan,
        )


def replay(
    code: str,
    capital: float,
    limit: int,
    start: str | None,
    end: str | None,
    phase: int,
    missed: str | None,
    scenario: str,
    db: Session | None = None,
) -> ddr.Row:
    source = ddr_history.enabled_tushare_source()
    if not source:
        raise FeedError("行情来源未启用或未授权，无法运行竞价回放")
    data = ddr83_history.extend(source.key)
    strategy = code.removesuffix("-R1") + "-R1"
    if db is not None:
        from app.infrastructure.wealth_quant.series.ddr import daily as ddr_daily
        from app.infrastructure.wealth_quant.series.history import frames

        data = ddr_daily.extend(data, strategy.removesuffix("-R1"), frames(db, "ddr", source.key))
    book = AuctionReplay(data, strategy, capital, limit, scenario)
    version = VERSION
    if db is not None:
        for row in frames(db, "auction", source.key):
            if row["day"] > data["dates"][-1]:
                break
            if row["previous"] != book.cut or row["day"] not in data["dates"]:
                raise FeedError("竞价与历史行情交易日不一致")
            book.extra[row["day"]] = row["depth"]
            book.cut = row["day"]
            version = row["digest"]
    if end and end > book.cut:
        raise ValueError(f"竞价成交情景仅核验至 {book.cut}，请选择已覆盖的日期")
    first = data["dates"][0]
    result = book.run(start or first, end or book.cut, phase, missed)
    result.update(
        code=code,
        strategy=strategy,
        execution_scenario=scenario,
        auction_version=version,
        coverage=dict(start=first, end=book.cut),
    )
    return result
