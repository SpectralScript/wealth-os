"""用 WealthQuant 的合成样本比较完整回放的前缀与父区间试算。"""

import json

import pandas as pd
from pandas.testing import assert_frame_equal
from tests.unit.test_compatible_account import data

from wealth_quant.backtest.account.compatible_account import run_compatible_account

days, market, signals, policy = data()
parent_sessions = days[:-1]
parent = run_compatible_account(
    market.loc[market.date.isin(parent_sessions)],
    signals.iloc[:1],
    sessions=parent_sessions,
    events=[],
    policy=policy,
)
next_session_signal = signals.copy()
next_session_signal.loc[next_session_signal.index[-1], "date"] = pd.Timestamp(
    parent_sessions[-1]
)


def prefix(rows):
    if "date" not in rows:
        assert rows.empty
        return rows
    return rows.loc[
        pd.to_datetime(rows["date"]).dt.date.isin(parent_sessions)
    ].reset_index(drop=True)


observations = {}
for name, stream in (
    ("late_signal_within_parent_dates", signals),
    ("signal_for_next_session", next_session_signal),
):
    replayed = run_compatible_account(
        market, stream, sessions=days, events=[], policy=policy
    )
    changed_tables = []
    for table in ("daily", "trades", "rights", "positions", "share_allocations"):
        try:
            assert_frame_equal(
                prefix(getattr(parent, table)), prefix(getattr(replayed, table))
            )
        except AssertionError:
            changed_tables.append(table)
    columns = ["date", "symbol", "side", "quantity", "cash_change"]
    original_fills = prefix(parent.trades).loc[:, columns]
    replayed_fills = prefix(replayed.trades).loc[:, columns]
    observations[name] = {
        "latest_signal_date": str(pd.Timestamp(stream.iloc[-1]["date"]).date()),
        "changed_native_prefix_tables": changed_tables,
        "parent_fill_count": len(original_fills),
        "replayed_prefix_fill_count": len(replayed_fills),
        "parent_economic_fills_unchanged": original_fills.equals(replayed_fills),
    }

assert (
    observations["late_signal_within_parent_dates"]["replayed_prefix_fill_count"] == 3
)
assert observations["signal_for_next_session"]["parent_economic_fills_unchanged"]
assert observations["signal_for_next_session"]["changed_native_prefix_tables"]
print(
    json.dumps(
        {
            "fixture": "wealth-quant/tests/unit/test_compatible_account.py::data",
            "parent_through": str(parent_sessions[-1]),
            "extended_session": str(days[-1]),
            "full_replay_prefix": observations,
        },
        ensure_ascii=False,
        indent=2,
    )
)
