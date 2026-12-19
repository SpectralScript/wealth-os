"""用已准入的沪深证券和基金目录补足手动账本的证券身份。"""

from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.time import now_china
from app.domain.dividend_manual import BOND
from app.domain.strategy_kernel import FeedError
from app.domain.strategy_kernel import ddr as ddr_account
from app.infrastructure.managed_tushare import enabled_tushare_source
from app.infrastructure.wealth_quant.market_instrument_search import search_market_instruments
from app.infrastructure.wealth_quant.market_monitor import read_market_listings
from app.infrastructure.wealth_quant.series.market import ACTIVE
from app.models import Exchange, Instrument, Market
from app.services.instrument_identity import ensure_ticker_identifier


def register(db: Session, symbols: set[str], *, ddr: bool = False) -> int:
    source = enabled_tushare_source()
    if not source:
        raise FeedError("未授权读取证券目录")
    allowed = ddr_account.FUNDS if ddr else (BOND,)
    if any(s not in allowed and not ACTIVE.fullmatch(s) for s in symbols):
        raise FeedError("证券超出策略允许的股票与 ETF 范围")
    known = set(
        db.scalars(
            select(Instrument.symbol)
            .join(Instrument.market)
            .where(Market.code.in_(["CN", "CN_A"]), Instrument.symbol.in_(symbols))
        )
    )
    missing = symbols - known
    if not missing:
        return 0
    today = now_china().date()
    records: dict[str, tuple[str, date | None]] = {
        r.symbol: (r.name, r.listed_on)
        for r in read_market_listings(source)
        if r.symbol in missing
        and r.name
        and r.listed_on
        and r.listed_on <= today
        and not r.delisted_on
    }
    for fund in sorted(missing.intersection(allowed)):
        for item in search_market_instruments(fund[:6], "fund").items:
            if item.symbol == fund and item.kind == "fund" and item.name:
                records[fund] = (item.name, None)
    if missing != set(records):
        raise FeedError("受管目录缺少证券，请核对代码或更新目录")
    market = db.scalar(select(Market).where(Market.code == "CN"))
    if not market:
        market = Market(code="CN", name="中国内地", currency="CNY", timezone="Asia/Shanghai")
        db.add(market)
        db.flush()
    if market.currency != "CNY":
        raise FeedError("证券市场币种不一致")
    for suffix, code, label in (
        (".SH", "SSE", "上海证券交易所"),
        (".SZ", "SZSE", "深圳证券交易所"),
    ):
        group = sorted(s for s in missing if s.endswith(suffix))
        if not group:
            continue
        venue = db.scalar(select(Exchange).filter_by(market_id=market.id, code=code))
        if not venue:
            venue = Exchange(market=market, code=code, name=label)
            db.add(venue)
        for symbol in group:
            name, listed = records[symbol]
            obj = Instrument(
                market=market,
                exchange=venue,
                symbol=symbol,
                name=name,
                listed_on=listed,
                instrument_type="etf" if symbol in allowed else "stock",
                listing_status="active",
                lot_size=1 if symbol.startswith(("688", "689")) else 100,
                tick_size="0.001" if symbol in allowed else "0.01",
            )
            db.add(obj)
            db.flush()
            ensure_ticker_identifier(db, instrument=obj, provider_code="tushare")
    return len(missing)
