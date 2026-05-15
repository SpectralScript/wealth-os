from collections.abc import Generator
from contextlib import contextmanager
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models import (
    DailyBarRecord,
    DataProviderRecord,
    Exchange,
    Instrument,
    Market,
    MarketCalendar,
    MarketRule,
    Signal,
    Strategy,
    StrategyRun,
    StrategyVersion,
)
from app.services.backtests import run_backtest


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


def seed_backtest_fixture(session_local: sessionmaker[Session], *, create_run: bool) -> str | None:
    with session_local() as db:
        market = Market(code="CN", name="A Share", currency="CNY", timezone="Asia/Shanghai")
        exchange = Exchange(code="SSE", market=market, name="Shanghai Stock Exchange")
        provider = DataProviderRecord(
            code="backtest-api-fixture",
            name="回测 API 测试数据",
            provider_type="fixture",
            config={},
            is_active=True,
        )
        strategy = Strategy(
            code="simple_momentum",
            name="简单动量",
            description="基于收盘价窗口涨跌幅生成信号。",
        )
        strategy_version = StrategyVersion(
            strategy=strategy,
            version="v1",
            parameters={"lookback": 3, "threshold": "0.03"},
            description="固定参数快照。",
        )
        db.add_all(
            [
                market,
                exchange,
                provider,
                strategy,
                Instrument(
                    market=market,
                    exchange=exchange,
                    symbol="600000.SS",
                    name="浦发银行",
                    instrument_type="stock",
                    lot_size=100,
                    tick_size="0.01",
                    listing_status="listed",
                ),
                MarketRule(
                    market=market,
                    exchange=exchange,
                    rule_code="CN_A_MAIN_PRICE_LIMIT",
                    effective_from=date(2026, 1, 1),
                    effective_to=None,
                    rules={"price_limit_pct": "0.10", "t_plus": 1},
                ),
            ]
        )
        for index, close in enumerate(["10.00", "10.20", "10.50", "10.60"]):
            trade_date = date(2026, 5, 11) + timedelta(days=index)
            close_price = Decimal(close)
            db.add(MarketCalendar(market=market, trade_date=trade_date, is_open=True))
            db.add(
                DailyBarRecord(
                    provider=provider,
                    market="CN",
                    symbol="600000.SS",
                    trade_date=trade_date,
                    open=close_price,
                    high=close_price,
                    low=close_price,
                    close=close_price,
                    volume=1000 + index,
                    amount=close_price * Decimal("1000"),
                )
            )
        db.flush()
        strategy_run = StrategyRun(
            strategy_version=strategy_version,
            run_type="manual",
            status="completed",
            universe={"market": "CN", "symbols": ["600000.SS"]},
            start_date=date(2026, 5, 11),
            end_date=date(2026, 5, 14),
            started_at=datetime(2026, 5, 14, 9, 0, tzinfo=UTC),
            finished_at=datetime(2026, 5, 14, 9, 1, tzinfo=UTC),
            message="fixture",
        )
        db.add(
            Signal(
                strategy_version=strategy_version,
                strategy_run=strategy_run,
                market="CN",
                symbol="600000.SS",
                signal_date=date(2026, 5, 11),
                signal_type="strategy_signal",
                direction="buy",
                confidence=Decimal("1.0000"),
                status="active",
                reason="fixture buy",
                expires_at=datetime(2026, 5, 16, 15, 0, tzinfo=UTC),
                details={},
            )
        )
        backtest_id = None
        if create_run:
            run = run_backtest(
                db,
                strategy_code="simple_momentum",
                version="v1",
                market="CN",
                symbols=["600000.SS"],
                start_date=date(2026, 5, 11),
                end_date=date(2026, 5, 14),
                initial_cash=Decimal("2000.00"),
                fee_model={"commission_bps": "2.5", "min_fee": "5.00"},
                slippage_model={"slippage_bps": "5.0"},
            )
            backtest_id = run.id
        db.commit()
        return backtest_id


def test_backtests_require_authentication() -> None:
    with build_api_client() as (client, _):
        response = client.get("/api/v1/backtests")

    assert response.status_code in {401, 403}


def test_post_backtest_creates_run_from_strategy_market_symbol_dates_and_cash() -> None:
    with build_api_client() as (client, session_local):
        seed_backtest_fixture(session_local, create_run=False)
        tokens = register_user(client, "backtest-create@example.com")

        response = client.post(
            "/api/v1/backtests",
            headers=auth_headers(tokens),
            json={
                "strategy_code": "simple_momentum",
                "version": "v1",
                "market": "CN",
                "symbols": ["600000.SS"],
                "start_date": "2026-05-11",
                "end_date": "2026-05-14",
                "initial_cash": "2000.00",
                "fee_model": {"commission_bps": "2.5", "min_fee": "5.00"},
                "slippage_model": {"slippage_bps": "5.0"},
            },
        )

    assert response.status_code == 201
    payload = response.json()
    assert payload["status"] == "completed"
    assert payload["strategy_code"] == "simple_momentum"
    assert payload["market"] == "CN"
    assert payload["universe"] == {"symbols": ["600000.SS"]}
    assert payload["report"]["metrics"]["trade_count"] == 1


def test_get_backtests_supports_strategy_status_limit_and_offset() -> None:
    with build_api_client() as (client, session_local):
        seed_backtest_fixture(session_local, create_run=True)
        tokens = register_user(client, "backtest-list@example.com")

        response = client.get(
            "/api/v1/backtests",
            headers=auth_headers(tokens),
            params={
                "strategy_code": "simple_momentum",
                "status": "completed",
                "limit": 10,
                "offset": 0,
            },
        )

    assert response.status_code == 200
    payload = response.json()
    assert len(payload) == 1
    assert payload[0]["strategy_code"] == "simple_momentum"
    assert payload[0]["status"] == "completed"
    assert payload[0]["report"]["metrics"]["trade_count"] == 1


def test_get_backtest_detail_returns_config_snapshot_and_report_summary() -> None:
    with build_api_client() as (client, session_local):
        backtest_id = seed_backtest_fixture(session_local, create_run=True)
        tokens = register_user(client, "backtest-detail@example.com")

        response = client.get(
            f"/api/v1/backtests/{backtest_id}",
            headers=auth_headers(tokens),
        )

    assert response.status_code == 200
    payload = response.json()
    assert payload["id"] == backtest_id
    assert payload["parameters"] == {"lookback": 3, "threshold": "0.03"}
    assert payload["fee_model"] == {"commission_bps": "2.5", "min_fee": "5.00"}
    assert payload["slippage_model"] == {"slippage_bps": "5.0"}
    assert payload["report"]["summary"]
    assert payload["report"]["metrics"]["final_equity"] == "2034.4900"


def test_get_backtest_equity_returns_equity_curve() -> None:
    with build_api_client() as (client, session_local):
        backtest_id = seed_backtest_fixture(session_local, create_run=True)
        tokens = register_user(client, "backtest-equity@example.com")

        response = client.get(
            f"/api/v1/backtests/{backtest_id}/equity",
            headers=auth_headers(tokens),
        )

    assert response.status_code == 200
    payload = response.json()
    assert len(payload) == 4
    assert payload[-1]["trade_date"] == "2026-05-14"
    assert payload[-1]["total_equity"] == "2034.4900"
    assert payload[-1]["positions"] == {
        "600000.SS": {
            "quantity": 100,
            "close": "10.6000",
            "market_value": "1060.0000",
        }
    }


def test_get_backtest_trades_returns_trade_details() -> None:
    with build_api_client() as (client, session_local):
        backtest_id = seed_backtest_fixture(session_local, create_run=True)
        tokens = register_user(client, "backtest-trades@example.com")

        response = client.get(
            f"/api/v1/backtests/{backtest_id}/trades",
            headers=auth_headers(tokens),
        )

    assert response.status_code == 200
    payload = response.json()
    assert len(payload) == 1
    assert payload[0]["side"] == "buy"
    assert payload[0]["symbol"] == "600000.SS"
    assert payload[0]["quantity"] == 100
    assert payload[0]["net_amount"] == "1025.5100"
