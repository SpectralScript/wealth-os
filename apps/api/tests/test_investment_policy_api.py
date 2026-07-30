from collections.abc import Generator
from contextlib import contextmanager

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models import AuditLog, Exchange, Instrument, Market


@contextmanager
def build_api_client() -> Generator[tuple[TestClient, sessionmaker[Session]], None, None]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    session_local = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )
    engine = engine.execution_options(schema_translate_map={"data_platform": None})
    Base.metadata.create_all(engine)

    def override_get_db() -> Generator[Session]:
        db = session_local()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        yield TestClient(app), session_local
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(engine)


def register(client: TestClient, email: str) -> dict:
    response = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "SecurePass123!",
            "display_name": "政策测试用户",
        },
    )
    assert response.status_code == 201
    return response.json()


def headers(tokens: dict) -> dict[str, str]:
    return {"Authorization": f"Bearer {tokens['access_token']}"}


def create_portfolio(client: TestClient, tokens: dict) -> str:
    response = client.post(
        "/api/v1/portfolios",
        headers=headers(tokens),
        json={
            "name": "政策组合",
            "account_name": "模拟账户",
            "base_currency": "CNY",
            "initial_cash": "100000",
        },
    )
    assert response.status_code == 201
    return response.json()["portfolio"]["id"]


def test_investment_policy_versions_supersede_and_are_audited() -> None:
    with build_api_client() as (client, session_local):
        owner = register(client, "policy-owner@example.com")
        viewer = register(client, "policy-viewer@example.com")
        portfolio_id = create_portfolio(client, owner)
        with session_local() as db:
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
            db.add_all([market, exchange, benchmark])
            db.commit()
            benchmark_id = benchmark.id

        response = client.post(
            "/api/v1/investment-policies",
            headers=headers(owner),
            json={
                "portfolio_id": portfolio_id,
                "name": "稳健政策",
                "effective_from": "2026-07-18",
                "allowed_markets": ["CN", "HK"],
                "min_cash_weight": "0.10",
                "max_cash_weight": "0.50",
                "max_position_weight": "0.20",
                "max_turnover": "0.15",
                "min_trade_weight": "0.02",
                "benchmark_market": "CN",
                "benchmark_symbol": "000300.SH",
                "transaction_costs": [
                    {
                        "market": "CN",
                        "commission_bps": "2.5",
                        "min_commission": "5",
                        "buy_tax_bps": "0.1",
                        "sell_tax_bps": "5.1",
                        "slippage_bps": "5",
                    },
                    {
                        "market": "HK",
                        "commission_bps": "3",
                        "min_commission": "0",
                        "buy_tax_bps": "10.027",
                        "sell_tax_bps": "10.027",
                        "slippage_bps": "8",
                    },
                ],
                "rationale": "降低集中度和换手。",
            },
        )

        assert response.status_code == 201
        payload = response.json()
        assert payload["version"] == 2
        assert payload["status"] == "active"
        assert payload["allowed_markets"] == ["CN", "HK"]
        assert payload["benchmark_instrument_id"] == benchmark_id
        assert payload["benchmark_market"] == "CN"
        assert payload["benchmark_symbol"] == "000300.SH"
        assert [item["market"] for item in payload["transaction_costs"]] == [
            "CN",
            "HK",
        ]

        owner_list = client.get(
            f"/api/v1/investment-policies?portfolio_id={portfolio_id}",
            headers=headers(owner),
        )
        viewer_list = client.get(
            "/api/v1/investment-policies",
            headers=headers(viewer),
        )
        assert [item["status"] for item in owner_list.json()] == [
            "active",
            "superseded",
        ]
        assert viewer_list.json() == []

        with session_local() as db:
            audit = db.scalar(
                select(AuditLog).where(
                    AuditLog.action == "investment_policy.create",
                    AuditLog.entity_id == payload["id"],
                )
            )
            assert audit is not None


def test_investment_policy_rejects_inverted_cash_range() -> None:
    with build_api_client() as (client, _session_local):
        owner = register(client, "policy-invalid@example.com")
        portfolio_id = create_portfolio(client, owner)

        response = client.post(
            "/api/v1/investment-policies",
            headers=headers(owner),
            json={
                "portfolio_id": portfolio_id,
                "name": "错误政策",
                "effective_from": "2026-07-18",
                "allowed_markets": ["CN"],
                "min_cash_weight": "0.60",
                "max_cash_weight": "0.20",
                "max_position_weight": "0.20",
                "max_turnover": "0.15",
                "min_trade_weight": "0.02",
                "transaction_costs": [
                    {
                        "market": "CN",
                        "commission_bps": "2.5",
                        "min_commission": "5",
                        "buy_tax_bps": "0",
                        "sell_tax_bps": "5",
                        "slippage_bps": "5",
                    }
                ],
            },
        )

        assert response.status_code == 400
        assert "最低现金权重不能高于最高现金权重" in response.json()["detail"]


def test_investment_policy_requires_complete_benchmark_identity() -> None:
    with build_api_client() as (client, _session_local):
        owner = register(client, "policy-benchmark-invalid@example.com")
        portfolio_id = create_portfolio(client, owner)

        response = client.post(
            "/api/v1/investment-policies",
            headers=headers(owner),
            json={
                "portfolio_id": portfolio_id,
                "name": "基准不完整政策",
                "effective_from": "2026-07-18",
                "allowed_markets": ["CN"],
                "min_cash_weight": "0.10",
                "max_cash_weight": "0.50",
                "max_position_weight": "0.20",
                "max_turnover": "0.15",
                "min_trade_weight": "0.02",
                "benchmark_market": "CN",
                "transaction_costs": [
                    {
                        "market": "CN",
                        "commission_bps": "2.5",
                        "min_commission": "5",
                        "buy_tax_bps": "0",
                        "sell_tax_bps": "5",
                        "slippage_bps": "5",
                    }
                ],
            },
        )

        assert response.status_code == 400
        assert response.json()["detail"] == "绩效基准必须同时填写市场和证券代码。"
