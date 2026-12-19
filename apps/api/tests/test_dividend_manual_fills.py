"""手动执行的红利组合共用真实账户流水入口，仅核验隔离账本。"""

from decimal import Decimal

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Account, Order
from tests.test_external_facts import DECIDE, PATH, action
from tests.test_external_facts import context as context

pytest_plugins = ["tests.test_program_run_execution"]


@pytest.mark.parametrize("version,shares", [("P8", 100), ("P12", 200), ("P16", 300)])
def test_股票分笔成交和国债基金同批回填不产生委托(database, context, version, shares):
    client, _, scope, _ = context
    entries = []
    for i, (asset, side, qty, price, available) in enumerate(
        [
            ("ETF", "sell", 100, "100.123", 900),
            ("STOCK", "buy", shares, "10.00", 10),
            ("STOCK", "buy", 100, "10.01", 10),
        ]
    ):
        entries.append(
            dict(
                kind="trade",
                market="CN",
                symbol="SAMPLE-CN-" + asset,
                external_id=f"{version}-{i}",
                traded_at=f"2026-01-05T09:3{i}:00+08:00",
                side=side,
                quantity=str(qty),
                price=price,
                commission="5",
                available_quantity=str(available),
            )
        )
    cash = Decimal("100000") + Decimal("10012.30") - shares * 10 - 1001 - 15
    data = {
        **scope,
        "record_date": "2026-01-05",
        "entries": entries,
        "cash_balance": str(cash),
        "available_cash": str(cash),
    }

    def submit(key):
        return client.post(PATH + "/manual", headers={"Idempotency-Key": key}, json=data).json()

    batch = submit("first")
    assert batch["status"] == "review", batch
    assert submit("retry")["id"] == batch["id"]
    confirmed = action(context, batch["id"], "confirmation", DECIDE)
    assert confirmed.status_code == 200, confirmed.json()
    with Session(database) as db:
        book = db.get(Account, scope["account_id"])
        assert book.cash_balance == cash
        pos = {p.symbol: p for p in book.positions}
        assert pos["SAMPLE-CN-STOCK"].quantity == 110 + shares
        assert pos["SAMPLE-CN-STOCK"].available_quantity == 10
        assert pos["SAMPLE-CN-ETF"].quantity == 900
        assert db.scalar(select(func.count()).select_from(Order)) == 0
