"""股债现金按实际回填续算，只在调仓时修改目标。"""

from app.domain.dividend_manual import split_cash

DAYS = ["2025-04-11", "2025-04-14", "2025-04-15", "2025-04-16", "2025-04-17", "2025-04-18"]


def account(prev=None, *, cash=100000, posted=0, flow=0):
    return {
        "balance": cash,
        "bond_posted": posted,
        "basis": {"net_flow": flow},
        "days": [{"allocation": prev}] if prev else [],
    }


def test_国债部分成交及重算按确认金额扣一次():
    state = account()
    first = split_cash(state, 100000, 0.8, 0, 90, DAYS[0], True, DAYS, 0, 10000)
    assert first["reserve"] == 20000 and first["stock_base"] == 80000
    partial = account(first, cash=90995, posted=-9005)
    second = split_cash(partial, 99995, 0.8, 9000, 90, DAYS[1], False, DAYS, 100, 10000)
    assert second["reserve"] == 10995 and second["stock_base"] == 80000
    assert split_cash(partial, 99995, 0.8, 9000, 90, DAYS[1], False, DAYS, 100, 10000) == second
    undo = split_cash(account(second), 100000, 0.8, 0, 90, DAYS[2], False, DAYS, 0, 10000)
    assert undo["reserve"] == 20000


def test_降仓需先卖股确认后才转入国债():
    first = split_cash(account(), 100000, 0.8, 0, 100, DAYS[0], True, DAYS, 0, 10000)
    lowered = split_cash(
        account(first, cash=5000, posted=-20000),
        100000,
        0.3,
        20000,
        100,
        DAYS[1],
        True,
        DAYS,
        200,
        10000,
    )
    assert (lowered["reserve"], lowered["transfer"], lowered["stock_base"]) == (5000, 45000, 30000)
    paid = split_cash(
        account(lowered, cash=50000, posted=-20000),
        100000,
        0.3,
        20000,
        100,
        DAYS[2],
        False,
        DAYS,
        200,
        10000,
    )
    assert paid["transfer"] == 0 and paid["reserve"] == 50000


def test_恢复股票仓位不预支卖出款():
    first = split_cash(account(), 100000, 0.3, 0, 100, DAYS[0], True, DAYS, 0, 10000)
    rising = split_cash(
        account(first, cash=0, posted=-70000),
        100000,
        0.8,
        70000,
        100,
        DAYS[1],
        True,
        DAYS,
        700,
        10000,
    )
    assert rising["sell"] == 500 and rising["stock_cash"] == 0 and rising["stock_base"] == 80000
    after = split_cash(
        account(rising, cash=49980, posted=-70000),
        99980,
        0.8,
        20000,
        100,
        DAYS[2],
        False,
        DAYS,
        200,
        10000,
    )
    assert after["stock_cash"] == 49980 and after["reserve"] == 0


def test_出入金按目标分配国债分红留在国债账():
    first = split_cash(account(), 100000, 0.8, 0, 100, DAYS[0], True, DAYS, 0, 10000)
    second = split_cash(
        account(first, cash=110025, posted=25, flow=10000),
        110025,
        0.8,
        0,
        100,
        DAYS[1],
        False,
        DAYS,
        0,
        10000,
    )
    assert second["reserve"] == 22025 and second["stock_cash"] == 88000
    third = split_cash(
        account(second, cash=95025, posted=25, flow=-5000),
        95025,
        0.8,
        0,
        100,
        DAYS[2],
        False,
        DAYS,
        0,
        10000,
    )
    assert third["reserve"] == 19025 and third["stock_cash"] == 76000


def 同行业计划(held, weights):
    from app.domain.dividend_manual import plan

    state = account(cash=100000 - sum(held.values()) * 10)
    state.update(
        cash=state["balance"],
        first_day=DAYS[0],
        debt=0,
        positions=[
            dict(symbol=s, qty=q, available=q, cost=10, bought="2025-04-01")
            for s, q in held.items()
        ],
    )
    sectors = dict.fromkeys(held.keys() | weights.keys(), "银行")
    target = dict(
        day=DAYS[0], rebalance=DAYS[0], equity=0.8, weights=weights, weak=[], sectors=sectors
    )
    bond = "511010.SH"
    bars = {s: {"close": 10} for s in sectors}
    bars[bond] = dict(close=141, volume=1000)
    plan(state, target, bars, {}, DAYS[0], DAYS[1], "test", bond=bond, sessions=DAYS, weekly=True)
    return [(o["symbol"], o["side"], o["qty"]) for o in state["signals"] if o["symbol"] != bond]


def test_普通减仓后按剩余市值最大者保护():
    assert 同行业计划({"a": 1000, "b": 1200}, {"a": 0.135, "b": 0.134}) == [("b", "卖出", 200)]


def test_离池已消除超限不重复减仓():
    assert 同行业计划({"a": 1100, "b": 1200}, {"a": 0.15}) == [("b", "卖出", 1200)]


def test_行业剩余额度恰好一手时不重复扣除费用():
    assert 同行业计划({"b": 1000, "c": 897}, {"b": 0.128, "c": 0.115, "a": 0.10}) == [
        ("a", "买入", 100)
    ]
