"""向独立回放器注入已登记版本、受管行业截面和与线上相同的计划入口。"""

from app.domain.strategy_kernel import ddr
from app.infrastructure.wealth_quant.series.ddr import original as ddr_original
from app.infrastructure.wealth_quant.series.ddr import sector44 as ddr44
from app.infrastructure.wealth_quant.series.replay import ddr_replay


class R1Replay(ddr_replay.R1Replay):
    def __init__(self, data: ddr.Row, code: str, capital: float, limit: int = 0) -> None:
        if code not in ddr_original.ORIGINAL:
            raise ValueError("只允许原版 R1 代码")
        super().__init__(
            data,
            code,
            capital,
            limit,
            sector_version=ddr44.SECTOR_VERSION,
            as_of=ddr44.as_of,
            planner=ddr_original.plan,
        )
