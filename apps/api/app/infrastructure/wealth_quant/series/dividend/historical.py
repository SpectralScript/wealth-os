"""受管红利历史包读取、冻结结果核对与回放装配。"""

import gzip
import json
from datetime import date
from functools import lru_cache
from hashlib import sha256

from sqlalchemy.orm import Session

from app.domain import dividend_manual as rules
from app.domain.strategy_kernel import FeedError, Row, dividend_fees
from app.infrastructure.managed_tushare import enabled_tushare_source
from app.infrastructure.wealth_quant.series.dividend import ARCHIVE_VERSION, INPUTS
from app.infrastructure.wealth_quant.series.dividend.extension import extend

FILE = INPUTS / "dividend_manual.json.gz"


@lru_cache(maxsize=1)
def decode(blob: bytes) -> Row:
    if sha256(blob).hexdigest() != ARCHIVE_VERSION:
        raise FeedError("红利策略数据校验失败，请更新受管版本")
    data: Row = json.loads(gzip.decompress(blob))
    for code in rules.NAMES:
        for phase in range(1, 4):
            key = f"{code}/{phase}"
            target = data["targets"][key]
            if abs(sum(target["weights"].values()) - 1) > 1e-6 or not 0 <= target["equity"] <= 1:
                raise FeedError("红利权重校验失败")
            for amount in (10, 20, 50):
                rows = data["paths"][f"{key}/{amount}"]["daily"]
                days = [r[0] for r in rows]
                if (
                    days != sorted(set(days))
                    or rows[0][1] != amount * 10000
                    or days[-1] < target["day"]
                ):
                    raise FeedError("红利回放日期或资金不一致")
    return data


def bundle() -> Row:
    if not enabled_tushare_source():
        raise FeedError("行情来源未启用或未授权，不能读取红利版本")
    try:
        return decode(FILE.read_bytes())
    except OSError as ex:
        raise FeedError("缺少红利策略数据，请核对发布版本") from ex


REPLAY_VERSION = "c5a2eee15cd17325501e09c45a8f9716dee435325aba696286bc0741f5beaab1"


@lru_cache(maxsize=1)
def replay_inputs(blob: bytes) -> Row:
    if sha256(blob).hexdigest() != REPLAY_VERSION:
        raise FeedError("红利回测输入校验失败，请核对发布版本")
    data: Row = json.loads(gzip.decompress(blob))
    return extend(data, False)


G4_REPLAY = "d8546af737c8a52dc69f58868ebfc47e3070e374f986e6b049e4f9f89cfd2cbd"


@lru_cache(maxsize=1)
def g4_inputs(blob: bytes) -> Row:
    if sha256(blob).hexdigest() != G4_REPLAY:
        raise FeedError("增强与进取回测输入校验失败")
    data: Row = json.loads(gzip.decompress(blob))
    # 与 M18 使用同一受管历史退市清单。不得将终止后停牌价格继续计入净值。
    base = FILE.with_name("dividend_replay.json.gz").read_bytes()
    if sha256(base).hexdigest() != REPLAY_VERSION:
        raise FeedError("退市清单输入校验失败")
    data["term"] = json.loads(gzip.decompress(base))["term"]
    return extend(data, True)


def recalculate(
    code: str,
    phase: int,
    capital: float,
    start: date | None,
    end: date | None,
    compact: bool = False,
    financing_pct: int = 0,
    db: Session | None = None,
    fee_account: dividend_fees.FeeAccount = "credit",
) -> Row:
    financing_pct = rules.requested_financing_pct(code, financing_pct)
    if rules.requires_credit(code, financing_pct) and fee_account != "credit":
        raise ValueError(rules.CREDIT_REQUIRED)
    if code not in rules.ALL_NAMES or code in rules.RETIRED:
        raise ValueError("该版本仅保留研究记录")
    from app.infrastructure.wealth_quant.series.history import frames
    from app.infrastructure.wealth_quant.series.replay import dividend_history

    active = enabled_tushare_source()
    if not active:
        raise FeedError("行情来源未启用或未授权，不能读取红利版本")
    history = frames(db, "dividend", active.key) if db is not None else []
    try:
        data = (
            g4_inputs(FILE.with_name("dividend_g4_replay.json.gz").read_bytes())
            if code in rules.G4_VARIANTS
            else replay_inputs(FILE.with_name("dividend_replay.json.gz").read_bytes())
        )
    except OSError as exc:
        raise FeedError("缺少红利回测输入，请更新受管版本") from exc
    return dividend_history.recalculate(
        data,
        history,
        code,
        phase,
        capital,
        str(start) if start else None,
        str(end) if end else None,
        compact=compact,
        financing_pct=financing_pct,
        fee_account=fee_account,
        base_version=REPLAY_VERSION,
    )


def history(code: str, phase: int, amount: int) -> Row:
    from app.infrastructure.wealth_quant.series.replay import dividend_history

    paths = bundle()["paths"]
    item = paths[f"{code}/{phase}/{amount}"]
    return dict(
        **item, version=ARCHIVE_VERSION, code=code, **dividend_history.frozen_metrics(item["daily"])
    )
