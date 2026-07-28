from datetime import date, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.time import CHINA_TZ, now_china
from app.db.base import Base
from app.models import (
    Account,
    AdjustmentFactorRecord,
    AuditLog,
    CorporateAction,
    CorporateActionEntitlement,
    CorporateActionLedgerEvent,
    DailyBarRecord,
    DataProviderRecord,
    DataSourceSelection,
    Exchange,
    FxRateRecord,
    Instrument,
    InstrumentClassification,
    InvestmentPolicy,
    Market,
    MarketCalendar,
    MarketRule,
    OrderPlan,
    Portfolio,
    Position,
    RiskBudget,
    RiskSnapshot,
    Strategy,
    StrategyVersion,
    User,
)
from app.services.corporate_action_lineage import freeze_corporate_action_state
from app.services.fx_conversions import (
    approve_fx_conversion_plan,
    execute_fx_conversion_plan,
)
from app.services.policy import create_investment_policy
from app.services.rebalance import (
    RebalanceValidationError,
    StrategySleeve,
    StrategySleevePosition,
    TargetAllocation,
    TargetPortfolioValidationError,
    adjust_rebalance_proposal,
    approve_rebalance_proposal,
    calculate_rebalance_proposal,
    convert_rebalance_to_order_plans,
    create_multi_strategy_target,
    create_rebalance_fx_conversion_plan,
    create_target_portfolio,
    reject_rebalance_proposal,
)
from app.services.risk_budget import create_risk_budget
from app.services.transaction_costs import transaction_cost_profile_by_market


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


def seed_rebalance_fixture(db: Session):
    user = User(
        email="rebalance@example.com",
        display_name="再平衡投资者",
        password_hash="hashed-password",
    )
    portfolio = Portfolio(
        user=user,
        name="中低频组合",
        base_currency="CNY",
        status="active",
    )
    account = Account(
        portfolio=portfolio,
        name="模拟现金账户",
        account_type="simulated",
        currency="CNY",
        cash_balance=Decimal("50000"),
        available_cash=Decimal("50000"),
    )
    market = Market(code="CN", name="A 股", currency="CNY", timezone="Asia/Shanghai")
    exchange = Exchange(market=market, code="SSE", name="上海证券交易所")
    first = Instrument(
        market=market,
        exchange=exchange,
        symbol="600000.SS",
        name="浦发银行",
        instrument_type="stock",
        lot_size=100,
        tick_size="0.01",
        listing_status="listed",
    )
    second = Instrument(
        market=market,
        exchange=exchange,
        symbol="600001.SS",
        name="目标证券",
        instrument_type="stock",
        lot_size=100,
        tick_size="0.01",
        listing_status="listed",
    )
    provider = DataProviderRecord(
        code="test-provider",
        name="测试数据源",
        provider_type="file",
        config={},
        is_active=True,
    )
    position = Position(
        portfolio=portfolio,
        account=account,
        instrument=first,
        market="CN",
        symbol=first.symbol,
        quantity=Decimal("500"),
        available_quantity=Decimal("500"),
        average_cost=Decimal("80"),
        last_price=Decimal("100"),
        market_value=Decimal("50000"),
    )
    bar = DailyBarRecord(
        provider=provider,
        instrument=second,
        market="CN",
        symbol=second.symbol,
        trade_date=date(2026, 7, 18),
        open=Decimal("50"),
        high=Decimal("50"),
        low=Decimal("50"),
        close=Decimal("50"),
        volume=10000,
        amount=Decimal("500000"),
    )
    first_bar = DailyBarRecord(
        provider=provider,
        instrument=first,
        market="CN",
        symbol=first.symbol,
        trade_date=date(2026, 7, 18),
        open=Decimal("100"),
        high=Decimal("100"),
        low=Decimal("100"),
        close=Decimal("100"),
        volume=10000,
        amount=Decimal("1000000"),
    )
    calendar = MarketCalendar(
        market=market,
        trade_date=date(2026, 7, 18),
        is_open=True,
    )
    db.add_all(
        [
            user,
            portfolio,
            account,
            market,
            exchange,
            first,
            second,
            provider,
            position,
            bar,
            first_bar,
            calendar,
        ]
    )
    db.flush()
    db.add(
        InvestmentPolicy(
            user_id=user.id,
            portfolio_id=portfolio.id,
            name="测试宽松政策",
            version=1,
            status="active",
            effective_from=date(2026, 7, 18),
            allowed_markets=["CN"],
            min_cash_weight=Decimal("0"),
            max_cash_weight=Decimal("1"),
            max_position_weight=Decimal("0.80"),
            max_turnover=Decimal("1"),
            min_trade_weight=Decimal("0"),
        )
    )
    db.add(
        RiskBudget(
            user_id=user.id,
            portfolio_id=portfolio.id,
            name="测试宽松风险预算",
            version=1,
            status="active",
            effective_from=date(2026, 7, 18),
            max_portfolio_stress_loss=Decimal("1"),
            max_position_stress_contribution=Decimal("1"),
            market_shocks=[{"market": "CN", "shock": "-0.20"}],
        )
    )
    db.flush()
    return user, portfolio, account, first, second, position


def seed_applied_corporate_action_event(
    db: Session,
    *,
    user: User,
    portfolio: Portfolio,
    account: Account,
    instrument: Instrument,
) -> CorporateActionLedgerEvent:
    event_time = datetime(2026, 7, 18, 15, 0, tzinfo=CHINA_TZ)
    action = CorporateAction(
        instrument=instrument,
        action_type="dividend_and_stock",
        provider_code="test-provider",
        source_event_id="rebalance-lineage-dividend",
        source_hash="a" * 64,
        ex_date=event_time.date(),
        record_date=event_time.date(),
        payable_date=event_time.date(),
        effective_at=event_time,
        known_at=event_time,
        ingested_at=event_time,
        status="implemented",
        terms={"cash_dividend_after_tax_per_share": "0.1"},
    )
    db.add(action)
    db.flush()
    entitlement = CorporateActionEntitlement(
        user_id=user.id,
        portfolio_id=portfolio.id,
        account_id=account.id,
        corporate_action_id=action.id,
        instrument_id=instrument.id,
        provider_code=action.provider_code,
        source_event_id=action.source_event_id,
        source_hash=action.source_hash,
        action_type=action.action_type,
        record_date=event_time.date(),
        ex_date=event_time.date(),
        payable_date=event_time.date(),
        currency="CNY",
        execution_mode="simulated",
        status="accrued",
        quantity_basis=Decimal("500"),
        gross_cash_amount=Decimal("50"),
        estimated_tax_amount=Decimal("0"),
        net_cash_amount=Decimal("50"),
        share_quantity=Decimal("0"),
        price_adjustment_policy="raw_prices_with_explicit_cashflows",
        input_hash="b" * 64,
        terms={},
        evidence={},
    )
    db.add(entitlement)
    db.flush()
    event = CorporateActionLedgerEvent(
        entitlement_id=entitlement.id,
        event_type="cash_accrual",
        effective_date=event_time.date(),
        quantity_delta=Decimal("0"),
        cash_delta=Decimal("50"),
        input_hash="c" * 64,
        evidence={},
        applied_at=event_time,
    )
    db.add(event)
    db.flush()
    return event


def create_balanced_target(
    db: Session,
    *,
    user: User,
    portfolio: Portfolio,
):
    return create_target_portfolio(
        db,
        user_id=user.id,
        portfolio_id=portfolio.id,
        name="核心目标",
        as_of=date(2026, 7, 18),
        source_type="manual",
        source_id=None,
        cash_target_weight=Decimal("0.10"),
        rationale="降低单票集中度并保留现金。",
        allocations=[
            TargetAllocation(
                market="CN",
                symbol="600000.SS",
                target_weight=Decimal("0.40"),
            ),
            TargetAllocation(
                market="CN",
                symbol="600001.SS",
                target_weight=Decimal("0.50"),
            ),
        ],
    )


def add_industry_classification(
    db: Session,
    *,
    instrument: Instrument,
    name: str,
) -> InstrumentClassification:
    classification = InstrumentClassification(
        instrument=instrument,
        scheme="TUSHARE_INDUSTRY",
        level=1,
        code=None,
        name=name,
        provider_code="test-provider",
        source_hash=(instrument.id.replace("-", "") + name.encode("utf-8").hex()).ljust(64, "0")[
            :64
        ],
        valid_from=date(2026, 7, 18),
        valid_to=None,
        known_at=datetime(2026, 7, 18, 8, tzinfo=CHINA_TZ),
        ingested_at=datetime(2026, 7, 18, 8, tzinfo=CHINA_TZ),
    )
    db.add(classification)
    db.flush()
    return classification


def add_factor_price_history(
    db: Session,
    *,
    instruments: list[Instrument],
) -> None:
    as_of = date(2026, 7, 18)
    provider = db.scalar(
        select(DataProviderRecord).where(DataProviderRecord.code == "test-provider")
    )
    assert provider is not None
    existing_bars = list(
        db.scalars(
            select(DailyBarRecord).where(
                DailyBarRecord.instrument_id.in_([instrument.id for instrument in instruments])
            )
        )
    )
    bar_by_instrument_date = {(bar.instrument_id, bar.trade_date): bar for bar in existing_bars}
    for instrument in instruments:
        reference_bar = bar_by_instrument_date[(instrument.id, as_of)]
        reference_price = reference_bar.close
        for offset in range(252, -1, -1):
            trade_date = as_of - timedelta(days=offset)
            price = reference_price * (Decimal("1.001") if offset % 2 else Decimal("1"))
            known_at = datetime(2026, 7, 18, 8, tzinfo=CHINA_TZ) - timedelta(days=offset)
            bar = bar_by_instrument_date.get((instrument.id, trade_date))
            if bar is None:
                db.add(
                    DailyBarRecord(
                        provider=provider,
                        instrument=instrument,
                        market="CN",
                        symbol=instrument.symbol,
                        trade_date=trade_date,
                        open=price,
                        high=price,
                        low=price,
                        close=price,
                        volume=10000,
                        amount=price * 10000,
                        created_at=known_at,
                    )
                )
            else:
                bar.created_at = known_at
            db.add(
                AdjustmentFactorRecord(
                    provider=provider,
                    instrument=instrument,
                    market="CN",
                    symbol=instrument.symbol,
                    trade_date=trade_date,
                    adj_factor=Decimal("1"),
                    source_hash=(f"{instrument.id}:{trade_date.isoformat()}".encode().hex()).ljust(
                        64, "0"
                    )[:64],
                    known_at=known_at,
                    ingested_at=known_at,
                    created_at=known_at,
                )
            )
    db.flush()


def seed_strategy_versions(db: Session) -> tuple[StrategyVersion, StrategyVersion]:
    first = Strategy(code="value_sleeve", name="价值袖套", is_active=True)
    second = Strategy(code="momentum_sleeve", name="动量袖套", is_active=True)
    first_version = StrategyVersion(
        strategy=first,
        version="v1",
        parameters={},
        is_active=True,
    )
    second_version = StrategyVersion(
        strategy=second,
        version="v2",
        parameters={},
        is_active=True,
    )
    db.add_all([first, second, first_version, second_version])
    db.flush()
    return first_version, second_version


def test_multi_strategy_target_merges_overlap_and_preserves_contributions() -> None:
    with build_session() as db:
        user, portfolio, _account, _first, _second, _position = seed_rebalance_fixture(db)
        value_version, momentum_version = seed_strategy_versions(db)

        target = create_multi_strategy_target(
            db,
            user_id=user.id,
            portfolio_id=portfolio.id,
            name="多策略核心目标",
            as_of=date(2026, 7, 18),
            cash_target_weight=Decimal("0.10"),
            rationale="价值与动量各自管理独立资金袖套。",
            sleeves=[
                StrategySleeve(
                    strategy_version_id=value_version.id,
                    strategy_run_id=None,
                    allocation_weight=Decimal("0.50"),
                    positions=[
                        StrategySleevePosition(
                            market="CN",
                            symbol="600000.SS",
                            instrument_weight=Decimal("0.60"),
                        ),
                        StrategySleevePosition(
                            market="CN",
                            symbol="600001.SS",
                            instrument_weight=Decimal("0.40"),
                        ),
                    ],
                ),
                StrategySleeve(
                    strategy_version_id=momentum_version.id,
                    strategy_run_id=None,
                    allocation_weight=Decimal("0.40"),
                    positions=[
                        StrategySleevePosition(
                            market="CN",
                            symbol="600000.SS",
                            instrument_weight=Decimal("0.50"),
                        ),
                        StrategySleevePosition(
                            market="CN",
                            symbol="600001.SS",
                            instrument_weight=Decimal("0.50"),
                        ),
                    ],
                ),
            ],
        )

        assert target.source_type == "multi_strategy"
        assert target.source_id is not None
        assert {position.symbol: position.target_weight for position in target.positions} == {
            "600000.SS": Decimal("0.50"),
            "600001.SS": Decimal("0.40"),
        }
        assert len(target.strategy_contributions) == 4
        first_contributions = [
            item
            for item in target.strategy_contributions
            if item.target_position.symbol == "600000.SS"
        ]
        assert {item.strategy_code: item.contribution_weight for item in first_contributions} == {
            "value_sleeve": Decimal("0.30"),
            "momentum_sleeve": Decimal("0.20"),
        }
        composition = target.input_snapshot["strategy_composition"]
        assert isinstance(composition, dict)
        assert composition["overlaps"] == [
            {
                "market": "CN",
                "symbol": "600000.SS",
                "strategy_count": 2,
                "target_weight": "0.50000000",
            },
            {
                "market": "CN",
                "symbol": "600001.SS",
                "strategy_count": 2,
                "target_weight": "0.40000000",
            },
        ]
        audit = db.scalar(
            select(AuditLog).where(
                AuditLog.action == "rebalance.target_compose",
                AuditLog.entity_id == target.id,
            )
        )
        assert audit is not None


def test_multi_strategy_target_rejects_invalid_sleeve_weights() -> None:
    with build_session() as db:
        user, portfolio, _account, _first, _second, _position = seed_rebalance_fixture(db)
        value_version, momentum_version = seed_strategy_versions(db)
        sleeves = [
            StrategySleeve(
                strategy_version_id=version.id,
                strategy_run_id=None,
                allocation_weight=Decimal("0.40"),
                positions=[
                    StrategySleevePosition(
                        market="CN",
                        symbol="600000.SS",
                        instrument_weight=Decimal("1"),
                    )
                ],
            )
            for version in (value_version, momentum_version)
        ]

        with pytest.raises(TargetPortfolioValidationError, match="必须等于 1"):
            create_multi_strategy_target(
                db,
                user_id=user.id,
                portfolio_id=portfolio.id,
                name="错误多策略目标",
                as_of=date(2026, 7, 18),
                cash_target_weight=Decimal("0.10"),
                rationale=None,
                sleeves=sleeves,
            )


def test_target_portfolio_resolves_permanent_identity_and_versions() -> None:
    with build_session() as db:
        user, portfolio, _account, first, second, _position = seed_rebalance_fixture(db)

        first_version = create_balanced_target(db, user=user, portfolio=portfolio)
        second_version = create_balanced_target(db, user=user, portfolio=portfolio)

        assert first_version.version == 1
        assert second_version.version == 2
        assert first_version.status == "superseded"
        assert second_version.status == "active"
        assert {position.instrument_id for position in first_version.positions} == {
            first.id,
            second.id,
        }
        assert first_version.cash_target_weight == Decimal("0.10")


def test_target_portfolio_freezes_and_rechecks_industry_currency_exposures() -> None:
    with build_session() as db:
        user, portfolio, account, first, second, _position = seed_rebalance_fixture(db)
        first_classification = add_industry_classification(
            db,
            instrument=first,
            name="银行",
        )
        second_classification = add_industry_classification(
            db,
            instrument=second,
            name="信息技术",
        )
        budget = db.scalar(select(RiskBudget).where(RiskBudget.portfolio_id == portfolio.id))
        assert budget is not None
        budget.enforce_exposure_limits = True
        budget.max_industry_weight = Decimal("0.60")
        budget.max_currency_weight = Decimal("1")
        budget.industry_classification_scheme = "TUSHARE_INDUSTRY"

        target = create_balanced_target(db, user=user, portfolio=portfolio)

        assert {
            position.symbol: (
                position.currency,
                position.industry,
                position.industry_classification_record_id,
                position.industry_exposures,
            )
            for position in target.positions
        } == {
            first.symbol: (
                "CNY",
                "银行",
                first_classification.id,
                {"银行": "1.00000000"},
            ),
            second.symbol: (
                "CNY",
                "信息技术",
                second_classification.id,
                {"信息技术": "1.00000000"},
            ),
        }
        exposure = target.input_snapshot["target_exposures"]
        assert isinstance(exposure, dict)
        assert exposure["model_version"] == "target-exposure-gates-v3"
        assert exposure["industry_weights"] == {
            "信息技术": "0.50000000",
            "银行": "0.40000000",
        }
        assert exposure["currency_weights"] == {"CNY": "1.00000000"}
        assert exposure["classification_record_ids"] == sorted(
            [first_classification.id, second_classification.id]
        )
        assert len(exposure["industry_lookthrough_evidence"]) == 2

        proposal = calculate_rebalance_proposal(
            db,
            user_id=user.id,
            target_portfolio_id=target.id,
            account_id=account.id,
            account_ids=[account.id],
            min_trade_weight=Decimal("0"),
            expires_in_days=7,
        )
        assert proposal.input_snapshot["target_exposures"] == exposure


def test_target_portfolio_freezes_and_rechecks_factor_exposures() -> None:
    with build_session() as db:
        user, portfolio, account, first, second, _position = seed_rebalance_fixture(db)
        add_factor_price_history(db, instruments=[first, second])
        budget = db.scalar(select(RiskBudget).where(RiskBudget.portfolio_id == portfolio.id))
        policy = db.scalar(
            select(InvestmentPolicy).where(InvestmentPolicy.portfolio_id == portfolio.id)
        )
        assert budget is not None
        assert policy is not None
        policy.benchmark_instrument = first
        policy.benchmark_market = "CN"
        policy.benchmark_symbol = first.symbol
        budget.enforce_factor_limits = True
        budget.factor_model_code = "WEALTHQUANT_STYLE_RISK_V2"
        budget.factor_exposure_max_age_days = 0
        budget.factor_limits = [
            {
                "factor_code": "realized_volatility_60d",
                "minimum": None,
                "maximum": "0.50",
            },
            {
                "factor_code": "momentum_12_1",
                "minimum": "-0.20",
                "maximum": None,
            },
            {
                "factor_code": "market_beta_252d",
                "minimum": None,
                "maximum": "1.30",
            },
        ]

        target = create_balanced_target(db, user=user, portfolio=portfolio)

        assert all(len(position.factor_exposures) == 3 for position in target.positions)
        exposure = target.input_snapshot["target_exposures"]
        assert isinstance(exposure, dict)
        assert exposure["factor_model_code"] == "WEALTHQUANT_STYLE_RISK_V2"
        assert set(exposure["factor_weights"]) == {
            "market_beta_252d",
            "momentum_12_1",
            "realized_volatility_60d",
        }
        assert all(len(record_ids) == 2 for record_ids in exposure["factor_record_ids"].values())

        proposal = calculate_rebalance_proposal(
            db,
            user_id=user.id,
            target_portfolio_id=target.id,
            account_id=account.id,
            account_ids=[account.id],
            min_trade_weight=Decimal("0"),
            expires_in_days=7,
        )
        assert proposal.input_snapshot["target_exposures"] == exposure


def test_target_portfolio_exposure_gates_fail_closed() -> None:
    with build_session() as db:
        user, portfolio, _account, first, second, _position = seed_rebalance_fixture(db)
        add_industry_classification(db, instrument=first, name="银行")
        budget = db.scalar(select(RiskBudget).where(RiskBudget.portfolio_id == portfolio.id))
        assert budget is not None
        budget.enforce_exposure_limits = True
        budget.max_industry_weight = Decimal("0.45")
        budget.max_currency_weight = Decimal("1")
        budget.industry_classification_scheme = "TUSHARE_INDUSTRY"

        with pytest.raises(TargetPortfolioValidationError, match="缺少截至"):
            create_balanced_target(db, user=user, portfolio=portfolio)

        add_industry_classification(db, instrument=second, name="信息技术")
        with pytest.raises(TargetPortfolioValidationError, match="信息技术.*超过"):
            create_balanced_target(db, user=user, portfolio=portfolio)

        budget.max_industry_weight = Decimal("0.60")
        budget.max_currency_weight = Decimal("0.80")
        with pytest.raises(TargetPortfolioValidationError, match="币种 CNY.*超过"):
            create_balanced_target(db, user=user, portfolio=portfolio)


def test_target_portfolio_rejects_invalid_weight_total() -> None:
    with build_session() as db:
        user, portfolio, _account, _first, _second, _position = seed_rebalance_fixture(db)

        with pytest.raises(TargetPortfolioValidationError, match="必须等于 1"):
            create_target_portfolio(
                db,
                user_id=user.id,
                portfolio_id=portfolio.id,
                name="错误目标",
                as_of=date(2026, 7, 18),
                source_type="manual",
                source_id=None,
                cash_target_weight=Decimal("0.20"),
                rationale=None,
                allocations=[
                    TargetAllocation(
                        market="CN",
                        symbol="600000.SS",
                        target_weight=Decimal("0.50"),
                    )
                ],
            )


def test_target_portfolio_enforces_investment_policy_position_limit() -> None:
    with build_session() as db:
        user, portfolio, _account, _first, _second, _position = seed_rebalance_fixture(db)
        policy = db.scalar(
            select(InvestmentPolicy).where(
                InvestmentPolicy.portfolio_id == portfolio.id,
                InvestmentPolicy.status == "active",
            )
        )
        assert policy is not None
        policy.max_position_weight = Decimal("0.30")
        db.flush()

        with pytest.raises(TargetPortfolioValidationError, match="单一证券上限"):
            create_balanced_target(db, user=user, portfolio=portfolio)


def test_target_portfolio_enforces_position_stress_budget() -> None:
    with build_session() as db:
        user, portfolio, _account, _first, _second, _position = seed_rebalance_fixture(db)
        budget = db.scalar(
            select(RiskBudget).where(
                RiskBudget.portfolio_id == portfolio.id,
                RiskBudget.status == "active",
            )
        )
        assert budget is not None
        budget.max_position_stress_contribution = Decimal("0.05")
        db.flush()

        with pytest.raises(TargetPortfolioValidationError, match="压力损失贡献"):
            create_balanced_target(db, user=user, portfolio=portfolio)


def test_rebalance_calculates_sell_buy_cash_and_turnover() -> None:
    with build_session() as db:
        user, portfolio, account, first, second, _position = seed_rebalance_fixture(db)
        target = create_balanced_target(db, user=user, portfolio=portfolio)

        proposal = calculate_rebalance_proposal(
            db,
            user_id=user.id,
            target_portfolio_id=target.id,
            account_id=account.id,
            min_trade_weight=Decimal("0.01"),
            expires_in_days=7,
        )

        legs = {leg.instrument_id: leg for leg in proposal.legs}
        assert proposal.status == "calculated"
        assert proposal.total_equity == Decimal("100000")
        assert proposal.gross_sell_amount == Decimal("10000")
        assert proposal.gross_buy_amount == Decimal("50000")
        assert proposal.estimated_turnover == Decimal("0.30")
        assert legs[first.id].side == "sell"
        assert legs[first.id].suggested_quantity == Decimal("100")
        assert legs[second.id].side == "buy"
        assert legs[second.id].suggested_quantity == Decimal("1000")

        replay = calculate_rebalance_proposal(
            db,
            user_id=user.id,
            target_portfolio_id=target.id,
            account_id=account.id,
            min_trade_weight=Decimal("0.01"),
            expires_in_days=7,
        )
        assert replay.id == proposal.id


def test_rebalance_allocates_portfolio_delta_across_selected_accounts() -> None:
    with build_session() as db:
        user, portfolio, account, first, second, position = seed_rebalance_fixture(db)
        account.name = "主账户"
        account.cash_balance = Decimal("50000")
        account.available_cash = Decimal("50000")
        position.quantity = Decimal("100")
        position.available_quantity = Decimal("100")
        position.market_value = Decimal("10000")
        secondary_account = Account(
            portfolio=portfolio,
            name="长期账户",
            account_type="simulated",
            currency="CNY",
            cash_balance=Decimal("50000"),
            available_cash=Decimal("50000"),
        )
        db.add(
            Position(
                portfolio=portfolio,
                account=secondary_account,
                instrument=first,
                market="CN",
                symbol=first.symbol,
                quantity=Decimal("100"),
                available_quantity=Decimal("100"),
                average_cost=Decimal("90"),
                last_price=Decimal("100"),
                market_value=Decimal("10000"),
            )
        )
        db.flush()
        policy = db.scalar(
            select(InvestmentPolicy).where(
                InvestmentPolicy.portfolio_id == portfolio.id,
                InvestmentPolicy.status == "active",
            )
        )
        assert policy is not None
        policy.max_position_weight = Decimal("0.90")
        target = create_target_portfolio(
            db,
            user_id=user.id,
            portfolio_id=portfolio.id,
            name="多账户目标",
            as_of=date(2026, 7, 18),
            source_type="manual",
            source_id=None,
            cash_target_weight=Decimal("0.10"),
            rationale="组合层形成目标差额，账户层负责资金与持仓路由。",
            allocations=[
                TargetAllocation(
                    market="CN",
                    symbol=second.symbol,
                    target_weight=Decimal("0.90"),
                )
            ],
        )

        proposal = calculate_rebalance_proposal(
            db,
            user_id=user.id,
            target_portfolio_id=target.id,
            account_id=account.id,
            account_ids=[account.id, secondary_account.id],
            min_trade_weight=Decimal("0.01"),
            expires_in_days=7,
        )

        assert proposal.status == "calculated"
        assert proposal.account_ids == sorted([account.id, secondary_account.id])
        assert proposal.total_equity == Decimal("120000")
        sell_legs = [leg for leg in proposal.legs if leg.instrument_id == first.id]
        buy_legs = [leg for leg in proposal.legs if leg.instrument_id == second.id]
        assert {leg.account_id for leg in sell_legs} == {
            account.id,
            secondary_account.id,
        }
        assert sum((leg.suggested_quantity for leg in sell_legs), Decimal("0")) == Decimal("200")
        assert {leg.account_id for leg in buy_legs} == {
            account.id,
            secondary_account.id,
        }
        assert sum((leg.suggested_quantity for leg in buy_legs), Decimal("0")) == Decimal("2100")
        frozen_reference_events = {
            "adjustment_factor_dataset": proposal.dataset_query_summary[
                "adjustment_factor_dataset"
            ],
            "corporate_action_dataset": proposal.dataset_query_summary["corporate_action_dataset"],
        }
        assert (
            proposal.dataset_query_summary["price_adjustment_policy"]
            == "raw_price_plus_corporate_action_ledger"
        )
        assert frozen_reference_events["adjustment_factor_dataset"]["usage_role"] == (
            "evidence_only_raw_trading_policy"
        )

        approve_rebalance_proposal(
            db,
            proposal=proposal,
            expected_review_version=0,
            note="确认多账户分配。",
        )
        convert_rebalance_to_order_plans(db, proposal=proposal)

        assert all(leg.order_plan is not None for leg in proposal.legs)
        assert all(
            leg.order_plan is not None and leg.order_plan.planned_account_id == leg.account_id
            for leg in proposal.legs
        )
        assert all(
            leg.order_plan is not None
            and {
                "adjustment_factor_dataset": leg.order_plan.dataset_query_summary[
                    "adjustment_factor_dataset"
                ],
                "corporate_action_dataset": leg.order_plan.dataset_query_summary[
                    "corporate_action_dataset"
                ],
            }
            == frozen_reference_events
            for leg in proposal.legs
        )


def test_rebalance_requires_formal_fx_evidence_for_mixed_account_currencies() -> None:
    with build_session() as db:
        user, portfolio, account, _first, _second, _position = seed_rebalance_fixture(db)
        usd_account = Account(
            portfolio=portfolio,
            name="美元账户",
            account_type="simulated",
            currency="USD",
            cash_balance=Decimal("10000"),
            available_cash=Decimal("10000"),
        )
        db.add(usd_account)
        db.flush()
        target = create_balanced_target(db, user=user, portfolio=portfolio)

        with pytest.raises(RebalanceValidationError, match="缺少可执行再平衡所需的正式 FX 证据"):
            calculate_rebalance_proposal(
                db,
                user_id=user.id,
                target_portfolio_id=target.id,
                account_id=account.id,
                account_ids=[account.id, usd_account.id],
                min_trade_weight=Decimal("0.01"),
                expires_in_days=7,
            )


def test_rebalance_builds_fx_requirement_and_recalculates_after_settlement() -> None:
    with build_session() as db:
        user, portfolio, cny_account, first, _second, _position = seed_rebalance_fixture(db)
        usd_account = Account(
            portfolio=portfolio,
            name="美元账户",
            account_type="simulated",
            currency="USD",
            cash_balance=Decimal("0"),
            available_cash=Decimal("0"),
        )
        us_market = Market(
            code="US",
            name="美国股票",
            currency="USD",
            timezone="America/New_York",
        )
        us_exchange = Exchange(
            market=us_market,
            code="NASDAQ",
            name="纳斯达克",
        )
        us_instrument = Instrument(
            market=us_market,
            exchange=us_exchange,
            symbol="QQQ",
            name="纳斯达克 100 ETF",
            instrument_type="etf",
            lot_size=1,
            tick_size="0.01",
            listing_status="listed",
        )
        provider = db.scalar(
            select(DataProviderRecord).where(DataProviderRecord.code == "test-provider")
        )
        policy = db.scalar(
            select(InvestmentPolicy).where(InvestmentPolicy.portfolio_id == portfolio.id)
        )
        assert provider is not None
        assert policy is not None
        policy.allowed_markets = ["CN", "US"]
        risk_budget = db.scalar(select(RiskBudget).where(RiskBudget.portfolio_id == portfolio.id))
        assert risk_budget is not None
        risk_budget.market_shocks = [
            {"market": "CN", "shock": "-0.20"},
            {"market": "US", "shock": "-0.25"},
        ]
        db.add_all(
            [
                usd_account,
                us_market,
                us_exchange,
                us_instrument,
                MarketCalendar(
                    market=us_market,
                    trade_date=date(2026, 7, 18),
                    is_open=True,
                ),
                DailyBarRecord(
                    provider=provider,
                    instrument=us_instrument,
                    market="US",
                    symbol=us_instrument.symbol,
                    trade_date=date(2026, 7, 18),
                    open=Decimal("100"),
                    high=Decimal("100"),
                    low=Decimal("100"),
                    close=Decimal("100"),
                    volume=100000,
                    amount=Decimal("10000000"),
                ),
                DataSourceSelection(
                    dataset="global_fx_rates",
                    market=None,
                    provider_code=provider.code,
                    priority=10,
                    is_enabled=True,
                    purpose="primary",
                    config={"max_age_days": 7},
                ),
                FxRateRecord(
                    provider=provider,
                    base_currency="CNY",
                    quote_currency="USD",
                    rate_date=date(2026, 7, 17),
                    rate=Decimal("0.1390000000"),
                    source_reference="前一日正式汇率",
                    source_hash="c" * 64,
                    known_at=datetime(2026, 7, 17, 18, tzinfo=CHINA_TZ),
                    ingested_at=datetime(2026, 7, 17, 18, tzinfo=CHINA_TZ),
                    created_at=datetime(2026, 7, 17, 18, tzinfo=CHINA_TZ),
                ),
                FxRateRecord(
                    provider=provider,
                    base_currency="CNY",
                    quote_currency="USD",
                    rate_date=date(2026, 7, 18),
                    rate=Decimal("0.1400000000"),
                    source_reference="目标日正式汇率",
                    source_hash="d" * 64,
                    known_at=datetime(2026, 7, 18, 18, tzinfo=CHINA_TZ),
                    ingested_at=datetime(2026, 7, 18, 18, tzinfo=CHINA_TZ),
                    created_at=datetime(2026, 7, 18, 18, tzinfo=CHINA_TZ),
                ),
            ]
        )
        db.flush()
        target = create_target_portfolio(
            db,
            user_id=user.id,
            portfolio_id=portfolio.id,
            name="中美双币种目标",
            as_of=date(2026, 7, 18),
            source_type="manual",
            source_id=None,
            cash_target_weight=Decimal("0.10"),
            rationale="保留人民币核心仓并配置美元 ETF。",
            allocations=[
                TargetAllocation(
                    market="CN",
                    symbol=first.symbol,
                    target_weight=Decimal("0.50"),
                ),
                TargetAllocation(
                    market="US",
                    symbol=us_instrument.symbol,
                    target_weight=Decimal("0.40"),
                ),
            ],
        )

        proposal = calculate_rebalance_proposal(
            db,
            user_id=user.id,
            target_portfolio_id=target.id,
            account_id=cny_account.id,
            account_ids=[cny_account.id, usd_account.id],
            min_trade_weight=Decimal("0.01"),
            expires_in_days=7,
        )

        assert proposal.status == "blocked"
        assert proposal.total_equity == Decimal("100000.0000")
        assert len(proposal.fx_requirements) == 1
        requirement = proposal.fx_requirements[0]
        assert requirement.source_account_id == cny_account.id
        assert requirement.destination_account_id == usd_account.id
        assert requirement.source_currency == "CNY"
        assert requirement.destination_currency == "USD"
        assert requirement.required_destination_amount == Decimal("5600.0000")
        us_leg = next(leg for leg in proposal.legs if leg.instrument_id == us_instrument.id)
        assert us_leg.account_id == usd_account.id
        assert us_leg.currency == "USD"
        assert us_leg.fx_rate == Decimal("7.1428571429")
        assert us_leg.suggested_quantity == Decimal("56")

        creation = create_rebalance_fx_conversion_plan(
            db,
            user_id=user.id,
            proposal=proposal,
            requirement_id=requirement.id,
            reason="为美元 ETF 目标仓位准备结算现金。",
            idempotency_key="rebalance-fx-plan-001",
        )
        plan = creation.plan
        assert plan.rebalance_proposal_id == proposal.id
        assert plan.rebalance_fx_requirement_id == requirement.id
        approve_fx_conversion_plan(
            db,
            user_id=user.id,
            portfolio_id=portfolio.id,
            plan_id=plan.id,
            expected_version=1,
            approval_reason="已核对目标仓位、汇率版本和保守成本。",
        )
        execute_fx_conversion_plan(
            db,
            user_id=user.id,
            portfolio_id=portfolio.id,
            plan_id=plan.id,
            expected_version=2,
            idempotency_key="rebalance-fx-execution-001",
        )
        assert requirement.status == "settled"
        assert usd_account.available_cash >= requirement.required_destination_amount

        refreshed = calculate_rebalance_proposal(
            db,
            user_id=user.id,
            target_portfolio_id=target.id,
            account_id=cny_account.id,
            account_ids=[cny_account.id, usd_account.id],
            min_trade_weight=Decimal("0.01"),
            expires_in_days=7,
        )

        assert refreshed.id != proposal.id
        assert refreshed.fx_requirements == []
        assert refreshed.status in {"calculated", "review"}


def test_rebalance_requires_target_risk_snapshot_and_freezes_liquidity_evidence() -> None:
    with build_session() as db:
        user, portfolio, account, first, second, _position = seed_rebalance_fixture(db)
        budget = db.scalar(select(RiskBudget).where(RiskBudget.portfolio_id == portfolio.id))
        provider = db.scalar(select(DataProviderRecord))
        assert budget is not None
        assert provider is not None
        budget.enforce_covariance_risk = True
        budget.max_annualized_volatility = Decimal("1")
        budget.max_daily_var_ratio = Decimal("1")
        budget.max_concentration_hhi = Decimal("1")
        budget.max_portfolio_stress_loss = Decimal("0.20")
        budget.enforce_liquidity = True
        budget.liquidity_lookback_days = 20
        budget.max_daily_participation = Decimal("0.10")
        budget.max_position_exit_days = Decimal("5")
        for offset in range(1, 20):
            trade_date = date(2026, 7, 18) - timedelta(days=offset)
            for instrument, price in (
                (first, Decimal("100")),
                (second, Decimal("50")),
            ):
                db.add(
                    DailyBarRecord(
                        provider=provider,
                        instrument=instrument,
                        market="CN",
                        symbol=instrument.symbol,
                        trade_date=trade_date,
                        open=price,
                        high=price,
                        low=price,
                        close=price,
                        volume=10000,
                        amount=price * Decimal("10000"),
                    )
                )
        db.flush()
        target = create_balanced_target(db, user=user, portfolio=portfolio)

        blocked = calculate_rebalance_proposal(
            db,
            user_id=user.id,
            target_portfolio_id=target.id,
            account_id=account.id,
            min_trade_weight=Decimal("0.01"),
            expires_in_days=7,
        )

        assert blocked.status == "blocked"
        assert blocked.blocking_reason is not None
        assert "目标版本绑定" in blocked.blocking_reason

        corporate_action_state = freeze_corporate_action_state(
            db,
            portfolio_id=portfolio.id,
            account_ids=[account.id],
            as_of=target.as_of,
            instrument_ids=[first.id, second.id],
        )
        snapshot = RiskSnapshot(
            user_id=user.id,
            portfolio_id=portfolio.id,
            target_portfolio_id=target.id,
            as_of=date(2026, 7, 18),
            window_start=date(2026, 1, 1),
            window_end=date(2026, 7, 18),
            lookback_days=120,
            minimum_observations=60,
            observation_count=120,
            model_version="test-ledoit-wolf-v1",
            status="ready",
            input_hash="a" * 64,
            total_equity=Decimal("100000"),
            annualized_volatility=Decimal("0.10"),
            daily_var_95=Decimal("1000"),
            daily_expected_shortfall_95=Decimal("1200"),
            concentration_hhi=Decimal("0.25"),
            holdings=[
                {"instrument_id": first.id, "quantity": "500"},
                {"instrument_id": second.id, "quantity": "0"},
            ],
            contributions=[],
            covariance={
                first.id: {first.id: 0.04, second.id: 0.01},
                second.id: {first.id: 0.01, second.id: 0.09},
            },
            correlation={},
            historical_tail_risk={
                "model_version": "fixed-weight-historical-simulation-95-v1",
                "current": {},
                "target": {
                    "model_version": "fixed-weight-historical-simulation-95-v1",
                    "observation_count": 120,
                    "tail_observation_count": 6,
                    "historical_var_95": 2000,
                    "historical_expected_shortfall_95": 2600,
                    "worst_daily_return": -0.05,
                    "worst_daily_loss": 5000,
                    "worst_date": "2026-04-07",
                    "maximum_drawdown": 0.12,
                    "maximum_drawdown_loss": 12000,
                    "drawdown_peak_date": "2026-02-10",
                    "drawdown_trough_date": "2026-04-08",
                },
            },
            forward_scenario_risk={
                "model_version": "student-t-and-block-bootstrap-forward-scenarios-v1",
                "current": {},
                "target": {
                    "model_version": ("student-t-and-block-bootstrap-forward-scenarios-v1"),
                    "horizon_days": 20,
                    "total_path_count": 20000,
                    "drift_assumption": "zero_daily_drift",
                    "return_semantics": "fixed_weights_daily_rebalanced",
                    "seed": 20260719,
                    "conservative": {
                        "var_95": 7000,
                        "expected_shortfall_95": 9000,
                        "var_99": 11000,
                        "expected_shortfall_99": 13000,
                        "var_95_ratio": 0.07,
                        "expected_shortfall_95_ratio": 0.09,
                        "var_99_ratio": 0.11,
                        "expected_shortfall_99_ratio": 0.13,
                        "probability_of_loss": 0.49,
                        "probability_of_loss_over_5_percent": 0.18,
                        "probability_of_loss_over_10_percent": 0.04,
                        "maximum_drawdown_95": 0.10,
                        "maximum_drawdown_99": 0.15,
                        "selected_engine_95": "moving_block_bootstrap",
                        "selected_engine_99": "student_t",
                    },
                },
            },
            findings=[],
            data_lineage={
                "account_ids": [account.id],
                "cash": "50000",
                "covered_instrument_ids": [first.id, second.id],
                "corporate_action_state": corporate_action_state,
            },
        )
        db.add(snapshot)
        db.flush()

        proposal = calculate_rebalance_proposal(
            db,
            user_id=user.id,
            target_portfolio_id=target.id,
            account_id=account.id,
            min_trade_weight=Decimal("0.01"),
            expires_in_days=7,
        )

        assert proposal.status == "calculated"
        risk_model = proposal.input_snapshot["risk_model"]
        assert isinstance(risk_model, dict)
        assert risk_model["risk_snapshot_id"] == snapshot.id
        assert risk_model["corporate_action_state_hash"] == corporate_action_state["state_hash"]
        assert proposal.input_snapshot["corporate_action_state"] == corporate_action_state
        target_risk = risk_model["target"]
        assert isinstance(target_risk, dict)
        assert target_risk["effective_daily_var_95"] == "2000"
        assert target_risk["var_gate_method"] == ("max_normal_and_historical_95")
        forward_scenarios = risk_model["target_forward_scenarios"]
        assert isinstance(forward_scenarios, dict)
        assert forward_scenarios["horizon_days"] == 20
        assert forward_scenarios["total_path_count"] == 20000
        assert forward_scenarios["conservative"] == {
            "var_95": 7000,
            "expected_shortfall_95": 9000,
            "var_99": 11000,
            "expected_shortfall_99": 13000,
            "var_95_ratio": 0.07,
            "expected_shortfall_95_ratio": 0.09,
            "var_99_ratio": 0.11,
            "expected_shortfall_99_ratio": 0.13,
            "probability_of_loss": 0.49,
            "probability_of_loss_over_5_percent": 0.18,
            "probability_of_loss_over_10_percent": 0.04,
            "maximum_drawdown_95": 0.10,
            "maximum_drawdown_99": 0.15,
            "selected_engine_95": "moving_block_bootstrap",
            "selected_engine_99": "student_t",
        }
        for leg in proposal.legs:
            liquidity = leg.execution_constraints["liquidity"]
            assert isinstance(liquidity, dict)
            assert liquidity["sample_count"] == 20
            assert Decimal(str(liquidity["position_exit_days"])) <= Decimal("1")

        budget.max_portfolio_stress_loss = Decimal("0.08")
        blocked_by_forward_es = calculate_rebalance_proposal(
            db,
            user_id=user.id,
            target_portfolio_id=target.id,
            account_id=account.id,
            min_trade_weight=Decimal("0.01"),
            expires_in_days=7,
        )

        assert blocked_by_forward_es.status == "blocked"
        assert blocked_by_forward_es.blocking_reason is not None
        assert "20 交易日前瞻情景 ES 95%" in blocked_by_forward_es.blocking_reason


def test_rebalance_requires_review_when_calendar_evidence_is_missing() -> None:
    with build_session() as db:
        user, portfolio, account, _first, _second, _position = seed_rebalance_fixture(db)
        calendar = db.scalar(select(MarketCalendar))
        assert calendar is not None
        db.delete(calendar)
        db.flush()
        target = create_balanced_target(db, user=user, portfolio=portfolio)

        proposal = calculate_rebalance_proposal(
            db,
            user_id=user.id,
            target_portfolio_id=target.id,
            account_id=account.id,
            min_trade_weight=Decimal("0.01"),
            expires_in_days=7,
        )

        assert proposal.status == "review"
        assert {leg.execution_constraints["calendar"]["status"] for leg in proposal.legs} == {
            "missing"
        }
        assert all(
            leg.reason is not None and "交易日历证据" in leg.reason
            for leg in proposal.legs
            if leg.suggested_quantity > 0
        )


def test_rebalance_flags_price_limit_execution_uncertainty() -> None:
    with build_session() as db:
        user, portfolio, account, first, _second, _position = seed_rebalance_fixture(db)
        current_bar = db.scalar(
            select(DailyBarRecord).where(
                DailyBarRecord.instrument_id == first.id,
                DailyBarRecord.trade_date == date(2026, 7, 18),
            )
        )
        assert current_bar is not None
        current_bar.open = Decimal("110")
        current_bar.high = Decimal("110")
        current_bar.low = Decimal("110")
        current_bar.close = Decimal("110")
        db.add_all(
            [
                DailyBarRecord(
                    provider=current_bar.provider,
                    instrument=first,
                    market="CN",
                    symbol=first.symbol,
                    trade_date=date(2026, 7, 17),
                    open=Decimal("100"),
                    high=Decimal("100"),
                    low=Decimal("100"),
                    close=Decimal("100"),
                    volume=10000,
                    amount=Decimal("1000000"),
                ),
                MarketRule(
                    market=first.market,
                    exchange=first.exchange,
                    rule_code="CN_A_PRICE_LIMIT",
                    effective_from=date(2026, 1, 1),
                    rules={"price_limit_pct": "0.10"},
                ),
            ]
        )
        db.flush()
        target = create_target_portfolio(
            db,
            user_id=user.id,
            portfolio_id=portfolio.id,
            name="涨停价验收目标",
            as_of=date(2026, 7, 18),
            source_type="manual",
            source_id=None,
            cash_target_weight=Decimal("0.10"),
            rationale="验证价格限制证据。",
            allocations=[
                TargetAllocation(
                    market="CN",
                    symbol="600000.SS",
                    target_weight=Decimal("0.70"),
                ),
                TargetAllocation(
                    market="CN",
                    symbol="600001.SS",
                    target_weight=Decimal("0.20"),
                ),
            ],
        )

        proposal = calculate_rebalance_proposal(
            db,
            user_id=user.id,
            target_portfolio_id=target.id,
            account_id=account.id,
            min_trade_weight=Decimal("0.01"),
            expires_in_days=7,
        )

        first_leg = next(leg for leg in proposal.legs if leg.instrument_id == first.id)
        assert proposal.status == "review"
        assert first_leg.side == "buy"
        assert first_leg.reason is not None
        assert "涨跌停边界" in first_leg.reason
        assert first_leg.execution_constraints["price_limit"]["at_upper_limit"] is True


def test_rebalance_costs_are_frozen_and_protect_cash_reserve() -> None:
    with build_session() as db:
        user, portfolio, account, first, second, _position = seed_rebalance_fixture(db)
        policy = db.scalar(
            select(InvestmentPolicy).where(
                InvestmentPolicy.portfolio_id == portfolio.id,
                InvestmentPolicy.status == "active",
            )
        )
        assert policy is not None
        policy.transaction_costs = [
            {
                "market": "CN",
                "commission_bps": "2.5",
                "min_commission": "5",
                "buy_tax_bps": "0.1",
                "sell_tax_bps": "5.1",
                "slippage_bps": "5",
            }
        ]
        target = create_balanced_target(db, user=user, portfolio=portfolio)

        proposal = calculate_rebalance_proposal(
            db,
            user_id=user.id,
            target_portfolio_id=target.id,
            account_id=account.id,
            min_trade_weight=Decimal("0.01"),
            expires_in_days=7,
        )

        legs = {leg.instrument_id: leg for leg in proposal.legs}
        assert proposal.status == "blocked"
        assert proposal.estimated_fee_amount == Decimal("23.1041")
        assert proposal.estimated_slippage_amount == Decimal("30.0000")
        assert proposal.estimated_net_cash_change == Decimal("-40053.1041")
        assert proposal.input_snapshot["investment_policy"]["transaction_costs"] == [
            {
                "market": "CN",
                "commission_bps": "2.5",
                "min_commission": "5",
                "buy_tax_bps": "0.1",
                "sell_tax_bps": "5.1",
                "slippage_bps": "5",
            }
        ]
        assert legs[first.id].estimated_execution_price == Decimal("99.9500")
        assert legs[first.id].estimated_fee == Decimal("10.0975")
        assert legs[first.id].estimated_slippage == Decimal("5.0000")
        assert legs[first.id].estimated_net_cash_effect == Decimal("9984.9025")
        assert legs[second.id].estimated_execution_price == Decimal("50.0250")
        assert legs[second.id].estimated_fee == Decimal("13.0066")
        assert legs[second.id].estimated_slippage == Decimal("25.0000")
        assert legs[second.id].estimated_net_cash_effect == Decimal("-50038.0066")
        assert proposal.blocking_reason is not None
        assert "含费用和滑点" in proposal.blocking_reason


def test_rebalance_blocks_cross_currency_without_formal_fx_evidence() -> None:
    with build_session() as db:
        user, portfolio, account, _first, _second, _position = seed_rebalance_fixture(db)
        target = create_balanced_target(db, user=user, portfolio=portfolio)
        account.currency = "USD"
        db.flush()

        with pytest.raises(RebalanceValidationError, match="缺少可执行再平衡所需的正式 FX 证据"):
            calculate_rebalance_proposal(
                db,
                user_id=user.id,
                target_portfolio_id=target.id,
                account_id=account.id,
                min_trade_weight=Decimal("0.01"),
                expires_in_days=7,
            )


def test_rebalance_blocks_turnover_above_investment_policy() -> None:
    with build_session() as db:
        user, portfolio, account, _first, _second, _position = seed_rebalance_fixture(db)
        policy = db.scalar(
            select(InvestmentPolicy).where(
                InvestmentPolicy.portfolio_id == portfolio.id,
                InvestmentPolicy.status == "active",
            )
        )
        assert policy is not None
        policy.max_turnover = Decimal("0.10")
        target = create_balanced_target(db, user=user, portfolio=portfolio)

        proposal = calculate_rebalance_proposal(
            db,
            user_id=user.id,
            target_portfolio_id=target.id,
            account_id=account.id,
            min_trade_weight=Decimal("0.01"),
            expires_in_days=7,
        )

        assert proposal.status == "blocked"
        assert proposal.investment_policy_id == policy.id
        assert proposal.blocking_reason is not None
        assert "投资政策上限" in proposal.blocking_reason
        assert {leg.status for leg in proposal.legs if leg.suggested_quantity > 0} == {"blocked"}


def test_rebalance_blocks_when_portfolio_has_open_order_plan() -> None:
    with build_session() as db:
        user, portfolio, account, first, _second, _position = seed_rebalance_fixture(db)
        target = create_balanced_target(db, user=user, portfolio=portfolio)
        db.add(
            OrderPlan(
                user_id=user.id,
                portfolio_id=portfolio.id,
                instrument_id=first.id,
                source_type="manual",
                source_id=None,
                market="CN",
                symbol=first.symbol,
                side="buy",
                order_type="limit",
                quantity=Decimal("100"),
                limit_price=Decimal("100"),
                estimated_amount=Decimal("10000"),
                status="draft",
                risk_status="PENDING",
            )
        )
        db.flush()

        proposal = calculate_rebalance_proposal(
            db,
            user_id=user.id,
            target_portfolio_id=target.id,
            account_id=account.id,
            min_trade_weight=Decimal("0.01"),
            expires_in_days=7,
        )

        assert proposal.status == "blocked"
        assert proposal.blocking_reason is not None
        assert "尚未形成可靠预占" in proposal.blocking_reason
        assert len(proposal.input_snapshot["active_order_plans"]) == 1


def test_rebalance_nets_submitted_buy_with_active_cash_reservation() -> None:
    from app.services.orders import submit_order_plan

    with build_session() as db:
        user, portfolio, account, first, _second, _position = seed_rebalance_fixture(db)
        target = create_target_portfolio(
            db,
            user_id=user.id,
            portfolio_id=portfolio.id,
            name="活动订单净额目标",
            as_of=date(2026, 7, 18),
            source_type="manual",
            source_id=None,
            cash_target_weight=Decimal("0.40"),
            rationale="将已经提交且完成预占的买单计入预计持仓。",
            allocations=[
                TargetAllocation(
                    market="CN",
                    symbol=first.symbol,
                    target_weight=Decimal("0.60"),
                )
            ],
        )
        plan = OrderPlan(
            user_id=user.id,
            portfolio_id=portfolio.id,
            instrument_id=first.id,
            source_type="manual",
            source_id=None,
            market="CN",
            symbol=first.symbol,
            side="buy",
            order_type="limit",
            quantity=Decimal("100"),
            limit_price=Decimal("100"),
            estimated_amount=Decimal("10000"),
            status="approved",
            risk_status="PASS",
        )
        db.add(plan)
        db.flush()
        order = submit_order_plan(
            db,
            order_plan=plan,
            account_id=account.id,
            idempotency_key="rebalance-reserved-buy",
        )

        proposal = calculate_rebalance_proposal(
            db,
            user_id=user.id,
            target_portfolio_id=target.id,
            account_id=account.id,
            min_trade_weight=Decimal("0.01"),
            expires_in_days=7,
        )

        leg = next(item for item in proposal.legs if item.instrument_id == first.id)
        netting = leg.execution_constraints["pending_order_netting"]
        assert proposal.status == "calculated"
        assert proposal.blocking_reason is None
        assert leg.current_quantity == Decimal("600.0000")
        assert leg.status == "skipped"
        assert netting["book_quantity"] == "500.0000"
        assert netting["pending_buy_quantity"] == "100.0000"
        assert netting["projected_quantity"] == "600.0000"
        assert proposal.input_snapshot["order_state"]["reservations"][0]["order_id"] == order.id
        assert account.available_cash == Decimal("40000.0000")


def test_rebalance_conversion_rechecks_new_open_order_plan() -> None:
    with build_session() as db:
        user, portfolio, account, first, _second, _position = seed_rebalance_fixture(db)
        target = create_balanced_target(db, user=user, portfolio=portfolio)
        proposal = calculate_rebalance_proposal(
            db,
            user_id=user.id,
            target_portfolio_id=target.id,
            account_id=account.id,
            min_trade_weight=Decimal("0.01"),
            expires_in_days=7,
        )
        approve_rebalance_proposal(
            db,
            proposal=proposal,
            expected_review_version=0,
            note="批准后等待转换。",
        )
        db.add(
            OrderPlan(
                user_id=user.id,
                portfolio_id=portfolio.id,
                instrument_id=first.id,
                source_type="manual",
                source_id=None,
                market="CN",
                symbol=first.symbol,
                side="buy",
                order_type="limit",
                quantity=Decimal("100"),
                limit_price=Decimal("100"),
                estimated_amount=Decimal("10000"),
                status="draft",
                risk_status="PENDING",
            )
        )
        db.flush()

        with pytest.raises(RebalanceValidationError, match="活动订单或资源预占"):
            convert_rebalance_to_order_plans(db, proposal=proposal)


def test_rebalance_approval_rejects_new_corporate_action_event() -> None:
    with build_session() as db:
        user, portfolio, account, first, _second, _position = seed_rebalance_fixture(db)
        target = create_balanced_target(db, user=user, portfolio=portfolio)
        proposal = calculate_rebalance_proposal(
            db,
            user_id=user.id,
            target_portfolio_id=target.id,
            account_id=account.id,
            min_trade_weight=Decimal("0.01"),
            expires_in_days=7,
        )
        assert proposal.input_snapshot["corporate_action_state"]["ledger_event_ids"] == []

        event = seed_applied_corporate_action_event(
            db,
            user=user,
            portfolio=portfolio,
            account=account,
            instrument=first,
        )

        with pytest.raises(RebalanceValidationError, match="公司行动权益"):
            approve_rebalance_proposal(
                db,
                proposal=proposal,
                expected_review_version=0,
                note="公司行动发生前形成的旧建议。",
            )
        assert event.id not in proposal.input_snapshot["corporate_action_state"]["ledger_event_ids"]


def test_new_target_version_supersedes_unconverted_proposal() -> None:
    with build_session() as db:
        user, portfolio, account, _first, _second, _position = seed_rebalance_fixture(db)
        first_target = create_balanced_target(db, user=user, portfolio=portfolio)
        proposal = calculate_rebalance_proposal(
            db,
            user_id=user.id,
            target_portfolio_id=first_target.id,
            account_id=account.id,
            min_trade_weight=Decimal("0.01"),
            expires_in_days=7,
        )

        second_target = create_balanced_target(db, user=user, portfolio=portfolio)

        assert first_target.status == "superseded"
        assert second_target.status == "active"
        assert proposal.status == "superseded"
        with pytest.raises(RebalanceValidationError, match="目标组合版本已失效"):
            approve_rebalance_proposal(
                db,
                proposal=proposal,
                expected_review_version=0,
                note=None,
            )


def test_new_policy_version_invalidates_active_target_and_proposal() -> None:
    with build_session() as db:
        user, portfolio, account, _first, _second, _position = seed_rebalance_fixture(db)
        target = create_balanced_target(db, user=user, portfolio=portfolio)
        proposal = calculate_rebalance_proposal(
            db,
            user_id=user.id,
            target_portfolio_id=target.id,
            account_id=account.id,
            min_trade_weight=Decimal("0.01"),
            expires_in_days=7,
        )

        new_policy = create_investment_policy(
            db,
            user_id=user.id,
            portfolio_id=portfolio.id,
            name="新版政策",
            effective_from=date(2026, 7, 18),
            allowed_markets=["CN"],
            min_cash_weight=Decimal("0.05"),
            max_cash_weight=Decimal("1"),
            max_position_weight=Decimal("0.80"),
            max_turnover=Decimal("1"),
            min_trade_weight=Decimal("0.01"),
            transaction_costs=[
                {
                    "market": "CN",
                    "commission_bps": "2.5",
                    "min_commission": "5",
                    "buy_tax_bps": "0.1",
                    "sell_tax_bps": "5.1",
                    "slippage_bps": "5",
                }
            ],
            rationale="更新组合治理边界。",
        )

        assert new_policy.version == 2
        assert target.status == "policy_outdated"
        assert proposal.status == "superseded"
        with pytest.raises(RebalanceValidationError, match="目标组合版本已失效"):
            calculate_rebalance_proposal(
                db,
                user_id=user.id,
                target_portfolio_id=target.id,
                account_id=account.id,
                min_trade_weight=Decimal("0.01"),
                expires_in_days=7,
            )


def test_new_risk_budget_invalidates_active_target_and_proposal() -> None:
    with build_session() as db:
        user, portfolio, account, _first, _second, _position = seed_rebalance_fixture(db)
        target = create_balanced_target(db, user=user, portfolio=portfolio)
        proposal = calculate_rebalance_proposal(
            db,
            user_id=user.id,
            target_portfolio_id=target.id,
            account_id=account.id,
            min_trade_weight=Decimal("0.01"),
            expires_in_days=7,
        )

        new_budget = create_risk_budget(
            db,
            user_id=user.id,
            portfolio_id=portfolio.id,
            name="新版风险预算",
            effective_from=date(2026, 7, 18),
            max_portfolio_stress_loss=Decimal("0.30"),
            max_position_stress_contribution=Decimal("0.20"),
            market_shocks=[{"market": "CN", "shock": "-0.20"}],
            rationale="更新压力损失边界。",
        )

        assert new_budget.version == 2
        assert target.status == "risk_outdated"
        assert proposal.status == "superseded"
        with pytest.raises(RebalanceValidationError, match="目标组合版本已失效"):
            calculate_rebalance_proposal(
                db,
                user_id=user.id,
                target_portfolio_id=target.id,
                account_id=account.id,
                min_trade_weight=Decimal("0.01"),
                expires_in_days=7,
            )


def test_expired_rebalance_proposal_can_be_recalculated_as_new_generation() -> None:
    with build_session() as db:
        user, portfolio, account, _first, _second, _position = seed_rebalance_fixture(db)
        target = create_balanced_target(db, user=user, portfolio=portfolio)
        first = calculate_rebalance_proposal(
            db,
            user_id=user.id,
            target_portfolio_id=target.id,
            account_id=account.id,
            min_trade_weight=Decimal("0.01"),
            expires_in_days=7,
        )
        first.expires_at = now_china() - timedelta(minutes=1)
        db.flush()

        second = calculate_rebalance_proposal(
            db,
            user_id=user.id,
            target_portfolio_id=target.id,
            account_id=account.id,
            min_trade_weight=Decimal("0.01"),
            expires_in_days=7,
        )

        assert first.status == "expired"
        assert second.id != first.id
        assert second.generation == 2


def test_rebalance_approval_converts_to_identity_bound_order_plans() -> None:
    with build_session() as db:
        user, portfolio, account, first, second, _position = seed_rebalance_fixture(db)
        target = create_balanced_target(db, user=user, portfolio=portfolio)
        proposal = calculate_rebalance_proposal(
            db,
            user_id=user.id,
            target_portfolio_id=target.id,
            account_id=account.id,
            min_trade_weight=Decimal("0.01"),
            expires_in_days=7,
        )

        approve_rebalance_proposal(
            db,
            proposal=proposal,
            expected_review_version=0,
            note="确认按目标权重执行。",
        )
        convert_rebalance_to_order_plans(db, proposal=proposal)

        plans = list(
            db.scalars(
                select(OrderPlan).where(
                    OrderPlan.source_type == "rebalance_proposal",
                    OrderPlan.source_id == proposal.id,
                )
            )
        )
        assert proposal.status == "converted"
        assert proposal.review_version == 1
        assert {plan.instrument_id for plan in plans} == {first.id, second.id}
        assert {plan.status for plan in plans} == {"draft"}
        legs_by_plan_id = {
            leg.order_plan_id: leg for leg in proposal.legs if leg.order_plan_id is not None
        }
        frozen_cost_profiles = transaction_cost_profile_by_market(
            proposal.input_snapshot["investment_policy"]["transaction_costs"]
        )
        for plan in plans:
            leg = legs_by_plan_id[plan.id]
            assert plan.cost_profile == frozen_cost_profiles.get(plan.market, {})
            assert plan.estimated_execution_price == leg.estimated_execution_price
            assert plan.estimated_fee == leg.estimated_fee
            assert plan.estimated_slippage == leg.estimated_slippage
            assert plan.estimated_net_cash_effect == leg.estimated_net_cash_effect
        audit_actions = set(
            db.scalars(select(AuditLog.action).where(AuditLog.entity_id == proposal.id))
        )
        assert audit_actions == {
            "rebalance.proposal_approve",
            "rebalance.proposal_convert",
        }
        assert {leg.order_plan_id for leg in proposal.legs} == {plan.id for plan in plans}


def test_rebalance_adjustment_preserves_recommendation_and_versions_changes() -> None:
    with build_session() as db:
        user, portfolio, account, _first, second, _position = seed_rebalance_fixture(db)
        target = create_balanced_target(db, user=user, portfolio=portfolio)
        proposal = calculate_rebalance_proposal(
            db,
            user_id=user.id,
            target_portfolio_id=target.id,
            account_id=account.id,
            min_trade_weight=Decimal("0.01"),
            expires_in_days=7,
        )
        buy_leg = next(leg for leg in proposal.legs if leg.instrument_id == second.id)

        adjusted = adjust_rebalance_proposal(
            db,
            proposal=proposal,
            expected_review_version=0,
            reason="降低单次建仓冲击，分两次执行。",
            quantity_updates=[(buy_leg.id, Decimal("800"))],
        )

        assert adjusted.status == "review"
        assert adjusted.review_version == 1
        assert buy_leg.recommended_quantity == Decimal("1000")
        assert buy_leg.suggested_quantity == Decimal("800")
        assert buy_leg.recommendation_status == "ready"
        assert buy_leg.status == "warning"
        assert "算法建议 1000" in (buy_leg.reason or "")
        assert adjusted.gross_buy_amount == Decimal("40000")
        assert adjusted.gross_sell_amount == Decimal("10000")
        assert adjusted.estimated_fee_amount == Decimal("0")
        assert adjusted.estimated_slippage_amount == Decimal("0")
        assert adjusted.estimated_net_cash_change == Decimal("-30000")
        assert adjusted.estimated_turnover == Decimal("0.25000000")
        assert len(adjusted.adjustments) == 1
        assert adjusted.adjustments[0].version == 1
        assert Decimal(str(adjusted.adjustments[0].changes[0]["before_quantity"])) == Decimal(
            "1000"
        )
        assert Decimal(str(adjusted.adjustments[0].changes[0]["after_quantity"])) == Decimal("800")

        restored = adjust_rebalance_proposal(
            db,
            proposal=proposal,
            expected_review_version=1,
            reason="流动性条件改善，恢复算法原始建议。",
            quantity_updates=[(buy_leg.id, Decimal("1000"))],
        )

        assert restored.status == "calculated"
        assert restored.review_version == 2
        assert buy_leg.status == "ready"
        assert buy_leg.reason is None
        assert len(restored.adjustments) == 2
        assert [item.version for item in restored.adjustments] == [1, 2]
        audit_count = db.scalar(
            select(func.count(AuditLog.id)).where(
                AuditLog.action == "rebalance.proposal_adjust",
                AuditLog.entity_id == proposal.id,
            )
        )
        assert audit_count == 2


def test_rebalance_adjustment_enforces_original_quantity_lot_and_cash_capacity() -> None:
    with build_session() as db:
        user, portfolio, account, _first, second, _position = seed_rebalance_fixture(db)
        target = create_balanced_target(db, user=user, portfolio=portfolio)
        proposal = calculate_rebalance_proposal(
            db,
            user_id=user.id,
            target_portfolio_id=target.id,
            account_id=account.id,
            min_trade_weight=Decimal("0.01"),
            expires_in_days=7,
        )
        buy_leg = next(leg for leg in proposal.legs if leg.instrument_id == second.id)
        sell_leg = next(leg for leg in proposal.legs if leg.side == "sell")

        with pytest.raises(RebalanceValidationError, match="只能下调"):
            adjust_rebalance_proposal(
                db,
                proposal=proposal,
                expected_review_version=0,
                reason="错误放大测试。",
                quantity_updates=[(buy_leg.id, Decimal("1100"))],
            )
        with pytest.raises(RebalanceValidationError, match="整数倍"):
            adjust_rebalance_proposal(
                db,
                proposal=proposal,
                expected_review_version=0,
                reason="错误手数测试。",
                quantity_updates=[(buy_leg.id, Decimal("850"))],
            )
        with pytest.raises(RebalanceValidationError, match="预计买入支出超过"):
            adjust_rebalance_proposal(
                db,
                proposal=proposal,
                expected_review_version=0,
                reason="错误跳过资金来源测试。",
                quantity_updates=[(sell_leg.id, Decimal("0"))],
            )


def test_rebalance_rejection_records_reason_version_and_audit() -> None:
    with build_session() as db:
        user, portfolio, account, _first, _second, _position = seed_rebalance_fixture(db)
        target = create_balanced_target(db, user=user, portfolio=portfolio)
        proposal = calculate_rebalance_proposal(
            db,
            user_id=user.id,
            target_portfolio_id=target.id,
            account_id=account.id,
            min_trade_weight=Decimal("0.01"),
            expires_in_days=7,
        )

        rejected = reject_rebalance_proposal(
            db,
            proposal=proposal,
            expected_review_version=0,
            reason="换手收益不足，暂不执行。",
        )

        assert rejected.status == "rejected"
        assert rejected.review_version == 1
        assert rejected.rejection_reason == "换手收益不足，暂不执行。"
        assert rejected.rejected_at is not None
        audit = db.scalar(
            select(AuditLog).where(
                AuditLog.action == "rebalance.proposal_reject",
                AuditLog.entity_id == proposal.id,
            )
        )
        assert audit is not None
        with pytest.raises(RebalanceValidationError, match="当前状态不允许批准"):
            approve_rebalance_proposal(
                db,
                proposal=proposal,
                expected_review_version=1,
                note=None,
            )


def test_rebalance_blocks_when_sellable_quantity_is_zero() -> None:
    with build_session() as db:
        user, portfolio, account, _first, _second, position = seed_rebalance_fixture(db)
        position.available_quantity = Decimal("0")
        target = create_target_portfolio(
            db,
            user_id=user.id,
            portfolio_id=portfolio.id,
            name="清仓目标",
            as_of=date(2026, 7, 18),
            source_type="manual",
            source_id=None,
            cash_target_weight=Decimal("0.50"),
            rationale=None,
            allocations=[
                TargetAllocation(
                    market="CN",
                    symbol="600001.SS",
                    target_weight=Decimal("0.50"),
                )
            ],
        )

        proposal = calculate_rebalance_proposal(
            db,
            user_id=user.id,
            target_portfolio_id=target.id,
            account_id=account.id,
            min_trade_weight=Decimal("0.01"),
            expires_in_days=7,
        )

        assert proposal.status == "blocked"
        sell_leg = next(leg for leg in proposal.legs if leg.side == "sell")
        assert sell_leg.status == "blocked"
        assert "没有可卖数量" in (sell_leg.reason or "")
        with pytest.raises(RebalanceValidationError, match="阻断项"):
            approve_rebalance_proposal(
                db,
                proposal=proposal,
                expected_review_version=0,
                note=None,
            )
