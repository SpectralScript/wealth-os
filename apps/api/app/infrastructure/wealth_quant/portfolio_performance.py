"""将已确认事实及固定基准投影至 WealthQuant 的纯计算公共契约。"""

from collections.abc import Mapping
from datetime import datetime, time

from app.application.quant_gateway import QuantPortfolioPerformanceRequest
from app.core.time import CHINA_TZ


def evaluate(request: QuantPortfolioPerformanceRequest) -> Mapping[str, object]:
    from wealth_quant.portfolio import (
        PeriodCashDividend,
        PeriodCashFlow,
        PeriodPriceBenchmark,
        PeriodTrade,
        PortfolioValuationSnapshot,
        evaluate_portfolio_period,
    )

    start = PortfolioValuationSnapshot.from_dict(request.start.model_dump(mode="json"))
    end = PortfolioValuationSnapshot.from_dict(request.end.model_dump(mode="json"))
    index = request.benchmark
    return evaluate_portfolio_period(
        start,
        end,
        cash_adjustment=request.facts.cash_adjustment,
        external_flows=tuple(
            PeriodCashFlow(row.occurred_at, row.amount) for row in request.facts.cash_flows
        ),
        trades=tuple(
            PeriodTrade(
                row.instrument_id,
                row.traded_at,
                row.quantity if row.side == "buy" else -row.quantity,
                row.price,
                row.gross_amount,
                row.commission,
                row.tax,
                row.other_fee,
            )
            for row in request.facts.trades
        ),
        dividends=tuple(
            PeriodCashDividend(
                row.instrument_id,
                datetime.combine(row.recorded_on, time.max, CHINA_TZ),
                row.actual_gross_cash,
                row.actual_tax,
            )
            for row in request.facts.dividends
        ),
        benchmark=PeriodPriceBenchmark(
            index.start.symbol,
            index.version_id,
            start.valued_at,
            end.valued_at,
            index.start.close,
            index.end.close,
        ),
    ).to_dict()
