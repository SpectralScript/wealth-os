"""只给本次回放追加行情，保留原版的历史成交额和行业口径。"""

from functools import lru_cache
from hashlib import sha256
from io import BytesIO

import numpy as np

from app.domain.strategy_kernel import FeedError, ddr, ddr_overlay
from app.infrastructure.wealth_quant.series.ddr import history83 as ddr83_history


@lru_cache(maxsize=1)
def anchor(source: str) -> ddr.Row:
    raw = ddr83_history.FILE.read_bytes()
    if sha256(raw).hexdigest() != ddr83_history.VERSION:
        raise FeedError("深跌反弹收盘截面指纹不符")
    with np.load(BytesIO(raw), allow_pickle=False) as z:
        if (
            str(z["source"]) != source
            or str(z["previous"]) != "2026-12-16"
            or str(z["day"]) != "2026-12-17"
            or z["gate"]
        ):
            raise FeedError("深跌反弹收盘截面来源或日期不符")
        return dict(bars=z["bars"], sector=z["sector"], funds=z["funds"])


def extend(data: ddr.Row, code: str, history: list[ddr.Row]) -> ddr.Row:
    out = dict(data, daily_tail={}, depth_parent=data["version"])
    for k in ("dates", "names", "order", "goal", "signal"):
        out[k] = list(data[k])
    funds = []
    if out["dates"][-1] == "2026-12-16":
        base = anchor(data["source"])
        out["daily_tail"][len(out["dates"])] = base
        out["dates"].append("2026-12-17")
        out["signal"].append(False)
        out["order"].append([])
        out["goal"].append([])
        funds.append(base["funds"])
        out["version"] = sha256((data["version"] + ddr83_history.VERSION).encode()).hexdigest()
    ids = {s: i for i, s in enumerate(out["names"])}
    for h in history:
        if h["previous"] != out["dates"][-1]:
            raise FeedError("深跌反弹行情接续日期不符")
        pool = []
        if code in ddr_overlay.PROFILES:
            v, q = h["pools"]["DDR-V16"], h["pools"]["DDR-Q20"]
            if code.startswith("DDR-VXR"):
                pool = ddr_overlay.cross(v, q)
            elif code.startswith("DDR-QB25-X-"):
                pool = ddr_overlay.alternating(q, v)
            else:
                pool = v if code == "DDR-V16" else q
        for s in sorted(
            (h["bars"].keys() | h["targets"].keys() | set(h["order"]) | set(pool)) - ids.keys()
        ):
            ids[s] = len(ids)
            out["names"].append(s)
        bars = np.zeros((len(ids), 12))
        sector = np.full(len(ids), -1, dtype=np.int32)
        for s, i in ids.items():
            if s in h["bars"]:
                bars[i] = h["bars"][s]
            sector[i] = h["sector"].get(s, -1)
        out["daily_tail"][len(out["dates"])] = dict(
            bars=bars, sector=sector, pool=tuple(ids[s] for s in pool)
        )
        out["dates"].append(h["day"])
        out["signal"].append(h["gate"])
        out["order"].append([ids[s] for s in h["order"]])
        out["goal"].append([(ids[s], w) for s, w in h["targets"].items()])
        funds.append(h["funds"])
        out["version"] = sha256((out["version"] + h["digest"]).encode()).hexdigest()
    if funds:
        out["funds"] = np.concatenate([data["funds"], np.stack(funds, axis=1)], axis=1)
    return out
