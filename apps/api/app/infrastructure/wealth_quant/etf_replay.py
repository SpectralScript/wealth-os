"""在项目证据与 WealthQuant ETF 撮合输入间统一投影报价、规则和权益。"""

from __future__ import annotations

from dataclasses import dataclass, replace
from decimal import Decimal
from typing import TYPE_CHECKING
from zoneinfo import ZoneInfo

from app.domain.sector_rotation_replay import EtfReplayTape

if TYPE_CHECKING:
    from wealth_quant.backtest.execution.entitlements import EntitlementEvent
    from wealth_quant.backtest.execution.etf_execution_bridge import (
        EtfExecutionPolicy,
        EtfTradingRule,
        ExecutionQuote,
    )
    from wealth_quant.research.etf.execution.industry_rotation import IndustryShareConversion


@dataclass(frozen=True, slots=True)
class NativeEtfTape:
    quotes: tuple[ExecutionQuote, ...]
    rules: tuple[EtfTradingRule, ...]
    dividends: tuple[EntitlementEvent, ...]
    conversions: tuple[IndustryShareConversion, ...]
    cost: EtfExecutionPolicy


def native_etf_tape(packet: EtfReplayTape) -> NativeEtfTape:
    from wealth_quant.backtest.execution.entitlements import EntitlementEvent
    from wealth_quant.backtest.execution.etf_execution_bridge import EtfTradingRule, ExecutionQuote
    from wealth_quant.research.etf.execution.industry_rotation import IndustryShareConversion
    from wealth_quant.research.etf.execution.replay_market import ETF_REPLAY_POLICY

    china = ZoneInfo("Asia/Shanghai")
    return NativeEtfTape(
        quotes=tuple(
            ExecutionQuote(
                **row.model_dump(exclude={"at", "available_at"}),
                at=row.at.astimezone(china).replace(tzinfo=None),
                available_at=row.available_at.astimezone(china).replace(tzinfo=None),
            )
            for row in packet.quotes
        ),
        rules=tuple(EtfTradingRule(**rule.model_dump()) for rule in packet.rules),
        dividends=tuple(
            EntitlementEvent(**row.model_dump(), shares_per_share=Decimal(0))
            for row in packet.dividends
        ),
        conversions=tuple(
            IndustryShareConversion(**row.model_dump()) for row in packet.conversions
        ),
        cost=replace(ETF_REPLAY_POLICY, **packet.cost.model_dump()),
    )
