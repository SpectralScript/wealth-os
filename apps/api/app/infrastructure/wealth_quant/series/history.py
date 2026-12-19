"""受管历史增量只读入口。逐日核对来源、摘要链与日历。"""

import json
import zlib
from datetime import date
from hashlib import sha256
from typing import Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.strategy_kernel import FeedError, Row
from app.models.resonance import ResonanceReplayDay

Family = Literal["dividend", "ddr", "auction"]
ANCHOR = date(2026, 12, 17)


def identity(kind: Family, source: str) -> str:
    from app.infrastructure.wealth_quant.series.ddr import history23 as ddr23_history
    from app.infrastructure.wealth_quant.series.ddr import history83 as ddr83_history
    from app.infrastructure.wealth_quant.series.ddr import history86 as ddr86_history
    from app.infrastructure.wealth_quant.series.ddr import sector44 as ddr44
    from app.infrastructure.wealth_quant.series.dividend import extension as dividend_extension
    from app.infrastructure.wealth_quant.series.dividend import historical
    from app.infrastructure.wealth_quant.series.dividend import roll as dividend_roll

    versions = {
        "dividend": historical.REPLAY_VERSION
        + historical.G4_REPLAY
        + dividend_extension.DIGEST
        + dividend_roll.SEED
        + dividend_roll.RULES
        + dividend_roll.G4_SEED,
        "ddr": ddr23_history.VERSION + ddr44.VERSION + ddr44.SECTOR_VERSION + ddr83_history.VERSION,
        "auction": ddr86_history.VERSION + ddr83_history.VERSION,
    }
    return sha256(f"daily-1/{kind}/{source}/{versions[kind]}".encode()).hexdigest()


def frames(db: Session, kind: Family, source: str) -> list[Row]:
    key = identity(kind, source)
    result = []
    parent = key
    last = "2026-12-16" if kind == "auction" else str(ANCHOR)
    due = "2026-12-17" if kind == "auction" else "2026-12-18"
    for item in db.scalars(
        select(ResonanceReplayDay).filter_by(source=key).order_by(ResonanceReplayDay.day)
    ):
        if sha256(item.payload).hexdigest() != item.digest:
            raise FeedError("盘后回放增量指纹不符")
        row = json.loads(zlib.decompress(item.payload))
        if (
            row["source"] != key
            or row["parent"] != parent
            or row["previous"] != last
            or row["day"] != str(item.day)
            or row["day"] != due
            or row["due"] <= due
            or not row["proof"]
        ):
            raise FeedError("盘后回放增量版本或交易日不连续")
        result.append(dict(row, digest=item.digest))
        parent, last, due = item.digest, row["day"], row["due"]
    return result
