"""行情特征的外部类型与函数绑定。"""

from wealth_quant.features.candle_patterns import CandlePattern as CandlePattern
from wealth_quant.features.candle_patterns import CandlePatternStatus as CandlePatternStatus
from wealth_quant.features.chart_bars import chart_period_start as chart_period_start
from wealth_quant.features.chart_intraday_activity import (
    MINUTE_VOLUME_PRICE_DUAL_BASIS as MINUTE_VOLUME_PRICE_DUAL_BASIS,
)
from wealth_quant.features.chart_intraday_activity import (
    MINUTE_VOLUME_PRICE_LOCAL_BASIS as MINUTE_VOLUME_PRICE_LOCAL_BASIS,
)
from wealth_quant.features.chart_intraday_activity import Participation as Participation
from wealth_quant.features.chart_intraday_activity import PricePath as PricePath
from wealth_quant.features.chart_intraday_activity import VolumeComparison as VolumeComparison
from wealth_quant.features.chart_intraday_activity import VwapLocation as VwapLocation
from wealth_quant.features.chart_intraday_volume_price import (
    MINUTE_SIGNAL_RULES as MINUTE_SIGNAL_RULES,
)
from wealth_quant.features.chart_intraday_volume_price import (
    MINUTE_VOLUME_PRICE_BASIS as MINUTE_VOLUME_PRICE_BASIS,
)
from wealth_quant.features.chart_intraday_volume_price import (
    MINUTE_VOLUME_PRICE_CLASSIFICATION as MINUTE_VOLUME_PRICE_CLASSIFICATION,
)
from wealth_quant.features.chart_intraday_volume_price import (
    MINUTE_VOLUME_PRICE_CONFIRMATION as MINUTE_VOLUME_PRICE_CONFIRMATION,
)
from wealth_quant.features.chart_intraday_volume_price import (
    MINUTE_VOLUME_PRICE_MICROSTRUCTURE as MINUTE_VOLUME_PRICE_MICROSTRUCTURE,
)
from wealth_quant.features.chart_intraday_volume_price import (
    MINUTE_VOLUME_PRICE_RETEST as MINUTE_VOLUME_PRICE_RETEST,
)
from wealth_quant.features.chart_intraday_volume_price import (
    MINUTE_VOLUME_PRICE_VWAP as MINUTE_VOLUME_PRICE_VWAP,
)
from wealth_quant.features.chart_intraday_volume_price import IntradayDirection as IntradayDirection
from wealth_quant.features.chart_intraday_volume_price import IntradayVolume as IntradayVolume
from wealth_quant.features.chart_intraday_volume_price import MinutePhase as MinutePhase
from wealth_quant.features.chart_intraday_volume_price import MinuteSignalCode as MinuteSignalCode
from wealth_quant.features.chart_intraday_volume_price import (
    MinuteSignalStatus as MinuteSignalStatus,
)
from wealth_quant.features.chart_price_phases import EvidenceUnit as EvidenceUnit
from wealth_quant.features.chart_price_phases import PhaseCode as PhaseCode
from wealth_quant.features.chart_price_phases import PhaseState as PhaseState
from wealth_quant.features.chart_price_phases import PhaseStatus as PhaseStatus
from wealth_quant.features.chart_volume_context import PriceRegion as PriceRegion
from wealth_quant.features.chart_volume_context import PriceTrend as PriceTrend
from wealth_quant.features.chart_volume_context import (
    VolumeCombinationCode as VolumeCombinationCode,
)
from wealth_quant.features.chart_volume_context import VolumeSetupCode as VolumeSetupCode
from wealth_quant.features.chart_volume_context import VolumeSetupStatus as VolumeSetupStatus
from wealth_quant.features.chart_volume_price import VolumePriceCode as VolumePriceCode
from wealth_quant.features.market_anomalies import AnomalyCode as AnomalyCode
from wealth_quant.features.market_anomalies import Family as Family
from wealth_quant.features.market_anomalies import Trend as Trend
from wealth_quant.features.market_anomaly_rules import Profile as Profile
from wealth_quant.features.market_box_breakout import BoxBreakout as BoxBreakout
from wealth_quant.features.market_box_evaluation import BoxBreakoutTiming as BoxBreakoutTiming
from wealth_quant.features.market_rebound import ReboundEvidence as ReboundEvidence
from wealth_quant.features.market_uptrend import UptrendStage as UptrendStage
from wealth_quant.features.market_uptrend_evaluation import EarlyUptrendTiming as EarlyUptrendTiming
from wealth_quant.features.market_uptrend_evaluation import SpeedBand as SpeedBand
from wealth_quant.features.market_uptrend_evaluation import UptrendForecast as UptrendForecast
from wealth_quant.features.market_uptrend_evaluation import (
    UptrendForecastCheck as UptrendForecastCheck,
)
from wealth_quant.features.market_uptrend_evaluation import (
    UptrendOutcomeSummary as UptrendOutcomeSummary,
)
from wealth_quant.features.market_volume import VolumePriceRange as VolumePriceRange
from wealth_quant.features.moving_average_patterns import (
    MovingAveragePattern as MovingAveragePattern,
)
from wealth_quant.features.moving_average_patterns import (
    MovingAveragePatternStatus as MovingAveragePatternStatus,
)
from wealth_quant.features.price_structure import PriceEventCode as PriceEventCode
from wealth_quant.features.price_structure import PriceEventStatus as PriceEventStatus
from wealth_quant.features.price_structure import SwingKind as SwingKind
from wealth_quant.features.trend_stage_rules import TrendStageScope as TrendStageScope
from wealth_quant.features.trend_stages import TrendStage as TrendStage
from wealth_quant.features.trend_stages import TrendStageCategory as TrendStageCategory
from wealth_quant.features.trend_stages import TrendStageDirection as TrendStageDirection
from wealth_quant.features.trend_stages import TrendStageStatus as TrendStageStatus
from wealth_quant.features.weekly_pullback import WeeklyPullback as WeeklyPullback
