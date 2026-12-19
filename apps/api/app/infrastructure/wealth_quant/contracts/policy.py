"""政策资金的外部类型与函数绑定。"""

from wealth_quant.providers.csrc_policy_notices import CsrcPolicyNotice as CsrcPolicyNotice
from wealth_quant.providers.tushare.policy_capital import (
    DisclosedStockPosition as DisclosedStockPosition,
)
from wealth_quant.providers.tushare.policy_capital import EtfShareObservation as EtfShareObservation
from wealth_quant.research.studies.policy_capital import (
    assess_policy_capital as assess_policy_capital,
)
from wealth_quant.research.studies.policy_capital.catalog import BASKETS as BASKETS
from wealth_quant.research.studies.policy_capital.catalog import Entity as Entity
from wealth_quant.research.studies.policy_capital.contracts import VERSION as VERSION
from wealth_quant.research.studies.policy_capital.contracts import DailyFund as DailyFund
from wealth_quant.research.studies.policy_capital.contracts import Fund as Fund
from wealth_quant.research.studies.policy_capital.contracts import HoldingCap as HoldingCap
from wealth_quant.research.studies.policy_capital.contracts import IntradayFund as IntradayFund
from wealth_quant.research.studies.policy_capital.contracts import Market as Market
from wealth_quant.research.studies.policy_capital.contracts import Mode as Mode
from wealth_quant.research.studies.policy_capital.contracts import NamedHolding as NamedHolding
from wealth_quant.research.studies.policy_capital.contracts import (
    PolicyCapitalPacket as PolicyCapitalPacket,
)
from wealth_quant.research.studies.policy_capital.contracts import (
    PolicyCapitalReport as PolicyCapitalReport,
)
from wealth_quant.research.studies.policy_capital.contracts import PolicyEvent as PolicyEvent
from wealth_quant.research.studies.policy_capital.contracts import Source as Source
