"""构造无外部请求的固定股票行情、估值、复权与交易日历。"""

from datetime import UTC, date, datetime, timedelta

import pyarrow as pa
import pytest
from wealth_quant import WorkspaceConfig, open_workspace
from wealth_quant.data import RawDataRequest
from wealth_quant.providers.tushare import (
    TushareProvider,
    tushare_market_layouts,
    tushare_source_fact_layouts,
)

SYMBOLS = ("000001.SZ", "600000.SH")
FIRST = date(2026, 9, 1)
LAST = FIRST + timedelta(days=9)
KNOWN = datetime(2026, 9, 21, tzinfo=UTC)
HASH = "sha256:" + "a" * 64
WORKSPACE_KEY = "b" * 64


class Token:
    def resolve(self):
        return "synthetic-no-network"


class SyntheticQuotes:
    def call(self, endpoint, parameters, **_kwargs):
        if endpoint == "trade_cal":
            start = datetime.strptime(parameters["start_date"], "%Y%m%d").date()
            end = datetime.strptime(parameters["end_date"], "%Y%m%d").date()
            return pa.Table.from_pylist(
                [
                    {
                        "exchange": "SSE",
                        "cal_date": f"{day:%Y%m%d}",
                        "is_open": 1,
                        "pretrade_date": None,
                    }
                    for day in (start + timedelta(days=i) for i in range((end - start).days + 1))
                ]
            )
        symbol = parameters["ts_code"]
        stock = SYMBOLS.index(symbol)
        rows = []
        for i in range(9):
            data = {
                "daily": {
                    "open": 10.0,
                    "high": 16.0,
                    "low": 9.0,
                    "close": 10.0 + i * (0.1 + 0.2 * stock),
                    "pre_close": 10.0,
                    "vol": 2.0,
                    "amount": 3.0,
                },
                "daily_basic": {"pb": 1.0 + stock},
                "adj_factor": {"adj_factor": 1.0},
            }
            rows.append(
                {
                    "ts_code": symbol,
                    "trade_date": f"{FIRST + timedelta(days=i):%Y%m%d}",
                    **data[endpoint],
                }
            )
        return pa.Table.from_pylist(rows)


@pytest.fixture(scope="module")
def fixed_store(tmp_path_factory):
    root = tmp_path_factory.mktemp("factor-evaluation")
    selected = root / "datasets" / WORKSPACE_KEY
    provider = TushareProvider(
        token=Token(),
        layouts=(
            *tushare_market_layouts(),
            *(
                layout
                for layout in tushare_source_fact_layouts()
                if layout.data_name == "daily_indicators"
            ),
        ),
        transport=SyntheticQuotes(),
        clock=lambda: KNOWN,
    )
    with open_workspace(
        WorkspaceConfig(root=selected, raw_maximum_age=None), providers={"tushare": provider}
    ) as workspace:
        bindings = []
        for name, entities in (
            ("daily_prices", SYMBOLS),
            ("daily_indicators", SYMBOLS),
            ("adjustment_factors", SYMBOLS),
            ("trading_calendar", ("SSE",)),
        ):
            start, end = (
                (FIRST - timedelta(days=45), KNOWN.date() + timedelta(days=1))
                if name == "trading_calendar"
                else (FIRST, LAST)
            )
            plan = workspace.raw.prepare(RawDataRequest(name, entities, start, end))
            version = workspace.data.publish_raw_plan(plan).version
            bindings.append(
                {
                    "data_name": name,
                    "plan_id": str(plan.plan_id),
                    "version_id": str(version.version_id),
                }
            )
    return root, selected, bindings
