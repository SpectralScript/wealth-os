"""盘前风险警示只按当日可知证据放行。"""

from datetime import date, datetime
from hashlib import sha256
from types import SimpleNamespace

import pytest

from app.core.signal_schedule import auction_verified
from app.domain.resonance_controls import effective
from app.infrastructure.managed_data import DataReadAdmission
from app.infrastructure.wealth_quant.series.dividend import warning as warning
from app.infrastructure.wealth_quant.series.market import PendingWarningList
from app.services.strategy_runtime.preopen import auction_check

DAY = date(2026, 12, 18)
BUY = "600000.SH"
OTHER = "000001.SZ"
SELL = "600001.SH"


@pytest.fixture
def feed(monkeypatch):
    class Market:
        source = SimpleNamespace(source_id="test", source_revision=1)
        proof = sha256()
        days = [date(2026, 12, 17), DAY]
        formal = []
        previous = [dict(ts_code="920090.BJ", trade_date="20261217")]
        members = [dict(ts_code=BUY, trade_date="20261218", name="浦发银行", exchange="SSE")]

        def suspended(self, day):
            return set()

        def rows(self, key, trade_date):
            if key == "stk_limit":
                return [dict(ts_code=s, up_limit=11, down_limit=9) for s in [BUY, OTHER, SELL]] + [
                    dict(ts_code=str(n)) for n in range(3500)
                ]
            if key == "margin_secs":
                return self.members
            assert key == "stock_st"
            if trade_date == "20261217":
                return self.previous
            if not self.formal:
                raise PendingWarningList("尚未发布")
            return self.formal

    monkeypatch.setattr(warning, "now_china", lambda: datetime(2026, 12, 18, 9, 2))
    monkeypatch.setattr(
        warning, "standard_data_admission", lambda key: DataReadAdmission(key, "v1", "test", 1)
    )
    return Market()


def test_仅放行覆盖买单与卖单并保留缩单及冲突记录(feed):
    orders = [
        dict(
            symbol=s,
            side="卖出" if s == SELL else "买入",
            qty=200,
            limit=10,
            reason="测试",
            due=str(DAY),
        )
        for s in (BUY, OTHER, SELL)
    ]
    log = dict(opening_cash=5000, auction_recorded="2026-12-18T09:02")
    state = dict(
        days=[log],
        cash=5000,
        balance=5000,
        signals=orders,
        reason="测试",
        due=str(DAY),
        changes={OTHER: dict(orders[1], qty=100)},
    )
    for _ in range(2):
        assert auction_check(feed, DAY, state)
        assert {s["symbol"] for s in effective(state)} == {BUY, SELL}
        assert not auction_verified(state, str(DAY))
        assert log["warning_pending"] and 2000 < log["auction_reserved"] < 2010
    feed.formal = [dict(ts_code=BUY, trade_date="20261218")]
    auction_check(feed, DAY, state)
    assert log["warning_conflict"] == [BUY]
    assert {s["symbol"]: s["qty"] for s in effective(state)} == {SELL: 200, OTHER: 100}
    assert auction_verified(state, str(DAY))
    assert 1000 < log["auction_reserved"] < 1010
    feed.formal = []
    auction_check(feed, DAY, state)
    assert [s["symbol"] for s in effective(state)] == [SELL]


@pytest.mark.parametrize(
    "case",
    [
        "禁用",
        "变更",
        "重复",
        "旧日",
        "退市",
        "风险",
        "昨日风险",
        "交易所不符",
        "缺前日",
        "北交所",
        "越权",
    ],
)
def test_证据无效时不得提前放行(feed, monkeypatch, case):
    symbol = BUY
    if case == "禁用":
        monkeypatch.setattr(warning, "standard_data_admission", lambda _: None)
    elif case == "变更":
        feed.source.source_revision = 2
    elif case == "重复":
        feed.members *= 2
    elif case == "旧日":
        feed.members[0]["trade_date"] = "20261217"
    elif case == "退市":
        feed.members[0]["name"] = "退市测试"
    elif case == "风险":
        feed.members[0]["name"] = "*ST测试"
    elif case == "昨日风险":
        feed.previous[0]["ts_code"] = BUY
    elif case == "交易所不符":
        feed.members[0]["exchange"] = "SZSE"
    elif case == "缺前日":
        feed.previous = []
    elif case == "北交所":
        symbol = "920090.BJ"
        feed.previous[0]["ts_code"] = OTHER
        feed.members[0].update(ts_code=symbol, exchange="BSE")
    elif case == "越权":
        from wealth_quant.providers.tushare import TushareErrorKind, TushareProviderError

        def denied(*args, **kwargs):
            raise TushareProviderError(
                kind=TushareErrorKind.PERMISSION,
                endpoint="margin_secs",
                parameters={},
                action="无权限",
                retryable=False,
            )

        feed.rows = denied
    assert warning.check_buys(feed, DAY, {symbol}, {}) == (set(), {symbol})
