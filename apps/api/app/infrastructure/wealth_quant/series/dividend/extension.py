"""校验固定交易周内的行情增量，保留原研究包和历史信号。"""

import gzip
import json
from hashlib import sha256

from app.domain.strategy_kernel import FeedError, Row
from app.infrastructure.wealth_quant.series.dividend import INPUTS

DIGEST = "18ea2e856df1125a3e79df5644faed1490712ff6401c8e2eba4c52c72a50e6b1"


def extend(data: Row, g4: bool) -> Row:
    from app.infrastructure.wealth_quant.series.replay import dividend_history

    blob = (INPUTS / "dividend_20261217.json.gz").read_bytes()
    if sha256(blob).hexdigest() != DIGEST:
        raise FeedError("红利股债配置行情增量校验失败")
    patch = json.loads(gzip.decompress(blob))
    return dividend_history.extend(
        data, patch, g4=g4, patch_digest=DIGEST, days=("2026-12-16", "2026-12-17")
    )
