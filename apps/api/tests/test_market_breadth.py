from dataclasses import replace
from datetime import date, timedelta
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from wealth_quant.providers.tushare.market_monitor import EquityMarketSession

from app.infrastructure.wealth_quant import market_breadth
from app.schemas.market_breadth import MarketBreadthRead


@pytest.mark.parametrize("volume_read_fails", [False, True])
def test_日线缓存完整时最新成交量可补齐或保留缺项(monkeypatch, volume_read_fails):
    day = date(2026, 11, 27)
    size = market_breadth.EQUITY_HISTORY_SESSIONS
    dates = tuple(day - timedelta(days=size - 1 - index) for index in range(size))
    symbol = "600000.SH"
    samples = [
        EquityMarketSession(
            trade_date=trade_date,
            returns={symbol: 0.01},
            suspended=0,
            closes={symbol: 10.0 + index * 0.01},
            volumes_shares={symbol: 1000.0} if trade_date != day else None,
        )
        for index, trade_date in enumerate(dates)
    ]
    provider = object()
    listings = ()
    market_listings = Mock(return_value=listings)
    read_session = Mock(
        side_effect=ValueError("成交量来源暂不可用") if volume_read_fails else None,
        return_value=replace(samples[-1], volumes_shares={symbol: 1500.0}),
    )
    lock = Mock()
    lock.acquire.return_value = True
    cache = SimpleNamespace(exists=lambda _: False, mget=lambda _: samples)
    recorded = {}
    monkeypatch.setattr(
        market_breadth,
        "_enabled_source",
        lambda: SimpleNamespace(
            key="fixture",
            provider=lambda: provider,
        ),
    )
    monkeypatch.setattr(market_breadth, "market_data_cutoff", lambda: day)
    monkeypatch.setattr(market_breadth, "read_market_calendar", lambda *_: dates)
    monkeypatch.setattr(market_breadth, "decode_equity_session", lambda content: content)
    monkeypatch.setattr(market_breadth, "read_market_listings", market_listings)
    monkeypatch.setattr(market_breadth, "read_equity_session", read_session)
    monkeypatch.setattr(market_breadth, "Lock", lambda *_args, **_kwargs: lock)
    monkeypatch.setattr(market_breadth, "_cache", lambda: cache)
    monkeypatch.setattr(
        market_breadth,
        "_write_cache",
        lambda key, value, _: recorded.update(
            {key: value},
        ),
    )

    market_breadth.refresh_market_breadth()

    market_listings.assert_called_once()
    read_session.assert_called_once()
    assert read_session.call_args.args[1:] == (day, provider, listings)
    assert read_session.call_args.kwargs == {"require_volumes": True}
    lock.release.assert_called_once()
    snapshot = MarketBreadthRead.model_validate_json(
        next(value for key, value in recorded.items() if ":snapshot:" in key)
    )
    assert snapshot.status == "ok"
    assert snapshot.available_sessions == size
    assert snapshot.rows[-1].trade_date == day
