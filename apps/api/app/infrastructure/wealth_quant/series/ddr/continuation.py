"""原账户接续。仅在已核验三路观察目标的范围内出单。"""

import json
from bisect import bisect_right
from hashlib import sha256
from io import BytesIO

import numpy as np

from app.domain.strategy_kernel import FeedError, ddr
from app.infrastructure.wealth_quant.series.ddr import INPUTS
from app.infrastructure.wealth_quant.series.ddr import history as ddr_history

FILE = INPUTS / "ddr21.npz"
VERSION = "b9a7f61c55eef2c81cd200c17cdb586843d39d5ae5a02bd550f15aa327a16008"


CLOSE = "4ac39498ef190840844405aadd295af447a5e14fff79eb247e92341f0195464f"


def certificate() -> ddr.Row:
    try:
        raw = FILE.with_name("ddr21_close.json").read_bytes()
    except OSError as e:
        raise FeedError("缺少原版观察账户收盘凭证") from e
    if sha256(raw).hexdigest() != CLOSE:
        raise FeedError("三路观察账户收盘凭证不匹配")
    result: ddr.Row = json.loads(raw)
    return result


def extend(data: ddr.Row) -> ddr.Row:
    try:
        raw = FILE.read_bytes()
    except OSError as e:
        raise FeedError("缺少原版接续行情") from e
    if sha256(raw).hexdigest() != VERSION:
        raise FeedError("原版接续行情指纹不符")
    with np.load(BytesIO(raw), allow_pickle=False) as z:
        if str(z["base"]) != data["version"]:
            raise FeedError("原版基础版本不匹配")
        dates = z["dates"].tolist()
        proof = certificate()
        if proof["days"] != [d for d in dates if d > str(z["cut"])]:
            raise FeedError("原版收盘凭证与增量日历不一致")
        n = len(dates)
        ids = z["ids"]
        return dict(
            data,
            dates=data["dates"] + dates,
            cut=dates[-1],
            version=sha256((VERSION + CLOSE).encode()).hexdigest(),
            source=str(z["source"]),
            funds=np.concatenate([data["funds"], z["funds"]], axis=1),
            symbols=np.r_[data["symbols"], np.tile(ids, n)],
            offset=np.r_[data["offset"], data["offset"][-1] + len(ids) * np.arange(1, n + 1)],
            sector=np.r_[data["sector"], np.full(n * len(ids), -1)],
            bars=np.concatenate([data["bars"], z["bars"]]),
            signal=data["signal"] + [False] * n,
            order=data["order"] + [[] for _ in dates],
            goal=data["goal"] + [[] for _ in dates],
        )


def replay(
    code: str, capital: float, limit: int, start: str, end: str, phase: int, missed: str | None
) -> ddr.Row:
    data = ddr_history.bundle()
    if end <= data["dates"][-1]:
        return ddr.Account(data, code, capital, limit).run(start, end, phase, missed)
    extended = extend(data)
    if end > extended["dates"][-1]:
        raise ValueError("结束日期超出已核验的交易日范围")
    # 休市日回退至前一核验日。若未使用接续行情，仍保留原版本标识。
    days = extended["dates"]
    end = days[bisect_right(days, end) - 1]
    if end > data["dates"][-1]:
        data = extended
    return ddr.Account(data, code, capital, limit).run(start, end, phase, missed)
