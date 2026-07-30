from datetime import date
from decimal import Decimal

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.models import Portfolio, RiskRule, User
from app.risk.base import PositionSnapshot, RiskRuleSnapshot, TradeIntent
from app.risk.engine import (
    check_cash_available,
    check_data_freshness,
    check_lot_size,
    check_single_position_limit,
    check_t_plus_sellable,
)
from app.services.risk import persist_risk_check_result


def build_session() -> Session:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    engine = engine.execution_options(schema_translate_map={"data_platform": None})
    Base.metadata.create_all(engine)
    session_local = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )
    return session_local()


def create_portfolio_and_rule(db: Session) -> tuple[Portfolio, RiskRule]:
    user = User(
        email="risk-owner@example.com",
        display_name="风控管理员",
        password_hash="hashed-password",
    )
    portfolio = Portfolio(
        user=user,
        name="风控组合",
        base_currency="CNY",
        status="active",
    )
    rule = RiskRule(
        portfolio=portfolio,
        rule_code="single_position_limit",
        name="单票仓位上限",
        severity="critical",
        status="active",
        parameters={"max_weight": "0.20"},
        effective_from=date(2026, 5, 15),
    )
    db.add_all([user, portfolio, rule])
    db.flush()
    return portfolio, rule


def test_single_position_limit_blocks_when_weight_exceeds_limit() -> None:
    result = check_single_position_limit(
        position=PositionSnapshot(
            market="CN",
            symbol="600000.SS",
            quantity=Decimal("1000"),
            available_quantity=Decimal("1000"),
            market_value=Decimal("25000.00"),
            industry="银行",
        ),
        total_equity=Decimal("100000.00"),
        rule=RiskRuleSnapshot(
            rule_code="single_position_limit",
            severity="critical",
            parameters={"max_weight": "0.20"},
        ),
    )

    assert result.status == "BLOCK"
    assert result.evidence["weight"] == "0.25000000"
    assert result.evidence["max_weight"] == "0.20"


def test_cash_check_blocks_when_required_cash_exceeds_available_cash() -> None:
    result = check_cash_available(
        intent=TradeIntent(
            market="CN",
            symbol="600000.SS",
            side="buy",
            quantity=1000,
            price=Decimal("12.00"),
            trade_date=date(2026, 5, 15),
        ),
        available_cash=Decimal("10000.00"),
        rule=RiskRuleSnapshot(rule_code="cash_check", severity="critical", parameters={}),
    )

    assert result.status == "BLOCK"
    assert result.evidence["required_cash"] == "12000.00"
    assert result.evidence["available_cash"] == "10000.00"


def test_t_plus_sellable_blocks_when_sell_quantity_exceeds_available_quantity() -> None:
    result = check_t_plus_sellable(
        intent=TradeIntent(
            market="CN",
            symbol="600000.SS",
            side="sell",
            quantity=900,
            price=Decimal("12.00"),
            trade_date=date(2026, 5, 15),
        ),
        position=PositionSnapshot(
            market="CN",
            symbol="600000.SS",
            quantity=Decimal("1000"),
            available_quantity=Decimal("800"),
            market_value=Decimal("12000.00"),
            industry="银行",
        ),
        rule=RiskRuleSnapshot(rule_code="t_plus_sellable", severity="critical", parameters={}),
    )

    assert result.status == "BLOCK"
    assert result.evidence["sell_quantity"] == 900
    assert result.evidence["available_quantity"] == "800"


def test_lot_size_check_blocks_when_quantity_is_not_multiple_of_lot_size() -> None:
    result = check_lot_size(
        intent=TradeIntent(
            market="CN",
            symbol="600000.SS",
            side="buy",
            quantity=150,
            price=Decimal("12.00"),
            trade_date=date(2026, 5, 15),
        ),
        lot_size=100,
        rule=RiskRuleSnapshot(rule_code="lot_size", severity="critical", parameters={}),
    )

    assert result.status == "BLOCK"
    assert result.evidence["quantity"] == 150
    assert result.evidence["lot_size"] == 100


def test_data_freshness_warns_when_latest_bar_is_stale() -> None:
    result = check_data_freshness(
        market="CN",
        symbol="600000.SS",
        latest_trade_date=date(2026, 5, 13),
        required_date=date(2026, 5, 15),
        rule=RiskRuleSnapshot(
            rule_code="data_freshness",
            severity="warning",
            parameters={"stale_status": "WARN"},
        ),
    )

    assert result.status == "WARN"
    assert result.evidence["latest_trade_date"] == "2026-05-13"
    assert result.evidence["required_date"] == "2026-05-15"


def test_persist_risk_check_result_saves_evidence() -> None:
    with build_session() as db:
        portfolio, rule = create_portfolio_and_rule(db)
        check = check_single_position_limit(
            position=PositionSnapshot(
                market="CN",
                symbol="600000.SS",
                quantity=Decimal("1000"),
                available_quantity=Decimal("1000"),
                market_value=Decimal("25000.00"),
                industry="银行",
            ),
            total_equity=Decimal("100000.00"),
            rule=RiskRuleSnapshot(
                rule_code="single_position_limit",
                severity="critical",
                parameters={"max_weight": "0.20"},
            ),
        )

        saved = persist_risk_check_result(db, portfolio=portfolio, check=check, risk_rule=rule)

        assert saved.status == "BLOCK"
        assert saved.evidence["weight"] == "0.25000000"
        assert saved.risk_rule_id == rule.id
