"""向 DDR 观察策略传入受管模型。"""

from datetime import date

from wealth_quant.strategy.series.api import ddr_active as kernel

from app.domain.strategy_kernel import ddr
from app.infrastructure.wealth_quant.series.ddr import models as ddr_models

regime = kernel.regime
cycle = kernel.cycle
phase = kernel.phase
stage = kernel.stage
candidates = kernel.candidates
shock = kernel.shock
intents = kernel.intents


def predict(group: str, year: int, rows: ddr.Row) -> ddr.Row:
    return kernel.predict(group, year, rows, models=ddr_models)


def veto(d: date, r: ddr.Row, sec: ddr.Row, path: list[float]) -> tuple[bool, bool]:
    return kernel.veto(d, r, sec, path, models=ddr_models)


def step(state: ddr.Row, x: ddr.Row) -> ddr.Row:
    return kernel.step(state, x, models=ddr_models)
