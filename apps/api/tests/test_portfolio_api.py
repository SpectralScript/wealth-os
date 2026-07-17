from collections.abc import Generator
from contextlib import contextmanager
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models import Account, Portfolio, Position, User


@contextmanager
def build_api_client() -> Generator[tuple[TestClient, sessionmaker[Session]], None, None]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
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
