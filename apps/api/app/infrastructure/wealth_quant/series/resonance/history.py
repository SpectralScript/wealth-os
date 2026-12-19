"""只读研究输入。固定版本含历史计划、候选证券执行路径和原评审账本。"""

import gzip
import json
from functools import lru_cache
from hashlib import sha256

from app.domain.resonance import BENCHMARKS
from app.domain.strategy_kernel import FeedError, Row
from app.infrastructure.managed_tushare import enabled_tushare_source
from app.infrastructure.wealth_quant.series.resonance import INPUTS

FIRST = "2020-07-06"
LAST = "2026-12-11"
VERSION = "810235dcc57608de84e0f3ff9a5fb5396a5aa7e0bbe8821420f31d4ebf17f1c9"
FILE = INPUTS / "resonance_20261211.json.gz"


@lru_cache(maxsize=1)
def _decode(blob: bytes) -> Row:
    if sha256(blob).hexdigest() != VERSION:
        raise FeedError("历史研究版本校验失败")
    data: Row = json.loads(gzip.decompress(blob))
    days = data["dates"]
    if (
        days != sorted(set(days))
        or days[0] != FIRST
        or days[-1] != LAST
        or len(days) + 1 != len(data["index"])
        or data["signals"].keys() != BENCHMARKS.keys()
        or any(len(data["ledger"][code]) != len(days) for code in BENCHMARKS)
    ):
        raise FeedError("研究账本与交易日历不一致")
    return data


def history_version() -> Row:
    if not enabled_tushare_source():
        raise FeedError("行情来源未启用或未授权，不能加载研究版本")
    try:
        return _decode(FILE.read_bytes())
    except OSError as ex:
        raise FeedError("缺少冻结的历史研究版本") from ex
