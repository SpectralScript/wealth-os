"""纯决策接口。领域层不装配数据源、任务或存储。"""

from wealth_quant.strategy.series.api import IDENTITIES as IDENTITIES
from wealth_quant.strategy.series.api import (
    FeedError as FeedError,
)
from wealth_quant.strategy.series.api import Row as Row
from wealth_quant.strategy.series.api import (
    ddr as ddr,
)
from wealth_quant.strategy.series.api import (
    ddr_auction as ddr_auction,
)
from wealth_quant.strategy.series.api import (
    ddr_candidates as ddr_candidates,
)
from wealth_quant.strategy.series.api import (
    ddr_core as ddr_core,
)
from wealth_quant.strategy.series.api import (
    ddr_dynamic as ddr_dynamic,
)
from wealth_quant.strategy.series.api import (
    ddr_observers as ddr_observers,
)
from wealth_quant.strategy.series.api import (
    ddr_overlay as ddr_overlay,
)
from wealth_quant.strategy.series.api import (
    ddr_parent as ddr_parent,
)
from wealth_quant.strategy.series.api import (
    ddr_recovery as ddr_recovery,
)
from wealth_quant.strategy.series.api import (
    ddr_stream as ddr_stream,
)
from wealth_quant.strategy.series.api import (
    dividend_credit as dividend_credit,
)
from wealth_quant.strategy.series.api import (
    dividend_fees as dividend_fees,
)
from wealth_quant.strategy.series.api import (
    dividend_g4 as dividend_g4,
)
from wealth_quant.strategy.series.api import (
    dividend_g4_core as dividend_g4_core,
)
from wealth_quant.strategy.series.api import (
    dividend_manual as dividend_manual,
)
from wealth_quant.strategy.series.api import (
    dividend_roll as dividend_roll,
)
from wealth_quant.strategy.series.api import execution as execution
from wealth_quant.strategy.series.api import financing_room as financing_room
from wealth_quant.strategy.series.api import initial as initial
from wealth_quant.strategy.series.api import money as money
from wealth_quant.strategy.series.api import (
    resonance as resonance,
)
from wealth_quant.strategy.series.api import rounded_fee_components as rounded_fee_components
