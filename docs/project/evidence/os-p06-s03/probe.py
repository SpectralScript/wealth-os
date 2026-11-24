"""复跑 OS-P06-S03 的源码观察。仅使用 WealthQuant 自带的合成样本。"""

import json
from dataclasses import fields
from importlib.util import find_spec
from inspect import signature

from pandas.testing import assert_frame_equal
from tests.unit.test_compatible_account import data

from wealth_quant import backtest
from wealth_quant.backtest.account.compatible_account import run_compatible_account
from wealth_quant.backtest.account.incremental import ShadowPortfolio
from wealth_quant.backtest.persistence.account_checkpoint import AccountCheckpoint
from wealth_quant.research import PaperTradingObservation

# 账户实现路径仅用于复现现有行为，生产接入以公开的领域入口和制品协议为准。
days, market, signals, policy = data()
initial_days = days[:-1]
initial_market = market.loc[market.date.isin(initial_days)]
initial_signals = signals.iloc[:1]
initial = dict(sessions=initial_days, events=[], policy=policy)
checkpoints = []
prefix = run_compatible_account(
    initial_market,
    initial_signals,
    **initial,
    stop_after=initial_days[1],
    checkpoint_callback=checkpoints.append,
)
text = checkpoints[-1].to_json()
assert not prefix.positions.empty


def resume(verification_market, verification_signals, sessions):
    return run_compatible_account(
        verification_market,
        verification_signals,
        sessions=sessions,
        events=[],
        policy=policy,
        checkpoint=AccountCheckpoint.from_json(text),
    )


uninterrupted = run_compatible_account(initial_market, initial_signals, **initial)
resumed = resume(initial_market, initial_signals, initial_days)
tables = ("daily", "trades", "rights", "positions", "share_allocations")
for table in tables:
    assert_frame_equal(getattr(resumed, table), getattr(uninterrupted, table))

# 确认同一批输入可恢复，同时记录追加未来输入时实际发生的错误。
append_errors = {}
for case, quotes, stream, sessions in (
    ("next_signal", initial_market, signals, initial_days),
    ("next_session_and_market", market, initial_signals, days),
    ("next_signal_session_and_market", market, signals, days),
):
    try:
        resume(quotes, stream, sessions)
    except ValueError as error:
        assert "固定输入" in str(error)
        append_errors[case] = str(error)
    else:
        raise AssertionError(f"{case} 已可续跑，应重新评估公共契约。")

result = run_compatible_account(market, signals, sessions=days, events=[], policy=policy)
assert result.daily.iloc[-1]["date"].date() == days[-1]
assert set(result.positions["symbol"]) == {"A", "B"}
print(json.dumps({
    "fixture": "wealth-quant/tests/unit/test_compatible_account.py::data",
    "same_frozen_input": {
        "through": str(checkpoints[-1].through),
        "schema": json.loads(text)["schema"],
        "identical_tables": tables,
    },
    "append_rejected": append_errors,
    "rebuild_from_genesis_has_both_signals": True,
    "public_backtest_exports": sorted(backtest.__all__),
    "event_backtester_run_parameters": list(signature(backtest.EventBacktester.run).parameters),
    "documented_legacy_account_paths_importable": {
        name: find_spec(f"wealth_quant.backtest.{name}") is not None
        for name in ("account_checkpoint", "compatible_account", "verified_account")
    },
    "shadow_portfolio_public_codecs": [
        name for name in ("from_dict", "to_dict", "from_json", "to_json")
        if hasattr(ShadowPortfolio, name)
    ],
    "paper_observation_fields": sorted(field.name for field in fields(PaperTradingObservation)),
}, ensure_ascii=False, indent=2))
