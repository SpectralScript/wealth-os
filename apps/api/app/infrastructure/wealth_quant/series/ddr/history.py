"""DDR-19 固定输入。每次授权后才可使用校验过的只读快照。"""

from functools import lru_cache
from hashlib import sha256
from io import BytesIO
from typing import Any

import numpy as np

from app.domain.strategy_kernel import FeedError
from app.infrastructure.wealth_quant.series.ddr import INPUTS

VERSION = "99b39f1c1bff2a427d1690b2b001601e7f61fded33dc09f09db5f3fa08ffdd8f"
FILE = INPUTS / "ddr19.npz"


@lru_cache(maxsize=1)
def decode(raw: bytes) -> dict[str, Any]:
    if sha256(raw).hexdigest() != VERSION:
        raise FeedError("DDR-19 输入文件校验失败，请恢复已核验版本")
    with np.load(BytesIO(raw), allow_pickle=False) as data:
        bundle = {k: data[k] for k in data.files}
    for x in bundle.values():
        x.flags.writeable = False
    for k in ("dates", "names", "order", "goal", "signal"):
        bundle[k] = bundle[k].tolist()
    bundle["bars"] = bundle["bars"].T
    bundle["version"] = VERSION
    return bundle


def enabled_tushare_source() -> Any:
    from app.infrastructure.managed_tushare import enabled_tushare_source as read

    return read()


def authorized() -> bool:
    return bool(enabled_tushare_source())


def bundle() -> dict[str, Any]:
    if not authorized():
        raise FeedError("行情来源未启用或未授权，无法运行深跌反弹策略")
    try:
        return decode(FILE.read_bytes())
    except OSError as e:
        raise FeedError("DDR-19 固定输入不可用，请核对版本") from e
