"""向 DDR 五账户计算传入已核验的模型。"""

from wealth_quant.strategy.series.api import ddr_five as kernel

from app.domain.strategy_kernel import ddr
from app.infrastructure.wealth_quant.series.ddr import active as active
from app.infrastructure.wealth_quant.series.ddr import models as models

age = kernel.age
seed = kernel.seed
fees = kernel.fees
entitle = kernel.entitle
execute = kernel.execute
mark = kernel.mark


def base(x: ddr.Row, market: str) -> list[ddr.Row]:
    return kernel.base(x, market, models=models)


def retreat(x: ddr.Row) -> set[str]:
    return kernel.retreat(x, models=models)


def advance(previous: ddr.Row, day: ddr.Row, *, online: bool = False) -> ddr.Row:
    return kernel.advance(previous, day, online=online, models=models)
