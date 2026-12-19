"""在已验证的行业版历史包后追加同源的收盘截面。"""

from functools import lru_cache
from hashlib import sha256
from io import BytesIO

import numpy as np

from app.domain.strategy_kernel import FeedError, ddr
from app.infrastructure.wealth_quant.series.ddr import INPUTS

FILE = INPUTS / "ddr83_close.npz"
VERSION = "a3766dfc5ba87453f08c31e1ddac927ec882976d5ef913ae9784e730ba9b3dd3"


@lru_cache(maxsize=1)
def extend(source: str) -> ddr.Row:
    from app.infrastructure.wealth_quant.series.ddr import sector44 as ddr44

    d = ddr44.sector_data(source)
    try:
        raw = FILE.read_bytes()
    except OSError as exc:
        raise FeedError("缺少 DDR-83 收盘截面") from exc
    if sha256(raw).hexdigest() != VERSION:
        raise FeedError("DDR-83 收盘截面校验失败")
    with np.load(BytesIO(raw), allow_pickle=False) as z:
        if (
            str(z["source"]) != source
            or str(z["parent"]) != d["version"]
            or str(z["previous"]) != d["dates"][-1]
        ):
            raise FeedError("DDR-83 收盘截面与历史包不匹配")
        # 末日无调仓信号，合并候选已按两路在线名单逐项核对。
        start = len(d["symbols"])
        ids = np.arange(len(d["names"]), dtype=d["symbols"].dtype)
        result = dict(
            d,
            dates=[*d["dates"], str(z["day"])],
            goal=[*d["goal"], []],
            order=[*d["order"], []],
            signal=[*d["signal"], bool(z["gate"])],
            funds=np.concatenate([d["funds"], z["funds"][:, None, :]], axis=1),
            symbols=np.concatenate([d["symbols"], ids]),
            bars=np.vstack([d["bars"], z["bars"]]),
            sector=np.concatenate([d["sector"], z["sector"]]),
            overlay_offset=np.append(d["overlay_offset"], start + len(ids)),
            offset=np.append(d["offset"], d["offset"][-1]),
            overlay_sector=np.vstack([d["overlay_sector"], z["sector"][list(d["overlay_cols"])]]),
            version=sha256((d["version"] + VERSION).encode()).hexdigest(),
        )
    for value in result.values():
        if isinstance(value, np.ndarray):
            value.flags.writeable = False
    return result
