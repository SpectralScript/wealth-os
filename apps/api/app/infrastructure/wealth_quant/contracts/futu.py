"""富途行情的量化接口绑定。"""

from wealth_quant.providers.futu_openapi import MAX_KLINE_BARS as MAX_KLINE_BARS
from wealth_quant.providers.futu_openapi import SNAPSHOT_PATH as SNAPSHOT_PATH
from wealth_quant.providers.futu_openapi import FutuAdjustment as FutuAdjustment
from wealth_quant.providers.futu_openapi import FutuDailyBar as FutuDailyBar
from wealth_quant.providers.futu_openapi import FutuInstrument as FutuInstrument
from wealth_quant.providers.futu_openapi import FutuInstrumentKind as FutuInstrumentKind
from wealth_quant.providers.futu_openapi import FutuOpenAPIError as FutuOpenAPIError
from wealth_quant.providers.futu_openapi import FutuQuoteProvider as FutuQuoteProvider
from wealth_quant.providers.futu_openapi import FutuSnapshot as FutuSnapshot
from wealth_quant.providers.futu_openapi import FutuTradingDay as FutuTradingDay
from wealth_quant.providers.futu_openapi import (
    futu_instrument_candidate as futu_instrument_candidate,
)
from wealth_quant.providers.futu_openapi import futu_market_zone as futu_market_zone
from wealth_quant.providers.futu_openapi import futu_quote_endpoint as futu_quote_endpoint
from wealth_quant.providers.futu_openapi import futu_regular_sessions as futu_regular_sessions
