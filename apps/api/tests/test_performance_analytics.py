from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.models import (
    Account,
    AccountLedgerSnapshot,
    CashMovement,
    DailyBarRecord,
    DataProviderRecord,
    Exchange,
    FactorExposureRecord,
    FactorModelRelease,
    Instrument,
    InvestmentPolicy,
    Market,
    PerformanceDaily,
    Portfolio,
    PortfolioLedgerSnapshot,
    RiskBudget,
    User,
)
from app.services.reviews import build_performance_analytics


def build_session() -> Session:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    session_local = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )
    return session_local()


def test_performance_analytics_builds_twr_drawdown_and_benchmark_metrics() -> None:
    start = date(2026, 7, 15)
    with build_session() as db:
        user = User(
            email="performance-analytics@example.com",
            display_name="绩效分析用户",
            password_hash="hashed-password",
        )
        portfolio = Portfolio(
            user=user,
            name="绩效分析组合",
            base_currency="CNY",
            status="active",
        )
        market = Market(
            code="CN",
            name="中国内地",
            currency="CNY",
            timezone="Asia/Shanghai",
        )
        exchange = Exchange(market=market, code="SSE", name="上海证券交易所")
        benchmark = Instrument(
            market=market,
            exchange=exchange,
            symbol="000300.SH",
            name="沪深300",
            instrument_type="index",
            lot_size=1,
            tick_size="0.01",
            listing_status="listed",
        )
        provider = DataProviderRecord(
            code="performance-analytics",
            name="绩效分析行情",
            provider_type="file",
            config={},
            is_active=True,
        )
        db.add_all([user, portfolio, market, exchange, benchmark, provider])
        db.flush()
        policy = InvestmentPolicy(
            user_id=user.id,
            portfolio=portfolio,
            name="含基准政策",
            version=1,
            status="active",
            effective_from=start,
            allowed_markets=["CN"],
            min_cash_weight=Decimal("0.05"),
            max_cash_weight=Decimal("1"),
            max_position_weight=Decimal("0.35"),
            max_turnover=Decimal("0.25"),
            min_trade_weight=Decimal("0.01"),
            benchmark_instrument=benchmark,
            benchmark_market="CN",
            benchmark_symbol=benchmark.symbol,
            transaction_costs=[],
        )
        db.add(policy)

        daily_rows = (
            (start, Decimal("100"), Decimal("110"), Decimal("0"), Decimal("0.10")),
            (
                start + timedelta(days=1),
                Decimal("110"),
                Decimal("88"),
                Decimal("0"),
                Decimal("-0.20"),
            ),
            (
                start + timedelta(days=2),
                Decimal("88"),
                Decimal("106.8"),
                Decimal("10"),
                Decimal("0.10"),
            ),
        )
        attribution_rows = {
            start: (
                ("cn-bank", "CN", "银行", "6"),
                ("us-tech", "US", "科技", "4"),
            ),
            start + timedelta(days=1): (
                ("cn-bank", "CN", "银行", "-12"),
                ("us-tech", "US", "科技", "-10"),
            ),
            start + timedelta(days=2): (
                ("cn-bank", "CN", "银行", "3.8"),
                ("us-tech", "US", "科技", "5"),
            ),
        }
        for performance_date, beginning, ending, cash_flow, return_rate in daily_rows:
            db.add(
                PerformanceDaily(
                    portfolio=portfolio,
                    performance_date=performance_date,
                    attribution_type="total",
                    status="ready",
                    model_version="close-to-close-lot-ledger-v2",
                    input_hash=f"hash-{performance_date.isoformat()}",
                    generation=1,
                    beginning_equity=beginning,
                    ending_equity=ending,
                    cash_flow=cash_flow,
                    realized_pnl=Decimal("0"),
                    unrealized_pnl=ending - beginning - cash_flow,
                    fee=Decimal("0"),
                    return_rate=return_rate,
                    attribution={
                        "by_instrument": [
                            {
                                "instrument_id": instrument_id,
                                "market": item_market,
                                "industry": industry,
                                "net_pnl": net_pnl,
                                "fee": "0",
                            }
                            for instrument_id, item_market, industry, net_pnl in (
                                attribution_rows[performance_date]
                            )
                        ],
                        "by_currency": [
                            {
                                "currency": "CNY",
                                "net_pnl": str(ending - beginning - cash_flow),
                                "fee": "0",
                                "instrument_ids": ["cn-bank", "us-tech"],
                            }
                        ],
                    },
                    data_lineage={},
                )
            )
        for trade_date, close in (
            (start - timedelta(days=1), Decimal("100")),
            (start, Decimal("105")),
            (start + timedelta(days=1), Decimal("94.5")),
            (start + timedelta(days=2), Decimal("96.39")),
        ):
            db.add(
                DailyBarRecord(
                    provider=provider,
                    instrument=benchmark,
                    market="CN",
                    symbol=benchmark.symbol,
                    trade_date=trade_date,
                    open=close,
                    high=close,
                    low=close,
                    close=close,
                    volume=1,
                    amount=close,
                )
            )
        db.flush()

        analytics = build_performance_analytics(
            db,
            user_id=user.id,
            portfolio_id=portfolio.id,
            start=start,
            end=start + timedelta(days=2),
        )

        assert analytics["status"] == "ready"
        assert analytics["observation_count"] == 3
        assert analytics["twr_return"] == Decimal("-0.03200000")
        assert analytics["maximum_drawdown"] == Decimal("0.20000000")
        assert analytics["current_drawdown"] == Decimal("0.12000000")
        assert analytics["drawdown_peak_date"] == start
        assert analytics["drawdown_trough_date"] == start + timedelta(days=1)
        assert analytics["drawdown_recovery_date"] is None
        assert analytics["drawdown_recovery_days"] is None
        assert analytics["current_drawdown_duration_days"] == 2
        assert analytics["money_weighted_return"] == Decimal("-0.03147541")
        assert analytics["money_weighted_method"] == "modified-dietz-date-midpoint-v1"
        assert analytics["net_external_cash_flow"] == Decimal("10")
        assert analytics["best_day_return"] == Decimal("0.10000000")
        assert analytics["worst_day_return"] == Decimal("-0.20000000")
        assert analytics["positive_day_ratio"] == Decimal("0.66666667")
        assert analytics["top_5_positive_return_concentration"] == Decimal("1.00000000")
        assert analytics["benchmark_return"] == Decimal("-0.03610000")
        assert analytics["excess_return"] == Decimal("0.00425355")
        assert analytics["benchmark_observation_count"] == 3
        assert analytics["currency_attribution"] == [
            {
                "key": "CNY",
                "net_pnl": Decimal("-3.2"),
                "fee": Decimal("0"),
                "gross_pnl": Decimal("40.8"),
                "gross_pnl_share": Decimal("1.00000000"),
                "observation_count": 3,
                "instrument_count": 2,
            }
        ]
        assert analytics["annualized_return"] is None
        assert analytics["annualized_volatility"] is None
        assert analytics["tracking_error"] is None
        assert analytics["information_ratio"] is None
        assert analytics["factor_attribution"]["status"] == "not_configured"
        points = analytics["points"]
        assert isinstance(points, list)
        assert points[-1]["cash_flow"] == Decimal("10")
        assert points[-1]["cumulative_return"] == Decimal("-0.03200000")
        assert analytics["monthly_returns"] == [
            {
                "year": 2026,
                "month": 7,
                "observation_count": 3,
                "return_rate": Decimal("-0.03200000"),
                "net_pnl": Decimal("-3.2"),
                "cash_flow": Decimal("10"),
            }
        ]
        assert analytics["market_attribution"] == [
            {
                "key": "CN",
                "net_pnl": Decimal("-2.2"),
                "fee": Decimal("0"),
                "gross_pnl": Decimal("21.8"),
                "gross_pnl_share": Decimal("0.53431373"),
                "observation_count": 3,
                "instrument_count": 1,
            },
            {
                "key": "US",
                "net_pnl": Decimal("-1"),
                "fee": Decimal("0"),
                "gross_pnl": Decimal("19"),
                "gross_pnl_share": Decimal("0.46568627"),
                "observation_count": 3,
                "instrument_count": 1,
            },
        ]
        assert [item["key"] for item in analytics["industry_attribution"]] == [
            "银行",
            "科技",
        ]


def test_performance_analytics_links_factor_contributions_to_period_twr() -> None:
    start = date(2026, 7, 15)
    with build_session() as db:
        user = User(
            email="factor-performance@example.com",
            display_name="因子绩效用户",
            password_hash="hashed-password",
        )
        portfolio = Portfolio(
            user=user,
            name="因子绩效组合",
            base_currency="CNY",
            status="active",
        )
        market = Market(
            code="CN",
            name="中国内地",
            currency="CNY",
            timezone="Asia/Shanghai",
        )
        exchange = Exchange(market=market, code="SSE", name="上海证券交易所")
        instrument = Instrument(
            market=market,
            exchange=exchange,
            symbol="600000.SH",
            name="浦发银行",
            instrument_type="stock",
            lot_size=100,
            tick_size="0.01",
            listing_status="listed",
        )
        provider = DataProviderRecord(
            code="factor-performance",
            name="因子绩效测试",
            provider_type="file",
            config={},
            is_active=True,
        )
        db.add_all([user, portfolio, market, exchange, instrument, provider])
        db.flush()

        known_at = datetime(2026, 7, 18, 9, tzinfo=UTC)
        release = FactorModelRelease(
            owner_user_id=user.id,
            research_run_id="research-run-factor-performance",
            artifact_id="artifact-factor-performance",
            model_code="WQ_RESEARCH_20260717_FACTORPERF01",
            name="质量因子模型",
            version="1",
            status="published",
            as_of=start,
            known_at=known_at,
            normalization="zscore",
            factor_definitions=[
                {
                    "code": "quality_zscore",
                    "name": "质量因子",
                    "formula": "zscore(quality)",
                }
            ],
            history_start=start - timedelta(days=1),
            exposure_date_count=2,
            universe_size=1,
            factor_risk_status="ready",
            factor_return_model_version="categorical-controlled-wls-next-session-v3",
            factor_covariance_model_version="ledoit-wolf-factor-returns-v2",
            factor_return_observation_count=2,
            factor_returns=[
                {
                    "exposure_date": (start - timedelta(days=1)).isoformat(),
                    "return_date": start.isoformat(),
                    "factor_returns": {"quality_zscore": 0.01},
                    "industry_returns": {"BANK": 0.002},
                    "control_returns": {
                        "industry": {"BANK": 0.002},
                        "country": {"CN": 0.001},
                        "fundamental_profitability": {"high": 0.0005},
                    },
                    "intercept": 0.001,
                },
                {
                    "exposure_date": start.isoformat(),
                    "return_date": (start + timedelta(days=1)).isoformat(),
                    "factor_returns": {"quality_zscore": 0.01},
                    "industry_returns": {"BANK": 0.002},
                    "control_returns": {
                        "industry": {"BANK": 0.002},
                        "country": {"CN": 0.001},
                        "fundamental_profitability": {"high": 0.0005},
                    },
                    "intercept": 0.001,
                },
            ],
            annualized_expected_returns={},
            annualized_factor_volatility={},
            factor_covariance={},
            factor_correlation={},
            regression_weight_scheme="sqrt-trailing-20-session-amount-v1",
            categorical_control_statuses={
                "industry": "ready",
                "country": "ready",
                "fundamental_profitability": "ready",
            },
            categorical_control_schemes={
                "industry": "TUSHARE_INDUSTRY",
                "country": "ISO_3166_1_ALPHA2_MARKET_MASTER_V1",
                "fundamental_profitability": "POINT_IN_TIME_ROE_BUCKETS_V1",
            },
            industry_control_status="ready",
            industry_classification_scheme="TUSHARE_INDUSTRY",
            specific_risk_model_version="bayesian-shrunk-residual-volatility-v1",
            specific_risk_status="ready",
            annualized_specific_volatility={instrument.id: 0.2},
            specific_risk_observation_counts={instrument.id: 20},
            factor_risk_findings=[],
            source_hash="f" * 64,
            published_at=known_at,
        )
        budget = RiskBudget(
            user_id=user.id,
            portfolio=portfolio,
            name="研究因子预算",
            version=1,
            status="active",
            effective_from=start,
            max_portfolio_stress_loss=Decimal("0.30"),
            max_position_stress_contribution=Decimal("0.20"),
            enforce_factor_limits=True,
            factor_model_code=release.model_code,
            factor_limits=[],
            market_shocks=[{"market": "CN", "shock": "-0.20"}],
        )
        db.add_all([release, budget])
        for exposure_date, exposure in (
            (start - timedelta(days=1), Decimal("1.5")),
            (start, Decimal("1")),
        ):
            db.add(
                FactorExposureRecord(
                    provider=provider,
                    factor_model_release=release,
                    instrument=instrument,
                    factor_code="quality_zscore",
                    model_code=release.model_code,
                    as_of=exposure_date,
                    exposure=exposure,
                    observation_count=60,
                    source_hash="e" * 64,
                    known_at=known_at,
                    ingested_at=known_at,
                    data_lineage={
                        "factor_name": "质量因子",
                        "industry_code": "BANK",
                        "industry_name": "银行",
                        "categorical_controls": {
                            "country": {
                                "status": "ready",
                                "label": "CN",
                            },
                            "fundamental_profitability": {
                                "status": "ready",
                                "label": "high",
                            },
                        },
                    },
                )
            )
        for performance_date, beginning, ending, return_rate, market_value in (
            (
                start,
                Decimal("100"),
                Decimal("102"),
                Decimal("0.02"),
                Decimal("80"),
            ),
            (
                start + timedelta(days=1),
                Decimal("102"),
                Decimal("103.02"),
                Decimal("0.01"),
                Decimal("81.6"),
            ),
        ):
            db.add(
                PerformanceDaily(
                    portfolio=portfolio,
                    performance_date=performance_date,
                    attribution_type="total",
                    status="ready",
                    model_version="close-to-close-lot-ledger-v4",
                    input_hash=f"factor-{performance_date.isoformat()}",
                    generation=1,
                    beginning_equity=beginning,
                    ending_equity=ending,
                    cash_flow=Decimal("0"),
                    realized_pnl=Decimal("0"),
                    unrealized_pnl=ending - beginning,
                    fee=Decimal("0"),
                    return_rate=return_rate,
                    attribution={
                        "by_instrument": [
                            {
                                "instrument_id": instrument.id,
                                "market": "CN",
                                "industry": "银行",
                                "beginning_market_value_local": str(market_value),
                                "previous_fx_rate": "1",
                                "net_pnl": str(ending - beginning),
                                "fee": "0",
                            }
                        ]
                    },
                    data_lineage={},
                )
            )
        db.flush()

        analytics = build_performance_analytics(
            db,
            user_id=user.id,
            portfolio_id=portfolio.id,
            start=start,
            end=start + timedelta(days=1),
        )

        attribution = analytics["factor_attribution"]
        assert attribution["status"] == "ready"
        assert attribution["coverage_ratio"] == Decimal("1.00000000")
        assert attribution["average_instrument_coverage_ratio"] == Decimal("1.00000000")
        assert attribution["covered_observation_count"] == 2
        assert attribution["total_linked_return"] == Decimal("0.03020000")
        assert attribution["factor_contributions"][0]["code"] == "quality_zscore"
        assert attribution["industry_contributions"][0]["name"] == "银行"
        assert {
            item["control_code"] for item in attribution["categorical_control_contributions"]
        } == {"country", "fundamental_profitability"}
        linked_sum = (
            sum(
                (item["return_contribution"] for item in attribution["factor_contributions"]),
                Decimal("0"),
            )
            + sum(
                (item["return_contribution"] for item in attribution["industry_contributions"]),
                Decimal("0"),
            )
            + sum(
                (
                    item["return_contribution"]
                    for item in attribution["categorical_control_contributions"]
                ),
                Decimal("0"),
            )
            + attribution["intercept_contribution"]
            + attribution["residual_contribution"]
        )
        assert linked_sum == Decimal("0.03020000")
        assert attribution["reconciliation_difference"] == Decimal("0")
        assert [point["status"] for point in attribution["daily_points"]] == [
            "covered",
            "covered",
        ]


def test_performance_analytics_tracks_drawdown_recovery_across_months() -> None:
    start = date(2026, 1, 30)
    with build_session() as db:
        user = User(
            email="performance-recovery@example.com",
            display_name="回撤恢复用户",
            password_hash="hashed-password",
        )
        portfolio = Portfolio(
            user=user,
            name="回撤恢复组合",
            base_currency="CNY",
            status="active",
        )
        daily_rows = (
            (start, Decimal("100"), Decimal("110"), Decimal("0.10")),
            (start + timedelta(days=1), Decimal("110"), Decimal("88"), Decimal("-0.20")),
            (start + timedelta(days=2), Decimal("88"), Decimal("110"), Decimal("0.25")),
        )
        for performance_date, beginning, ending, return_rate in daily_rows:
            db.add(
                PerformanceDaily(
                    portfolio=portfolio,
                    performance_date=performance_date,
                    attribution_type="total",
                    status="ready",
                    model_version="close-to-close-lot-ledger-v2",
                    input_hash=f"recovery-{performance_date.isoformat()}",
                    generation=1,
                    beginning_equity=beginning,
                    ending_equity=ending,
                    cash_flow=Decimal("0"),
                    realized_pnl=Decimal("0"),
                    unrealized_pnl=ending - beginning,
                    fee=Decimal("0"),
                    return_rate=return_rate,
                    attribution={},
                    data_lineage={},
                )
            )
        db.add_all([user, portfolio])
        db.flush()

        analytics = build_performance_analytics(
            db,
            user_id=user.id,
            portfolio_id=portfolio.id,
            start=start,
            end=start + timedelta(days=2),
        )

        assert analytics["maximum_drawdown"] == Decimal("0.20000000")
        assert analytics["drawdown_recovery_date"] == start + timedelta(days=2)
        assert analytics["drawdown_recovery_days"] == 2
        assert analytics["current_drawdown"] == Decimal("0E-8")
        assert analytics["current_drawdown_duration_days"] == 0
        assert analytics["money_weighted_return"] == Decimal("0.10000000")
        monthly_returns = analytics["monthly_returns"]
        assert isinstance(monthly_returns, list)
        assert [item["return_rate"] for item in monthly_returns] == [
            Decimal("-0.12000000"),
            Decimal("0.25000000"),
        ]


def test_performance_analytics_is_partial_without_policy_benchmark() -> None:
    performance_date = date(2026, 7, 18)
    with build_session() as db:
        user = User(
            email="performance-no-benchmark@example.com",
            display_name="无基准用户",
            password_hash="hashed-password",
        )
        portfolio = Portfolio(
            user=user,
            name="无基准组合",
            base_currency="CNY",
            status="active",
        )
        performance = PerformanceDaily(
            portfolio=portfolio,
            performance_date=performance_date,
            attribution_type="total",
            status="ready",
            model_version="close-to-close-lot-ledger-v2",
            input_hash="hash",
            generation=1,
            beginning_equity=Decimal("100"),
            ending_equity=Decimal("101"),
            cash_flow=Decimal("0"),
            realized_pnl=Decimal("0"),
            unrealized_pnl=Decimal("1"),
            fee=Decimal("0"),
            return_rate=Decimal("0.01"),
            attribution={
                "by_instrument": [
                    {
                        "instrument_id": "legacy-instrument",
                        "market": "CN",
                        "net_pnl": "1",
                        "fee": "0",
                    }
                ]
            },
            data_lineage={},
        )
        db.add_all([user, portfolio, performance])
        db.flush()

        analytics = build_performance_analytics(
            db,
            user_id=user.id,
            portfolio_id=portfolio.id,
            start=performance_date,
            end=performance_date,
        )

        assert analytics["status"] == "partial"
        assert analytics["twr_return"] == Decimal("0.01000000")
        assert analytics["benchmark_return"] is None
        assert "未配置绩效基准" in str(analytics["findings"])
        assert analytics["industry_attribution"][0]["key"] == "未分类"
        assert "缺少冻结行业分类" in str(analytics["findings"])


def test_performance_analytics_builds_auditable_intraday_xirr() -> None:
    start = date(2025, 1, 1)
    end = date(2026, 1, 1)
    occurred_at = datetime(2025, 7, 1, 2, 15, tzinfo=UTC)
    movement_date = date(2025, 7, 1)
    with build_session() as db:
        user = User(
            email="performance-xirr@example.com",
            display_name="XIRR 用户",
            password_hash="hashed-password",
        )
        portfolio = Portfolio(
            user=user,
            name="XIRR 组合",
            base_currency="CNY",
            status="active",
        )
        account = Account(
            portfolio=portfolio,
            name="模拟账户",
            account_type="simulated",
            currency="CNY",
            cash_balance=Decimal("1650"),
            available_cash=Decimal("1650"),
        )
        db.add_all([user, portfolio, account])
        db.flush()

        snapshots: dict[date, PortfolioLedgerSnapshot] = {}
        cash_by_date = {
            start: Decimal("1000"),
            movement_date: Decimal("1500"),
            end: Decimal("1650"),
        }
        for index, snapshot_date in enumerate((start, movement_date, end), start=1):
            snapshot = PortfolioLedgerSnapshot(
                portfolio_id=portfolio.id,
                snapshot_date=snapshot_date,
                status="ready",
                model_version="portfolio-ledger-eod-v2",
                input_hash=str(index) * 64,
                generation=1,
                base_currency="CNY",
                account_count=1,
                position_count=0,
                lot_count=0,
                fx_rate_count=0,
                data_lineage={},
            )
            db.add(snapshot)
            db.flush()
            db.add(
                AccountLedgerSnapshot(
                    ledger_snapshot_id=snapshot.id,
                    source_account_id=account.id,
                    name=account.name,
                    account_type=account.account_type,
                    currency=account.currency,
                    cash_balance=cash_by_date[snapshot_date],
                    available_cash=cash_by_date[snapshot_date],
                    fx_rate=Decimal("1"),
                    previous_fx_rate=Decimal("1"),
                    cash_balance_base=cash_by_date[snapshot_date],
                    available_cash_base=cash_by_date[snapshot_date],
                    source_updated_at=occurred_at,
                )
            )
            snapshots[snapshot_date] = snapshot
        db.add(
            CashMovement(
                account=account,
                movement_date=movement_date,
                occurred_at=occurred_at,
                amount=Decimal("500"),
                currency="CNY",
                movement_type="deposit",
                reference_type="manual",
                reference_id="xirr-deposit",
            )
        )
        db.add_all(
            [
                PerformanceDaily(
                    portfolio=portfolio,
                    performance_date=start,
                    attribution_type="total",
                    status="ready",
                    model_version="close-to-close-lot-ledger-v4",
                    input_hash="start",
                    generation=1,
                    beginning_equity=Decimal("1000"),
                    ending_equity=Decimal("1000"),
                    cash_flow=Decimal("0"),
                    realized_pnl=Decimal("0"),
                    unrealized_pnl=Decimal("0"),
                    fee=Decimal("0"),
                    return_rate=Decimal("0"),
                    attribution={},
                    data_lineage={"ledger_snapshot_id": snapshots[start].id},
                ),
                PerformanceDaily(
                    portfolio=portfolio,
                    performance_date=movement_date,
                    attribution_type="total",
                    status="ready",
                    model_version="close-to-close-lot-ledger-v4",
                    input_hash="movement",
                    generation=1,
                    beginning_equity=Decimal("1000"),
                    ending_equity=Decimal("1500"),
                    cash_flow=Decimal("500"),
                    realized_pnl=Decimal("0"),
                    unrealized_pnl=Decimal("0"),
                    fee=Decimal("0"),
                    return_rate=Decimal("0"),
                    attribution={},
                    data_lineage={"ledger_snapshot_id": snapshots[movement_date].id},
                ),
                PerformanceDaily(
                    portfolio=portfolio,
                    performance_date=end,
                    attribution_type="total",
                    status="ready",
                    model_version="close-to-close-lot-ledger-v4",
                    input_hash="end",
                    generation=1,
                    beginning_equity=Decimal("1500"),
                    ending_equity=Decimal("1650"),
                    cash_flow=Decimal("0"),
                    realized_pnl=Decimal("0"),
                    unrealized_pnl=Decimal("150"),
                    fee=Decimal("0"),
                    return_rate=Decimal("0.10"),
                    attribution={},
                    data_lineage={"ledger_snapshot_id": snapshots[end].id},
                ),
            ]
        )
        db.flush()

        analytics = build_performance_analytics(
            db,
            user_id=user.id,
            portfolio_id=portfolio.id,
            start=start,
            end=end,
        )

        xirr = analytics["xirr"]
        assert isinstance(xirr, dict)
        assert xirr["status"] == "ready"
        assert xirr["annualized_return"] is not None
        assert xirr["external_cash_flow_count"] == 1
        assert xirr["precise_time_count"] == 1
        assert xirr["assumed_time_count"] == 0
        assert xirr["timing_coverage_ratio"] == Decimal("1.00000000")
        assert len(xirr["cash_flows"]) == 3
