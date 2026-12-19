"""只在隔离测试中构造旧版发布范围，覆盖已下架账户的原有流程。"""

from app.domain import ddr_core, resonance, strategy_core
from app.domain.strategy_core import Family

HISTORICAL = {
    **{code: Family.RESONANCE for code in resonance.BENCHMARKS},
    **{code: strategy_core.account_family(code) for code in ddr_core.NAMES},
}


def use_historical_catalog(monkeypatch):
    from app.api.v1 import resonance as api
    from app.services import signal_journal
    from app.services.strategy_runtime import tracking

    codes = {**HISTORICAL, **strategy_core.STRATEGIES}
    for module in (strategy_core, api, tracking, signal_journal):
        monkeypatch.setattr(module, "STRATEGIES", codes)
    monkeypatch.setattr(strategy_core, "PUBLISHED_CODES", frozenset(codes))
