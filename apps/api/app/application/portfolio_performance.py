"""授权两个估值、连续确认账单与指数点位，查询一次固定区间绩效。"""

from datetime import datetime, timedelta
from decimal import Decimal

from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.application.fixed_data import visible_fixed_data_reference
from app.application.portfolio_opening import OpeningConflict, OpeningNotFound
from app.application.portfolio_valuation import PortfolioValuations, ValuationRejected
from app.application.quant_gateway import (
    QuantFixedDataQuery,
    QuantGateway,
    QuantPortfolioPerformanceRequest,
)
from app.core.time import CHINA_TZ
from app.domain.external_facts import MAX_STATEMENT_ROWS, FactImportDetail
from app.domain.portfolio_performance import (
    BENCHMARK_ITEM,
    BenchmarkPoint,
    PerformanceBenchmark,
    PerformanceCashFlow,
    PerformanceDividend,
    PerformanceFacts,
    PerformanceQuery,
    PerformanceRead,
    PerformanceTrade,
    PeriodPerformanceNative,
)
from app.domain.portfolio_valuation import ValuationDetails
from app.models.fixed_data import FixedDataAccessReference

INDEX_COLUMNS = ("symbol", "trade_date", "known_at", "close")


def _period_facts(batch: FactImportDetail, posting_id: str) -> PerformanceFacts:
    flows: list[PerformanceCashFlow] = []
    trades: list[PerformanceTrade] = []
    dividends: list[PerformanceDividend] = []
    adjustment = Decimal(0)
    if sum(row.record_type != "broker_check" for row in batch.rows) > MAX_STATEMENT_ROWS:
        raise OpeningConflict("账单超过固定区间读取预算。")
    for row in batch.rows:
        data = row.normalized_data
        source = {"row_number": row.row_number, "source_row_hash": row.source_row_hash}
        if data.get("currency") != "CNY":
            raise OpeningConflict("账单包含当前估值区间无法折算的币种。")
        if row.record_type == "broker_check":
            adjustment += Decimal(str(data.get("cash_adjustment", 0)))
            if any(
                Decimal(str(data[key])) for key in ("debt", "borrowed", "repaid", "interest_paid")
            ):
                raise OpeningConflict("当前组合绩效不含融资负债与利息，暂不支持该融资区间。")
            continue
        if row.record_type == "cash_flow":
            flows.append(
                PerformanceCashFlow.model_validate(
                    {
                        **source,
                        **{
                            name: data.get(name)
                            for name in ("cash_flow_type", "occurred_at", "amount")
                        },
                    }
                )
            )
        elif row.record_type == "trade":
            trades.append(PerformanceTrade.from_fact(row))
        elif row.record_type == "corporate_action":
            if data.get("corporate_action_type") != "cash_dividend":
                raise OpeningConflict("当前区间只支持已确认的纯现金股息。")
            dividends.append(
                PerformanceDividend.model_validate(
                    {
                        **source,
                        "recorded_on": row.record_date,
                        **{
                            name: data.get(name)
                            for name in (
                                "instrument_id",
                                "symbol",
                                "actual_gross_cash",
                                "actual_tax",
                            )
                        },
                    }
                )
            )
        elif row.record_type not in {"balance", "position"}:
            raise OpeningConflict("账单包含绩效尚未支持的事实类型。")
    return PerformanceFacts(
        batch_id=batch.id,
        posting_id=posting_id,
        statement_sha256=batch.source_sha256,
        cash_flows=flows,
        trades=trades,
        dividends=dividends,
        cash_adjustment=adjustment,
    )


class PortfolioPerformance:
    def __init__(
        self, db: Session, owner: str, roles: frozenset[str], gateway: QuantGateway
    ) -> None:
        self.db = db
        self.owner = owner
        self.gateway = gateway
        self.valuations = PortfolioValuations(db, owner, roles, gateway)

    def evaluate(self, query: PerformanceQuery) -> PerformanceRead:
        scope = query.portfolio_id, query.account_id
        self.valuations.opening.require_account(*scope, lock=True)
        start = self.valuations.get(*scope, query.start_valuation_id)
        end = self.valuations.get(*scope, query.end_valuation_id)
        facts = self._facts(query, start, end)
        benchmark, source = self._benchmark(query, start.valued_at, end.valued_at)
        native = self.gateway.evaluate_portfolio_performance(
            QuantPortfolioPerformanceRequest(
                start.valuation, end.valuation, facts, benchmark, source
            )
        )
        labels = {
            item.instrument_id: item.symbol
            for item in (*start.business_input.price.prices, *end.business_input.price.prices)
        }
        labels.update((item.instrument_id, item.symbol) for item in facts.trades)
        return PerformanceRead(
            query=query,
            facts=facts,
            benchmark=benchmark,
            source_identity=source,
            start_at=start.valued_at,
            end_at=end.valued_at,
            instrument_labels=labels,
            result=PeriodPerformanceNative.model_validate(native),
        )

    def _facts(
        self, query: PerformanceQuery, start: ValuationDetails, end: ValuationDetails
    ) -> PerformanceFacts:
        opening, closing = start.business_input.checkpoint, end.business_input.checkpoint
        expected = opening.external_import_id or opening.opening_id
        if (
            start.valued_at >= end.valued_at
            or opening.opening_id != closing.opening_id
            or not closing.external_import_id
            or any(
                item.valuation.portfolio_id != query.account_id
                or item.valuation.base_currency != "CNY"
                for item in (start, end)
            )
        ):
            raise OpeningConflict("请选择同一账户、同一期初链的两个连续已确认估值。")
        scope = query.portfolio_id, query.account_id
        batch = self.valuations.facts.get(*scope, closing.external_import_id)
        if (
            batch.status != "confirmed"
            or batch.baseline_id != expected
            or batch.baseline_kind != ("external" if opening.external_import_id else "opening")
            or batch.period_start != opening.effective_on
            or batch.period_end != closing.effective_on
            or batch.source_sha256 != closing.statement_sha256
            or not any(p.action == "confirm" and p.id == closing.id for p in batch.postings)
        ):
            raise OpeningConflict("两端必须严格覆盖一份仍生效的连续确认账单，请重新选择区间。")
        try:
            return _period_facts(batch, closing.id)
        except ValidationError as error:
            raise OpeningConflict("已确认账单缺少绩效所需的实际资金流、成交或股息字段。") from error

    def _benchmark(
        self, query: PerformanceQuery, start_at: datetime, end_at: datetime
    ) -> tuple[PerformanceBenchmark, str]:
        reference = visible_fixed_data_reference(
            self.db, f"user:{self.owner}", query.benchmark_reference_id
        )
        if reference is None or reference.item_code != BENCHMARK_ITEM:
            raise OpeningNotFound("未找到该用户获授权的固定指数日行情。")
        detail = self.gateway.describe_data_version(
            reference.version_id, workspace_key=reference.workspace_key
        )
        units = {field.name: field.unit for field in detail.fields}
        if (
            detail.data_name != "index_prices"
            or detail.kind != "standard"
            or detail.version_id != reference.version_id
            or detail.known_at_field != "known_at"
            or not set(INDEX_COLUMNS).issubset(units)
            or units["close"] != "index_point"
        ):
            raise ValuationRejected(
                "performance_benchmark_contract", "请选择具有指数点位单位的标准固定价格指数。"
            )
        points = [
            self._point(
                reference, query.benchmark_symbol, at, detail.history_mode, detail.source_identity
            )
            for at in (start_at.astimezone(CHINA_TZ), end_at.astimezone(CHINA_TZ))
        ]
        return PerformanceBenchmark(
            reference_id=reference.id,
            version_id=reference.version_id,
            start=points[0],
            end=points[1],
        ), detail.source_identity

    def _point(
        self,
        reference: FixedDataAccessReference,
        symbol: str,
        at: datetime,
        history_mode: str,
        source: str,
    ) -> BenchmarkPoint:
        complete = history_mode == "complete"
        found = self.gateway.query_data_version(
            QuantFixedDataQuery(
                version_id=reference.version_id,
                range_field="trade_date",
                range_start=at.date(),
                range_end=at.date() + timedelta(days=1),
                columns=INDEX_COLUMNS,
                symbol_field="symbol",
                symbols=(symbol,),
                revision_view="point_in_time" if complete else "latest_within_version",
                as_of=at if complete else None,
                workspace_key=reference.workspace_key,
            )
        )
        if found.version_id != reference.version_id or found.source_identity != source:
            raise OpeningConflict("基准版本或源码环境已变化，请重试。")
        if len(found.rows) != 1:
            raise ValuationRejected(
                "performance_benchmark_coverage", f"{symbol} 缺少 {at.date()} 的唯一日收盘点位。"
            )
        try:
            point = BenchmarkPoint.model_validate({**found.rows[0], "query_hash": found.query_hash})
        except ValidationError as error:
            raise ValuationRejected(
                "performance_benchmark_invalid", f"{symbol} 在 {at.date()} 缺少有效时点或正点位。"
            ) from error
        if point.symbol != symbol or point.trade_date != at.date() or point.known_at > at:
            raise ValuationRejected(
                "performance_benchmark_time", f"{symbol} 行情和可得时点不满足 {at.date()} 日终。"
            )
        return point
