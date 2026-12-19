"""历史计算接口。平台在调用前完成数据准入与账户隔离。"""

from wealth_quant.strategy.series.backtests import (
    ddr_replay as ddr_replay,
)
from wealth_quant.strategy.series.backtests import depth_replay as depth_replay
from wealth_quant.strategy.series.backtests import (
    dividend_history as dividend_history,
)
from wealth_quant.strategy.series.backtests import (
    dividend_replay as dividend_replay,
)
from wealth_quant.strategy.series.backtests import (
    g4_replay as g4_replay,
)
from wealth_quant.strategy.series.backtests import (
    resonance_replay as resonance_replay,
)
from wealth_quant.strategy.series.backtests import (
    weekly_replay as weekly_replay,
)
