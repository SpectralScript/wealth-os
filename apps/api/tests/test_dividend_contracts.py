"""逐笔融资合约的到期、展期和部分清偿边界。"""

import pytest

from app.domain.external_facts import ManualFactBatch
from app.domain.strategy_kernel import dividend_credit, money


def test_跨月截断及分次偿还():
    book = {}
    dividend_credit.record_loan(book, "2023-08-31", "600001.SH", 1000)
    dividend_credit.record_loan(book, "2023-09-01", "600002.SH", 2000)
    assert book["contracts"][0]["maturity"] == "2024-02-29"
    dividend_credit.repay_fifo(book, 1200)
    assert len(book["contracts"]) == 1
    assert book["contracts"][0]["principal"] == 1800
    dividend_credit.repay_fifo(book, 1800)
    assert book["contracts"] == []


@pytest.mark.parametrize(
    "status,end,urgent",
    [
        ("pending", "2026-03-16", True),
        ("extended", "2026-03-17", False),
        ("active", "2026-02-20", True),
        ("rejected", "2026-04-01", True),
    ],
)
def test_展期以实际日期为准(status, end, urgent):
    funding = dict(room=5000, excess=0)
    state = dict(
        debt=2012,
        unpaid_interest=12,
        contracts=[
            dict(principal=1000, maturity=end, status=status, contract_id="A"),
            dict(principal=1000, maturity="2026-05-01", contract_id="B"),
        ],
    )
    dividend_credit.due_guard(funding, state, "2026-03-01")
    assert funding["room"] == (0 if urgent else 5000)
    assert funding["excess"] == (1012 if urgent else 0)
    state["contracts"].pop()
    dividend_credit.due_guard(funding, state, "2026-03-01")
    assert funding["missing_contracts"] and funding["room"] == 0


def test_手工回填重复编号错账和未来合约拒绝():
    loan = dict(
        contract_id="1",
        symbol="600000",
        opened="2026-01-02",
        maturity="2026-06-02",
        principal="1000",
        status="active",
    )
    batch = dict(
        portfolio_id="p",
        account_id="a",
        record_date="2026-01-03",
        cash_balance="100",
        available_cash="100",
        entries=[],
    )
    broker = dict(
        baseline=None, debt="1005", unpaid_interest="5", credit="0", sellable={}, contracts=[loan]
    )
    ManualFactBatch(**batch, broker=broker)
    for change in [
        dict(debt="1000"),
        dict(debt="2005", contracts=[loan, loan]),
        dict(contracts=[dict(loan, opened="2026-01-04")]),
    ]:
        with pytest.raises(ValueError):
            ManualFactBatch(**batch, broker=broker | change)


def test_融资增强半分与预算边界不抬高额度():
    from app.domain.strategy_kernel import dividend_credit

    assert money(1.005) == 1.01
    assert money(0.00499) == 0
    for amount, limit in [(0, 0), (99.9999, 0), (100, 100), (100.0001, 100), (99123.45, 99100)]:
        assert dividend_credit.spending_limit(amount) == limit <= amount


def test_融资增强周末计息与临期尾款结清():
    from app.domain.dividend_manual import HF_VERSION
    from app.services.strategy_runtime.dividend.reference import accrue, settle

    book = dict(
        credit_policy=HF_VERSION,
        positions=[],
        signals=[],
        lots={},
        rights=[],
        days=[dict(day="2026-12-11")],
        balance=2000,
        interest=0,
        debt=1000,
        financing_pct=100,
    )
    dividend_credit.record_loan(book, "2026-06-20", "600001.SH", 1000)
    accrue(book, "2026-12-14")
    assert book["debt"] == 1000.33 and book["unpaid_interest"] == 0.33
    book["financing"] = {"excess": 1000.33}
    settle(book, "2026-12-14", {}, [])
    assert book["balance"] == 999.67
    assert book["debt"] == book["unpaid_interest"] == 0 and book["contracts"] == []
    accrue(book, "2026-12-15")
    assert book["interest"] == 0.33
    funding = dict(room=999, excess=0)
    dividend_credit.due_guard(funding, book, "2026-12-16")
    assert funding["room"] == 999


def test_真实未清尾款不能按模拟精度消除():
    funding = dict(room=1000, excess=0)
    state = dict(
        debt=0.0001, contracts=[dict(contract_id="A", maturity="2026-12-20", principal="0.0001")]
    )
    dividend_credit.due_guard(funding, state, "2026-12-16")
    assert funding["room"] == 0 and funding["repay_due"] == 0.0001
    assert state["debt"] == 0.0001


def test_信用账户按年化百分之四预留未还本金利息且不改变真实负债():
    from app.domain.strategy_kernel import dividend_credit

    state = dict(debt=365100, unpaid_interest=100)
    funding = dict(ceiling=500000, room=100000)
    dividend_credit.reserve_interest(funding, state, 400000, "2026-12-11", "2026-12-14")
    assert funding["room"] == pytest.approx(34900 - 120)
    assert state == dict(debt=365100, unpaid_interest=100)


def test_盘前与人工调整核对同一批分笔委托():
    from app.domain.resonance_controls import dividend_budget, effective
    from app.domain.strategy_kernel import FeedError

    day = "2026-12-18"
    signal = dict(
        symbol="600001.SH",
        side="买入",
        qty=300,
        limit=10,
        funding="分笔买入",
        parts=[dict(qty=100, funding="现金买入"), dict(qty=200, funding="融资买入")],
    )
    log = dict(opening_cash=1100, financing={"room": 2000}, auction_day=day)
    state = dict(days=[log], signals=[signal], cash=1100, balance=1100, due=day)
    orders = effective(state)
    before = dividend_budget(state, orders, preopen=True)
    assert before == dividend_budget(state, orders)
    assert before["loan"] == 2000 and before["checked"]
    with pytest.raises(FeedError, match="计划外"):
        dividend_budget(state, [signal | {"symbol": "600002.SH"}], preopen=True)
    for preopen in (True, False):
        with pytest.raises(FeedError, match="现金"):
            dividend_budget(state | {"cash": 1000}, orders, preopen=preopen)
        log["financing"]["room"] = 1999
        with pytest.raises(FeedError, match="融资"):
            dividend_budget(state, orders, preopen=preopen)
        log["financing"]["room"] = 2000
    state["changes"] = {signal["symbol"]: None}
    assert dividend_budget(state, effective(state)) == dict(cash=0, loan=0, checked=True)
