from collections.abc import Generator
from contextlib import contextmanager
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.time import now_china
from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models import (
    Account,
    Exchange,
    Instrument,
    InvestmentPolicy,
    Market,
    Portfolio,
    Position,
    PositionLot,
    RiskRule,
    User,
)


@contextmanager
def build_api_client() -> Generator[tuple[TestClient, sessionmaker[Session]], None, None]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    engine = engine.execution_options(schema_translate_map={"data_platform": None})
    Base.metadata.create_all(engine)
    testing_session_local = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )

    def override_get_db() -> Generator[Session]:
        db = testing_session_local()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        yield TestClient(app), testing_session_local
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(engine)


def register_user(client: TestClient, email: str) -> dict:
    response = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "SecurePass123!",
            "display_name": "长期投资者",
        },
    )
    assert response.status_code == 201
    return response.json()


def auth_headers(tokens: dict) -> dict[str, str]:
    return {"Authorization": f"Bearer {tokens['access_token']}"}


def seed_portfolio_fixture(session_local: sessionmaker[Session], user_email: str) -> str:
    with session_local() as db:
        user = db.scalar(select(User).where(User.email == user_email))
        assert user is not None
        portfolio = Portfolio(
            user=user,
            name="长期组合",
            description="M8 API 测试组合。",
            base_currency="CNY",
            status="active",
        )
        account = Account(
            portfolio=portfolio,
            name="模拟现金账户",
            account_type="simulated",
            currency="CNY",
            cash_balance=Decimal("80000.00"),
            available_cash=Decimal("75000.00"),
        )
        db.add_all(
            [
                portfolio,
                account,
                Position(
                    portfolio=portfolio,
                    account=account,
                    market="CN",
                    symbol="600000.SS",
                    quantity=Decimal("1000"),
                    available_quantity=Decimal("800"),
                    average_cost=Decimal("10.0000"),
                    last_price=Decimal("12.0000"),
                    market_value=Decimal("12000.00"),
                    industry="银行",
                ),
                Position(
                    portfolio=portfolio,
                    account=account,
                    market="CN",
                    symbol="000001.SZ",
                    quantity=Decimal("500"),
                    available_quantity=Decimal("500"),
                    average_cost=Decimal("15.0000"),
                    last_price=Decimal("16.0000"),
                    market_value=Decimal("8000.00"),
                    industry="科技",
                ),
            ]
        )
        db.commit()
        return portfolio.id


def test_portfolios_require_authentication() -> None:
    with build_api_client() as (client, _):
        response = client.get("/api/v1/portfolios")

    assert response.status_code in {401, 403}


def test_get_portfolios_returns_current_user_portfolios() -> None:
    with build_api_client() as (client, session_local):
        tokens = register_user(client, "portfolio-list@example.com")
        seed_portfolio_fixture(session_local, "portfolio-list@example.com")

        response = client.get("/api/v1/portfolios", headers=auth_headers(tokens))

    assert response.status_code == 200
    payload = response.json()
    assert len(payload) == 1
    assert payload[0]["name"] == "长期组合"
    assert payload[0]["base_currency"] == "CNY"
    assert payload[0]["status"] == "active"


def test_create_portfolio_initializes_simulated_account() -> None:
    with build_api_client() as (client, session_local):
        tokens = register_user(client, "portfolio-create@example.com")

        response = client.post(
            "/api/v1/portfolios",
            headers=auth_headers(tokens),
            json={
                "name": "长期模拟组合",
                "description": "用于验证研究到复盘闭环。",
                "account_name": "模拟资金账户",
                "base_currency": "CNY",
                "initial_cash": "200000",
            },
        )

        assert response.status_code == 201
        payload = response.json()
        assert payload["portfolio"]["name"] == "长期模拟组合"
        assert payload["account"]["account_type"] == "simulated"
        assert payload["account"]["cash_balance"] == "200000.0000"
        assert payload["account"]["available_cash"] == "200000.0000"

        with session_local() as db:
            portfolio = db.scalar(select(Portfolio).where(Portfolio.name == "长期模拟组合"))
            assert portfolio is not None
            account = db.scalar(select(Account).where(Account.portfolio_id == portfolio.id))
            assert account is not None
            assert account.currency == "CNY"
            cash_rule = db.scalar(
                select(RiskRule).where(
                    RiskRule.portfolio_id == portfolio.id,
                    RiskRule.rule_code == "cash_check",
                )
            )
            assert cash_rule is not None
            assert cash_rule.status == "active"
            assert cash_rule.severity == "critical"
            policy = db.scalar(
                select(InvestmentPolicy).where(
                    InvestmentPolicy.portfolio_id == portfolio.id,
                    InvestmentPolicy.status == "active",
                )
            )
            assert policy is not None
            assert policy.min_cash_weight == Decimal("0.05")
            assert policy.max_position_weight == Decimal("0.35")


def test_create_portfolio_rejects_duplicate_name() -> None:
    with build_api_client() as (client, _):
        tokens = register_user(client, "portfolio-duplicate@example.com")
        payload = {"name": "重复组合", "initial_cash": "100000"}

        first_response = client.post(
            "/api/v1/portfolios",
            headers=auth_headers(tokens),
            json=payload,
        )
        duplicate_response = client.post(
            "/api/v1/portfolios",
            headers=auth_headers(tokens),
            json=payload,
        )

    assert first_response.status_code == 201
    assert duplicate_response.status_code == 409
    assert duplicate_response.json()["detail"] == "该投资组合名称已存在。"


def test_create_foreign_currency_account_requires_target_fx_release() -> None:
    with build_api_client() as (client, session_local):
        tokens = register_user(client, "portfolio-fx-account@example.com")
        headers = auth_headers(tokens)
        setup = client.post(
            "/api/v1/portfolios",
            headers=headers,
            json={"name": "多币种组合", "initial_cash": "100000"},
        )
        assert setup.status_code == 201
        portfolio_id = setup.json()["portfolio"]["id"]
        account_payload = {
            "name": "美元模拟账户",
            "currency": "USD",
            "initial_cash": "1000",
        }

        missing_fx = client.post(
            f"/api/v1/portfolios/{portfolio_id}/accounts",
            headers=headers,
            json=account_payload,
        )
        assert missing_fx.status_code == 400
        assert "active SourceSelectionPolicy" in missing_fx.json()["detail"]

        old_fx_route = client.post(
            "/api/v1/market-data/fx-rates",
            headers=headers,
            json={},
        )
        assert old_fx_route.status_code == 404


def test_get_portfolio_summary_returns_cash_market_value_and_exposure() -> None:
    with build_api_client() as (client, session_local):
        tokens = register_user(client, "portfolio-summary@example.com")
        portfolio_id = seed_portfolio_fixture(session_local, "portfolio-summary@example.com")

        response = client.get(
            f"/api/v1/portfolios/{portfolio_id}/summary",
            headers=auth_headers(tokens),
        )

    assert response.status_code == 200
    payload = response.json()
    assert payload["cash_balance"] == "80000.0000"
    assert payload["available_cash"] == "75000.0000"
    assert payload["market_value"] == "20000.0000"
    assert payload["total_equity"] == "100000.0000"
    assert payload["position_count"] == 2
    assert payload["market_exposure"] == {"CN": "0.20000000"}
    assert payload["industry_exposure"] == {"科技": "0.08000000", "银行": "0.12000000"}


def test_get_portfolio_positions_returns_positions() -> None:
    with build_api_client() as (client, session_local):
        tokens = register_user(client, "portfolio-positions@example.com")
        portfolio_id = seed_portfolio_fixture(session_local, "portfolio-positions@example.com")

        response = client.get(
            f"/api/v1/portfolios/{portfolio_id}/positions",
            headers=auth_headers(tokens),
        )

    assert response.status_code == 200
    payload = response.json()
    assert [item["symbol"] for item in payload] == ["000001.SZ", "600000.SS"]
    assert payload[1]["available_quantity"] == "800.0000"
    assert payload[1]["industry"] == "银行"


def test_get_portfolio_position_lots_returns_cost_basis_and_ownership() -> None:
    with build_api_client() as (client, session_local):
        tokens = register_user(client, "portfolio-lots@example.com")
        portfolio_id = seed_portfolio_fixture(session_local, "portfolio-lots@example.com")

        with session_local() as db:
            portfolio = db.get(Portfolio, portfolio_id)
            assert portfolio is not None
            account = db.scalar(select(Account).where(Account.portfolio_id == portfolio_id))
            assert account is not None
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
                symbol="510300.SH",
                name="沪深300ETF",
                instrument_type="etf",
                lot_size=1,
                tick_size="0.01",
                listing_status="listed",
            )
            lot = PositionLot(
                portfolio=portfolio,
                account=account,
                instrument=instrument,
                source_type="manual",
                source_id="manual-plan-1",
                strategy_code=None,
                strategy_version=None,
                opened_at=now_china(),
                original_quantity=Decimal("100"),
                remaining_quantity=Decimal("80"),
                unit_cost=Decimal("4.0251"),
                original_cost_basis=Decimal("402.5100"),
                remaining_cost_basis=Decimal("322.0080"),
                currency="CNY",
                status="open",
                provenance={"model_version": "position-lot-fifo-v1"},
            )
            db.add_all([market, exchange, instrument, lot])
            db.commit()
            instrument_id = instrument.id

        response = client.get(
            f"/api/v1/portfolios/{portfolio_id}/position-lots",
            params={"instrument_id": instrument_id},
            headers=auth_headers(tokens),
        )

    assert response.status_code == 200
    payload = response.json()
    assert len(payload) == 1
    assert payload[0]["instrument_id"] == instrument_id
    assert payload[0]["source_type"] == "manual"
    assert payload[0]["remaining_quantity"] == "80.0000"
    assert payload[0]["unit_cost"] == "4.02510000"
    assert payload[0]["remaining_cost_basis"] == "322.0080"
    assert payload[0]["provenance"]["model_version"] == "position-lot-fifo-v1"
