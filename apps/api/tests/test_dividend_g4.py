"""五个冻结基准用独立回测样本核对固定委托。"""

import json
from pathlib import Path

import pytest

from app.domain import dividend_manual as dividend_rules
from app.domain.dividend_manual import G4_VERSION, plan
from app.domain.strategy_kernel import FeedError, initial

samples = json.loads(Path(__file__).with_name("dividend_g4_first.json").read_bytes())


@pytest.mark.parametrize("key", samples)
def test_首次建仓固定委托按信用账户费用逐单匹配(key):
    row = samples[key]
    row = dict(row, sectors={s: row["sectors"].get(s, s) for s in row["weights"]})
    state = dict(initial(100000), balance=100000, basis={}, first_day=row["day"])
    bond = "511010.SH"
    bars = {k: dict(close=p) for k, p in row["prices"].items()}
    bars[bond] = dict(close=row["bond"], volume=row["cap"])
    plan(
        state,
        dict(row, rules=G4_VERSION),
        bars,
        {},
        row["day"],
        "2014-01-06",
        "冻结样本",
        bond=bond,
        sessions=[row["day"]],
        weekly=True,
    )
    orders = [
        [x["symbol"], x["qty"] if x["side"] == "买入" else -x["qty"], x["limit"]]
        for x in state["signals"]
    ]
    # 保留冻结研究原始输入。调整交易成本后，联合定量在这三组基准中各移一手。
    changes = {
        "DIV-G4-A": {"600177.SH": 100, "601006.SH": -100},
        "DIV-G4-B8": {"600900.SH": 100, "600011.SH": -100},
        "DIV-G4-BD": {"600900.SH": 100, "600011.SH": -100},
    }.get(key.split("/")[0], {})
    assert orders == [[s, q + changes.get(s, 0), px] for s, q, px in row["orders"]]
    assert state["days"][-1]["reserved_cash"] <= 100000


def test_应收分红送股和卖债超额回款隔离(monkeypatch):
    from datetime import date
    from types import SimpleNamespace

    from app.infrastructure.wealth_quant.series import statements
    from app.infrastructure.wealth_quant.series.dividend import manual as div

    dt = date(2026, 12, 15)
    symbol = "600000.SH"
    prior = dict(
        day="2026-12-14",
        allocation=dict(sell=100),
        positions=[dict(symbol=symbol, qty=100), dict(symbol=dividend_rules.BOND, qty=200)],
    )
    state = dict(days=[prior])
    feed = SimpleNamespace(
        days=[dt],
        dividend_events=lambda d: [
            dict(
                ts_code=symbol,
                div_proc="实施",
                imp_ann_date="20261210",
                record_date="20261214",
                ex_date="20261215",
                cash_div_tax=1,
                stk_div=0.1,
                pay_date="20261216",
                div_listdate="20261217",
            )
        ],
    )
    monkeypatch.setattr(
        statements,
        "read",
        lambda *a, **kw: [
            dict(
                ann_date="20261211",
                record_date="20261214",
                ex_date="20261215",
                pay_date="20261217",
                div_cash=0.5,
            )
        ],
    )
    div.g4_entitlements(
        feed,
        state,
        dt,
        dict(
            trades_by_day={
                str(dt): [dict(symbol=dividend_rules.BOND, qty=200, side="卖出", price=100, fee=10)]
            }
        ),
    )
    assert (
        state["extra_bond_cash"] == 9995 and state["stock_due"] == 100 and state["bond_due"] == 100
    )
    assert state["bonus_due"] == {symbol: 10}
    state["days"].append(
        dict(day=str(dt), positions=[], rights=state["rights"], allocation=dict(sell=0))
    )
    div.g4_entitlements(feed, state, date(2026, 12, 17), {})
    assert not state["rights"] and not state["stock_due"] and not state["bonus_due"]


def test_跨周停用来源和周包篡改拦截(monkeypatch, tmp_path):
    from datetime import date

    from app.infrastructure.wealth_quant.series.dividend import manual as div
    from app.services.strategy_runtime.dividend.publication import current

    monkeypatch.setattr(div, "enabled_tushare_source", lambda: True)
    for code in dividend_rules.G4_VARIANTS:
        for n in (1, 2, 3):
            with pytest.raises(FeedError, match="等待最新"):
                current(code, n, date(2026, 12, 18))
    monkeypatch.setattr(div, "INPUTS", tmp_path)
    (tmp_path / "dividend_g4.json").write_bytes(b"{}")
    with pytest.raises(FeedError, match="校验失败"):
        div.weekly_target("DIV-G4-A", 1)
    monkeypatch.setattr(div, "enabled_tushare_source", lambda: None)
    with pytest.raises(FeedError, match="未启用"):
        div.weekly_target("DIV-G4-A", 1)
