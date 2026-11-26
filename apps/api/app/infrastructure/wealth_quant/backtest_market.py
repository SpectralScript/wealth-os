"""通过公共 Query 与执行证据绑定器消费小范围归档行情。"""

import json
from datetime import date, datetime, timedelta
from typing import TYPE_CHECKING, Any, cast

from app.application.quant_gateway import QuantGatewayInputError
from app.domain.fixed_backtest import FixedMarketBar, RealMarketSnapshot, RealMarketSource

if TYPE_CHECKING:
    from wealth_quant.backtest import BacktestRunRequest


def read_market(workspace: Any, source: RealMarketSource) -> RealMarketSnapshot:
    import pyarrow as pa  # type: ignore[import-untyped]
    from wealth_quant.backtest import BacktestDataReference
    from wealth_quant.data import DataVersionId, Query
    from wealth_quant.data.definitions.market.specs import MARKET_SPECS
    from wealth_quant.data.processing.execution_standard import EXECUTION_SPEC
    from wealth_quant.data.processing.trading_sessions import TRADING_SESSION_SPEC
    from wealth_quant.data.reference.market_calendar import (
        CalendarId,
        CalendarSourceEvidence,
        MarketCalendar,
        SessionPhase,
        TradingCalendarDay,
        TradingDayType,
        official_session_rules,
    )
    from wealth_quant.data.reference.security_master import HistoryMode

    specs = {
        **MARKET_SPECS,
        EXECUTION_SPEC.name: EXECUTION_SPEC,
        TRADING_SESSION_SPEC.name: TRADING_SESSION_SPEC,
    }
    data = workspace.data
    dataset = workspace.datasets.load(source.dataset_id)
    binding = BacktestDataReference.from_dataset(dataset, component="daily_prices")
    manifest = dataset.manifest
    if (
        str(binding.version_id) != source.prices
        or not dataset.replayable
        or manifest is None
        or dataset.symbols != (source.asset_id,)
        or dataset.start != source.start
        or dataset.end != source.end
        or (manifest.symbols, manifest.start, manifest.end)
        != ((source.asset_id,), source.start, source.end)
        or set(dataset.components) != {"data.daily_prices", "universes.explicit"}
        or any(component.row_count > 7 for component in dataset.components.values())
    ):
        raise QuantGatewayInputError("执行行情 Dataset 与授权固定行情范围或版本不一致。")
    dataset.verify()

    def rows(
        name: str, version_id: str, field: str, filters: dict[str, str]
    ) -> list[dict[str, Any]]:
        version = DataVersionId(version_id)
        spec = data.repository.get(version).spec
        if spec.spec_hash != specs[name].spec_hash:
            raise QuantGatewayInputError(f"行情准入要求固定标准版本 {name}。")
        result = data.query(
            Query(
                version,
                "physical_history",
                range_field=field,
                range_start=source.start,
                range_end=source.end,
                filters=filters,
                maximum_rows=8,
                batch_rows=8,
            ),
            maximum_scan_bytes=2 * 1024 * 1024,
        )
        reader = result.batches
        try:
            return cast(
                list[dict[str, Any]],
                pa.Table.from_batches(list(reader), schema=result.schema).to_pylist(),
            )
        finally:
            reader.close()

    calendar = rows(
        "trading_calendar", source.calendar, "calendar_date", {"calendar_id": "sse_a_share"}
    )
    expected = [source.start + timedelta(days=i) for i in range((source.end - source.start).days)]
    if sorted(row["calendar_date"] for row in calendar) != expected:
        raise QuantGatewayInputError("固定交易日历必须逐日覆盖区间，不能跳过缺证日期。")
    trading_days = sorted(row["calendar_date"] for row in calendar if row["is_open"])
    if not 1 <= len(trading_days) <= 3:
        raise QuantGatewayInputError("归档回测须有一至三个可核对的开市会话。")

    venue_days = tuple(
        TradingCalendarDay(
            CalendarId.SSE_A_SHARE,
            row["calendar_date"],
            TradingDayType(row["day_type"]),
            row["previous_trading_date"],
            None if row["is_open"] else "固定交易日历闭市",
            CalendarSourceEvidence(
                publisher="TuShare",
                title="固定沪市 A 股交易日历",
                url="https://tushare.pro/document/2?doc_id=26",
                source_version=source.calendar,
                published_at=None,
                known_at=row["known_at"],
                ingested_at=row["known_at"],
                history_mode=HistoryMode.CURRENT_RESTATED,
            ),
        )
        for row in calendar
    )
    cutoff = max(row.source.known_at for row in venue_days)
    # 固定公共会话规则资料快照的接收日期，以便同一归档可重复装配。
    venue = MarketCalendar(
        venue_days,
        official_session_rules(ingested_at=datetime.fromisoformat("2026-09-01T00:00:00+00:00")),
    )
    sessions = {
        (str(rule.rule_hash), window.start.isoformat(), rule.source.known_at)
        for day in venue.days
        if day.is_open
        for rule in (venue.resolve_rule(day, known_at=cutoff),)
        for window in rule.sessions
        if window.phase == SessionPhase.CONTINUOUS_MORNING
    }
    if len(sessions) != 1:
        raise QuantGatewayInputError("归档区间必须使用同一公开开盘会话规则。")
    rule_hash, open_time, rule_known_at = sessions.pop()

    prices = rows("daily_prices", source.prices, "trade_date", {"symbol": source.asset_id})
    execution = rows(
        "execution_market_inputs", source.execution, "trade_date", {"ts_code": source.asset_id}
    )
    trading = rows("trading_sessions", source.trading, "trade_date", {"symbol": source.asset_id})
    for table in (prices, execution, trading):
        table.sort(key=lambda row: row["trade_date"])
        if [row["trade_date"] for row in table] != trading_days:
            raise QuantGatewayInputError("归档报价、限价与状态须逐日覆盖固定开市会话。")
    bars = []
    for price, limits in zip(prices, execution, strict=True):
        if (
            price["exchange"] != "SSE"
            or price["currency"] != "CNY"
            or not limits["limit_verified"]
            or not limits["raw_price_usable"]
            or int(price["volume"]) != price["volume"]
            or price["open"] != limits["open"]
            or price["close"] != limits["close"]
        ):
            raise QuantGatewayInputError("未复权报价与可信限价标准的固定证据不一致。")
        bars.append(
            FixedMarketBar(
                trade_date=price["trade_date"],
                open=str(price["open"]),
                close=str(price["close"]),
                lower_limit=str(limits["down_limit"]),
                upper_limit=str(limits["up_limit"]),
                volume=int(price["volume"]),
            )
        )
    return RealMarketSnapshot(
        source=source,
        dataset_name=binding.name,
        bars=tuple(bars),
        execution=tuple(json.loads(json.dumps(execution, default=_isoformat, allow_nan=False))),
        trading=tuple(json.loads(json.dumps(trading, default=_isoformat, allow_nan=False))),
        session_rule_hash=rule_hash,
        open_time=open_time,
        calendar_known_at=max(cutoff, rule_known_at),
    )


def _isoformat(value: date | datetime) -> str:
    return value.isoformat()


def bind_market(request: "BacktestRunRequest", market: RealMarketSnapshot) -> "BacktestRunRequest":
    import pyarrow as pa
    from wealth_quant.backtest.evaluation.evidence_inputs import bind_standard_execution_inputs
    from wealth_quant.backtest.execution.trading_status import bind_standard_trading_sessions
    from wealth_quant.data import DataVersionId
    from wealth_quant.data.processing.execution_standard import EXECUTION_SPEC
    from wealth_quant.data.processing.trading_sessions import TRADING_SESSION_SPEC

    def table(values: tuple[dict[str, Any], ...], schema: Any) -> Any:
        return pa.Table.from_pylist(
            [
                {
                    **row,
                    "trade_date": date.fromisoformat(row["trade_date"]),
                    "known_at": datetime.fromisoformat(row["known_at"]),
                }
                for row in values
            ],
            schema=schema,
        )

    bound = bind_standard_execution_inputs(
        request,
        table(market.execution, EXECUTION_SPEC.schema),
        version_id=DataVersionId(market.source.execution),
    )
    return bind_standard_trading_sessions(
        bound,
        table(market.trading, TRADING_SESSION_SPEC.schema),
        version_id=DataVersionId(market.source.trading),
    )
