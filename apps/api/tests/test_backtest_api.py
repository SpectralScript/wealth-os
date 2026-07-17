from collections.abc import Generator
from contextlib import contextmanager
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models import (
    DailyBarRecord,
    DataItemRecord,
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


def test_post_python_backtest_runs_joinquant_style_code_against_daily_bar_data() -> None:
    with build_api_client() as (client, session_local):
        seed_backtest_fixture(session_local, create_run=False)
        tokens = register_user(client, "python-backtest@example.com")

        response = client.post(
            "/api/v1/backtests/python",
            headers=auth_headers(tokens),
            json={
                "name": "Python 动量验证",
                "code": "\n".join(
                    [
                        "from wealthquant import history, order_target_percent, record",
                        "",
                        "def handle_data(context, data):",
                        "    closes = history('600000.SS', 2, 'close')",
                        "    record(history_count=len(closes))",
                        "    if len(closes) == 2 and closes[-1] > closes[0]:",
                        "        order_target_percent('600000.SS', 1.0)",
                    ]
                ),
                "market": "CN",
                "symbols": ["600000.SS"],
                "start_date": "2026-05-11",
                "end_date": "2026-05-14",
                "initial_cash": "2000.00",
                "data_items": ["cn_a_daily_bars"],
            },
        )

    assert response.status_code == 201
    payload = response.json()
    assert payload["status"] == "completed"
    assert payload["engine"] == "python_research_v1"
    assert payload["data_items"] == ["cn_a_daily_bars"]
    assert payload["metrics"]["trade_count"] >= 1
    assert payload["trades"][0]["symbol"] == "600000.SS"
    assert payload["records"][-1]["values"]["history_count"] == 2


def test_post_python_backtest_reports_data_dependency_health() -> None:
    with build_api_client() as (client, session_local):
        seed_backtest_fixture(session_local, create_run=False)
        tokens = register_user(client, "python-backtest-data-dependencies@example.com")

        response = client.post(
            "/api/v1/backtests/python",
            headers=auth_headers(tokens),
            json={
                "name": "Python 数据依赖核验",
                "code": "\n".join(
                    [
                        "from wealthquant import history, record",
                        "",
                        "def handle_data(context, data):",
                        "    record(history_count=len(history('600000.SS', 2, 'close')))",
                    ]
                ),
                "market": "CN",
                "symbols": ["600000.SS"],
                "start_date": "2026-05-11",
                "end_date": "2026-05-14",
                "initial_cash": "2000.00",
                "data_items": ["cn_a_daily_bars", "custom_llm_alpha"],
            },
        )

    assert response.status_code == 201
    payload = response.json()
    dependencies = {
        item["data_item_code"]: item for item in payload["data_dependencies"]
    }
    assert dependencies["cn_a_daily_bars"]["status"] == "ready"
    assert dependencies["cn_a_daily_bars"]["record_count"] == 4
    assert dependencies["cn_a_daily_bars"]["latest_observed_at"] == "2026-05-14"
    assert dependencies["cn_a_daily_bars"]["coverage"]["by_symbol"] == {"600000.SS": 4}
    assert dependencies["custom_llm_alpha"]["status"] == "missing"
    assert dependencies["custom_llm_alpha"]["record_count"] == 0
    assert dependencies["custom_llm_alpha"]["coverage"]["missing_symbols"] == ["600000.SS"]
    assert "请先同步或导入 custom_llm_alpha" in dependencies["custom_llm_alpha"]["message"]


def test_post_python_backtest_uses_tushare_cn_a_sh_daily_bars_for_cn_ss_symbol() -> None:
    with build_api_client() as (client, session_local):
        seed_backtest_fixture(session_local, create_run=False)
        with session_local() as db:
            for row in db.scalars(select(DailyBarRecord)).all():
                row.market = "CN_A"
                row.symbol = "600000.SH"
            db.commit()
        tokens = register_user(client, "python-backtest-symbol-alias@example.com")

        response = client.post(
            "/api/v1/backtests/python",
            headers=auth_headers(tokens),
            json={
                "name": "Python 行情代码口径兼容",
                "code": "\n".join(
                    [
                        "from wealthquant import history, record",
                        "",
                        "def handle_data(context, data):",
                        "    record(history_count=len(history('600000.SS', 2, 'close')))",
                    ]
                ),
                "market": "CN",
                "symbols": ["600000.SS"],
                "start_date": "2026-05-11",
                "end_date": "2026-05-14",
                "initial_cash": "2000.00",
                "data_items": ["cn_a_daily_bars"],
            },
        )

    assert response.status_code == 201
    payload = response.json()
    dependency = payload["data_dependencies"][0]
    assert dependency["status"] == "ready"
    assert dependency["record_count"] == 4
    assert dependency["coverage"]["by_symbol"] == {"600000.SS": 4}
    assert payload["records"][-1]["values"]["history_count"] == 2


def test_post_python_backtest_reports_missing_dependency_when_data_item_table_is_absent() -> None:
    with build_api_client() as (client, session_local):
        seed_backtest_fixture(session_local, create_run=False)
        with session_local() as db:
            DataItemRecord.__table__.drop(bind=db.get_bind())
        tokens = register_user(client, "python-backtest-missing-data-item-table@example.com")

        response = client.post(
            "/api/v1/backtests/python",
            headers=auth_headers(tokens),
            json={
                "name": "Python 数据表缺失核验",
                "code": "\n".join(
                    [
                        "from wealthquant import history, record",
                        "",
                        "def handle_data(context, data):",
                        "    record(history_count=len(history('600000.SS', 2, 'close')))",
                    ]
                ),
                "market": "CN",
                "symbols": ["600000.SS"],
                "start_date": "2026-05-11",
                "end_date": "2026-05-14",
                "initial_cash": "2000.00",
                "data_items": ["cn_a_daily_bars", "llm_announcement_factors"],
            },
        )

    assert response.status_code == 201
    dependencies = {
        item["data_item_code"]: item for item in response.json()["data_dependencies"]
    }
    assert dependencies["llm_announcement_factors"]["status"] == "missing"
    assert dependencies["llm_announcement_factors"]["record_count"] == 0
    assert "数据项记录表尚未初始化" in dependencies["llm_announcement_factors"]["message"]


def test_post_python_backtest_uses_llm_factor_default_when_data_item_table_is_absent() -> None:
    with build_api_client() as (client, session_local):
        seed_backtest_fixture(session_local, create_run=False)
        with session_local() as db:
            DataItemRecord.__table__.drop(bind=db.get_bind())
        tokens = register_user(client, "python-backtest-missing-llm-factor-table@example.com")

        response = client.post(
            "/api/v1/backtests/python",
            headers=auth_headers(tokens),
            json={
                "name": "Python LLM 因子默认值核验",
                "code": "\n".join(
                    [
                        "from wealthquant import llm_factor, record",
                        "",
                        "def handle_data(context, data):",
                        "    score = llm_factor('600000.SS', 'sentiment_score', default=0)",
                        "    record(llm_score=score)",
                    ]
                ),
                "market": "CN",
                "symbols": ["600000.SS"],
                "start_date": "2026-05-11",
                "end_date": "2026-05-14",
                "initial_cash": "2000.00",
                "data_items": ["cn_a_daily_bars", "llm_announcement_factors"],
            },
        )

    assert response.status_code == 201
    payload = response.json()
    assert payload["records"][-1]["values"]["llm_score"] == 0
    dependencies = {
        item["data_item_code"]: item for item in payload["data_dependencies"]
    }
    assert dependencies["llm_announcement_factors"]["status"] == "missing"


def test_post_python_backtest_can_read_generic_data_item_records_as_llm_factors() -> None:
    with build_api_client() as (client, session_local):
        seed_backtest_fixture(session_local, create_run=False)
        with session_local() as db:
            db.add(
                DataItemRecord(
                    data_item_code="llm_announcement_factors",
                    provider_code="llm-factor-fixture",
                    record_key={
                        "market": "CN",
                        "symbol": "600000.SS",
                        "as_of_date": "2026-05-12",
                    },
                    key_hash="llm-factor-600000-20260512",
                    values={
                        "sentiment_score": 0.91,
                        "risk_score": 0.12,
                        "summary": "公告语义偏积极。",
                    },
                    lineage={"model": "fixture-llm"},
                    source_hash="llm-factor-source-hash",
                    observed_at=datetime(2026, 5, 12, 10, 0, tzinfo=UTC),
                )
            )
            db.commit()
        tokens = register_user(client, "python-backtest-llm-factor@example.com")

        response = client.post(
            "/api/v1/backtests/python",
            headers=auth_headers(tokens),
            json={
                "name": "LLM 因子动量验证",
                "code": "\n".join(
                    [
                        "from wealthquant import data_items, order_target_percent, record",
                        "",
                        "def handle_data(context, data):",
                        "    rows = data_items(",
                        "        'llm_announcement_factors',",
                        "        symbol='600000.SS',",
                        "        count=1,",
                        "    )",
                        "    if not rows:",
                        "        return",
                        "    score = rows[-1]['sentiment_score']",
                        "    record(llm_score=score, factor_symbol=rows[-1]['symbol'])",
                        "    if score > 0.8:",
                        "        order_target_percent(",
                        "            '600000.SS', 1.0, reason='llm_factor_positive'",
                        "        )",
                    ]
                ),
                "market": "CN",
                "symbols": ["600000.SS"],
                "start_date": "2026-05-11",
                "end_date": "2026-05-14",
                "initial_cash": "2000.00",
                "data_items": ["cn_a_daily_bars", "llm_announcement_factors"],
            },
        )

    assert response.status_code == 201
    payload = response.json()
    assert payload["data_items"] == ["cn_a_daily_bars", "llm_announcement_factors"]
    assert payload["metrics"]["trade_count"] >= 1
    assert payload["trades"][0]["reason"] == "llm_factor_positive"
    assert payload["records"][-1]["values"] == {
        "factor_symbol": "600000.SS",
        "llm_score": 0.91,
    }


def test_post_python_backtest_reads_llm_factor_with_strategy_helper() -> None:
    with build_api_client() as (client, session_local):
        seed_backtest_fixture(session_local, create_run=False)
        with session_local() as db:
            db.add(
                DataItemRecord(
                    data_item_code="llm_announcement_factors",
                    provider_code="llm-factor-fixture",
                    record_key={
                        "market": "CN",
                        "symbol": "600000.SS",
                        "as_of_date": "2026-05-12",
                    },
                    key_hash="llm-factor-helper-600000-20260512",
                    values={
                        "sentiment_score": 0.86,
                        "risk_score": 0.18,
                        "event_strength": 0.74,
                    },
                    lineage={"model": "fixture-llm"},
                    source_hash="llm-factor-helper-source-hash",
                    observed_at=datetime(2026, 5, 12, 10, 0, tzinfo=UTC),
                )
            )
            db.commit()
        tokens = register_user(client, "python-backtest-llm-factor-helper@example.com")

        response = client.post(
            "/api/v1/backtests/python",
            headers=auth_headers(tokens),
            json={
                "name": "LLM 因子快捷接口验证",
                "code": "\n".join(
                    [
                        "from wealthquant import llm_factor, order_target_percent, record",
                        "",
                        "def handle_data(context, data):",
                        "    sentiment = llm_factor(",
                        "        '600000.SS', 'sentiment_score', default=0",
                        "    )",
                        "    risk = llm_factor('600000.SS', 'risk_score', default=1)",
                        "    missing = llm_factor(",
                        "        '600000.SS', 'missing_score', default=-1",
                        "    )",
                        "    record(sentiment=sentiment, risk=risk, missing=missing)",
                        "    if sentiment > 0.8 and risk < 0.3:",
                        "        order_target_percent(",
                        "            '600000.SS', 1.0, reason='llm_factor_helper_positive'",
                        "        )",
                    ]
                ),
                "market": "CN",
                "symbols": ["600000.SS"],
                "start_date": "2026-05-11",
                "end_date": "2026-05-14",
                "initial_cash": "2000.00",
                "data_items": ["cn_a_daily_bars", "llm_announcement_factors"],
            },
        )

    assert response.status_code == 201
    payload = response.json()
    assert payload["trades"][0]["reason"] == "llm_factor_helper_positive"
    assert payload["records"][-1]["values"] == {
        "missing": -1,
        "risk": 0.18,
        "sentiment": 0.86,
    }


def test_post_python_backtest_allows_pandas_and_numpy_for_factor_research() -> None:
    with build_api_client() as (client, session_local):
        seed_backtest_fixture(session_local, create_run=False)
        tokens = register_user(client, "python-backtest-pandas-numpy@example.com")

        response = client.post(
            "/api/v1/backtests/python",
            headers=auth_headers(tokens),
            json={
                "name": "Python pandas 因子验证",
                "code": "\n".join(
                    [
                        "import numpy as np",
                        "import pandas as pd",
                        "from wealthquant import history, order_target_percent, record",
                        "",
                        "def handle_data(context, data):",
                        "    closes = pd.Series(history('600000.SS', 3, 'close'))",
                        "    if len(closes) < 3:",
                        "        return",
                        "    momentum = float(closes.iloc[-1] / closes.iloc[0] - 1)",
                        "    volatility = float(np.std(closes.to_numpy()))",
                        "    record(momentum=round(momentum, 6), volatility=round(volatility, 6))",
                        "    if momentum > 0 and volatility >= 0:",
                        "        order_target_percent(",
                        "            '600000.SS', 1.0, reason='pandas_numpy_factor'",
                        "        )",
                    ]
                ),
                "market": "CN",
                "symbols": ["600000.SS"],
                "start_date": "2026-05-11",
                "end_date": "2026-05-14",
                "initial_cash": "2000.00",
                "data_items": ["cn_a_daily_bars"],
            },
        )

    assert response.status_code == 201
    payload = response.json()
    assert payload["metrics"]["trade_count"] >= 1
    assert payload["trades"][0]["reason"] == "pandas_numpy_factor"
    assert payload["records"][-1]["values"]["momentum"] > 0
    assert payload["records"][-1]["values"]["volatility"] >= 0


def test_post_python_backtest_supports_joinquant_attribute_history_dataframe() -> None:
    with build_api_client() as (client, session_local):
        seed_backtest_fixture(session_local, create_run=False)
        tokens = register_user(client, "python-backtest-attribute-history@example.com")

        response = client.post(
            "/api/v1/backtests/python",
            headers=auth_headers(tokens),
            json={
                "name": "Python attribute_history 验证",
                "code": "\n".join(
                    [
                        (
                            "from wealthquant import attribute_history, "
                            "order_target_percent, record"
                        ),
                        "",
                        "def handle_data(context, data):",
                        "    bars = attribute_history(",
                        "        '600000.SS',",
                        "        3,",
                        "        fields=['close', 'volume'],",
                        "    )",
                        "    if len(bars) < 3:",
                        "        return",
                        "    momentum = float(bars['close'].iloc[-1] / bars['close'].iloc[0] - 1)",
                        "    volume_sum = int(bars['volume'].sum())",
                        "    record(",
                        "        rows=len(bars),",
                        "        last_close=float(bars['close'].iloc[-1]),",
                        "        momentum=round(momentum, 6),",
                        "        volume_sum=volume_sum,",
                        "    )",
                        "    if momentum > 0 and volume_sum > 0:",
                        "        order_target_percent(",
                        "            '600000.SS', 1.0, reason='attribute_history_factor'",
                        "        )",
                    ]
                ),
                "market": "CN",
                "symbols": ["600000.SS"],
                "start_date": "2026-05-11",
                "end_date": "2026-05-14",
                "initial_cash": "2000.00",
                "data_items": ["cn_a_daily_bars"],
            },
        )

    assert response.status_code == 201
    payload = response.json()
    assert payload["trades"][0]["reason"] == "attribute_history_factor"
    last_record = payload["records"][-1]["values"]
    assert last_record["rows"] == 3
    assert last_record["last_close"] == 10.6
    assert last_record["momentum"] > 0
    assert last_record["volume_sum"] == 3006


def test_post_python_backtest_reports_institutional_risk_metrics() -> None:
    with build_api_client() as (client, session_local):
        seed_backtest_fixture(session_local, create_run=False)
        tokens = register_user(client, "python-backtest-risk-metrics@example.com")

        response = client.post(
            "/api/v1/backtests/python",
            headers=auth_headers(tokens),
            json={
                "name": "Python 风险指标验证",
                "code": "\n".join(
                    [
                        "from wealthquant import history, order_target_percent",
                        "",
                        "def handle_data(context, data):",
                        "    closes = history('600000.SS', 2, 'close')",
                        "    if len(closes) < 2:",
                        "        return",
                        "    if str(context.current_date) < '2026-05-14':",
                        "        order_target_percent(",
                        "            '600000.SS', 1.0, reason='risk_metric_entry'",
                        "        )",
                        "    else:",
                        "        order_target_percent(",
                        "            '600000.SS', 0.0, reason='risk_metric_exit'",
                        "        )",
                    ]
                ),
                "market": "CN",
                "symbols": ["600000.SS"],
                "start_date": "2026-05-11",
                "end_date": "2026-05-14",
                "initial_cash": "2000.00",
                "data_items": ["cn_a_daily_bars"],
            },
        )

    assert response.status_code == 201
    metrics = response.json()["metrics"]
    assert metrics["trade_count"] == 2
    assert metrics["annualized_return"] > 0
    assert metrics["annualized_volatility"] > 0
    assert metrics["sharpe_ratio"] > 0
    assert metrics["win_rate"] == 1
    assert metrics["profit_factor"] > 1
    assert metrics["calmar_ratio"] > 0
    assert metrics["return_drawdown_ratio"] > 0
    assert metrics["daily_var_95"] >= 0
    assert metrics["daily_cvar_95"] >= 0
    assert metrics["max_market_exposure"] > 0
    assert metrics["average_daily_turnover"] > 0


def test_post_python_backtest_reports_benchmark_relative_metrics() -> None:
    with build_api_client() as (client, session_local):
        seed_backtest_fixture(session_local, create_run=False)
        with session_local() as db:
            provider = db.scalar(
                select(DataProviderRecord).where(
                    DataProviderRecord.code == "backtest-api-fixture",
                )
            )
            assert provider is not None
            for index, close in enumerate(["100.00", "100.20", "100.40", "100.50"]):
                trade_date = date(2026, 5, 11) + timedelta(days=index)
                close_price = Decimal(close)
                db.add(
                    DailyBarRecord(
                        provider=provider,
                        market="CN",
                        symbol="000300.SH",
                        trade_date=trade_date,
                        open=close_price,
                        high=close_price,
                        low=close_price,
                        close=close_price,
                        volume=1000 + index,
                        amount=close_price * Decimal("1000"),
                    )
                )
            db.commit()
        tokens = register_user(client, "python-benchmark-metrics@example.com")

        response = client.post(
            "/api/v1/backtests/python",
            headers=auth_headers(tokens),
            json={
                "name": "Python 基准指标验证",
                "code": "\n".join(
                    [
                        "from wealthquant import order_target_percent, set_benchmark",
                        "",
                        "def initialize(context):",
                        "    set_benchmark('000300.SH')",
                        "",
                        "def handle_data(context, data):",
                        "    if str(context.current_date) < '2026-05-14':",
                        "        order_target_percent(",
                        "            '600000.SS', 1.0, reason='benchmark_entry'",
                        "        )",
                        "    else:",
                        "        order_target_percent(",
                        "            '600000.SS', 0.0, reason='benchmark_exit'",
                        "        )",
                    ]
                ),
                "market": "CN",
                "symbols": ["600000.SS"],
                "start_date": "2026-05-11",
                "end_date": "2026-05-14",
                "initial_cash": "2000.00",
                "data_items": ["cn_a_daily_bars"],
            },
        )

    assert response.status_code == 201
    metrics = response.json()["metrics"]
    assert metrics["benchmark_symbol"] == "000300.SH"
    assert metrics["benchmark_return"] == "0.0050"
    assert metrics["excess_return"] == "0.0550"
    assert metrics["information_ratio"] > 0
    assert metrics["beta"] > 0


def test_post_python_backtest_applies_commission_and_slippage_costs() -> None:
    with build_api_client() as (client, session_local):
        seed_backtest_fixture(session_local, create_run=False)
        tokens = register_user(client, "python-cost-model@example.com")

        response = client.post(
            "/api/v1/backtests/python",
            headers=auth_headers(tokens),
            json={
                "name": "Python 交易成本验证",
                "code": "\n".join(
                    [
                        (
                            "from wealthquant import order_target_percent, "
                            "set_commission, set_slippage"
                        ),
                        "",
                        "def initialize(context):",
                        "    set_commission(commission_bps=10, min_fee=1)",
                        "    set_slippage(slippage_bps=50)",
                        "",
                        "def handle_data(context, data):",
                        "    if str(context.current_date) < '2026-05-14':",
                        "        order_target_percent('600000.SS', 1.0, reason='cost_entry')",
                        "    else:",
                        "        order_target_percent('600000.SS', 0.0, reason='cost_exit')",
                    ]
                ),
                "market": "CN",
                "symbols": ["600000.SS"],
                "start_date": "2026-05-11",
                "end_date": "2026-05-14",
                "initial_cash": "2000.00",
                "data_items": ["cn_a_daily_bars"],
            },
        )

    assert response.status_code == 201
    payload = response.json()
    buy_trade, sell_trade = payload["trades"]
    assert buy_trade["side"] == "buy"
    assert buy_trade["price"] == "10.0500"
    assert buy_trade["commission"] == "1.0050"
    assert buy_trade["slippage_bps"] == "50"
    assert sell_trade["side"] == "sell"
    assert sell_trade["price"] == "10.5470"
    assert sell_trade["commission"] == "1.0547"
    assert sell_trade["slippage_bps"] == "50"
    assert payload["metrics"]["total_commission"] == "2.0597"


def test_post_python_backtest_supports_joinquant_style_order_helpers() -> None:
    with build_api_client() as (client, session_local):
        seed_backtest_fixture(session_local, create_run=False)
        tokens = register_user(client, "python-order-helpers@example.com")

        response = client.post(
            "/api/v1/backtests/python",
            headers=auth_headers(tokens),
            json={
                "name": "Python 下单函数验证",
                "code": "\n".join(
                    [
                        (
                            "from wealthquant import order_shares, order_target_value, "
                            "order_value"
                        ),
                        "",
                        "def handle_data(context, data):",
                        "    if str(context.current_date) == '2026-05-11':",
                        "        order_value('600000.SS', 1000, reason='cash_entry')",
                        "    elif str(context.current_date) == '2026-05-12':",
                        "        order_target_value(",
                        "            '600000.SS', 2100, reason='target_value_add'",
                        "        )",
                        "    elif str(context.current_date) == '2026-05-13':",
                        "        order_shares('600000.SS', -100, reason='share_reduce')",
                    ]
                ),
                "market": "CN",
                "symbols": ["600000.SS"],
                "start_date": "2026-05-11",
                "end_date": "2026-05-14",
                "initial_cash": "3000.00",
                "data_items": ["cn_a_daily_bars"],
            },
        )

    assert response.status_code == 201
    payload = response.json()
    assert [trade["reason"] for trade in payload["trades"]] == [
        "cash_entry",
        "target_value_add",
        "share_reduce",
    ]
    assert [trade["side"] for trade in payload["trades"]] == ["buy", "buy", "sell"]
    assert [trade["quantity"] for trade in payload["trades"]] == [100, 100, 100]
    assert payload["trades"][0]["gross_amount"] == "1000.0000"
    assert payload["trades"][1]["gross_amount"] == "1020.0000"
    assert payload["trades"][2]["gross_amount"] == "1050.0000"
    assert payload["metrics"]["trade_count"] == 3


def test_post_python_backtest_supports_current_data_and_order_target() -> None:
    with build_api_client() as (client, session_local):
        seed_backtest_fixture(session_local, create_run=False)
        tokens = register_user(client, "python-current-data@example.com")

        response = client.post(
            "/api/v1/backtests/python",
            headers=auth_headers(tokens),
            json={
                "name": "Python 当前行情与目标股数验证",
                "code": "\n".join(
                    [
                        "from wealthquant import get_current_data, order_target, record",
                        "",
                        "def handle_data(context, data):",
                        "    current = get_current_data()['600000.SS']",
                        "    record(",
                        "        last_price=current.last_price,",
                        "        day_open=current.day_open,",
                        "        paused=current.paused,",
                        "        is_st=current.is_st,",
                        "        volume=current.volume,",
                        "    )",
                        "    if str(context.current_date) == '2026-05-11':",
                        "        order_target('600000.SS', 100, reason='target_100')",
                        "    elif str(context.current_date) == '2026-05-12':",
                        "        order_target('600000.SS', 200, reason='target_200')",
                        "    elif str(context.current_date) == '2026-05-13':",
                        "        order_target('600000.SS', 0, reason='target_exit')",
                    ]
                ),
                "market": "CN",
                "symbols": ["600000.SS"],
                "start_date": "2026-05-11",
                "end_date": "2026-05-14",
                "initial_cash": "3000.00",
                "data_items": ["cn_a_daily_bars"],
            },
        )

    assert response.status_code == 201
    payload = response.json()
    assert [trade["reason"] for trade in payload["trades"]] == [
        "target_100",
        "target_200",
        "target_exit",
    ]
    assert [trade["side"] for trade in payload["trades"]] == ["buy", "buy", "sell"]
    assert [trade["quantity"] for trade in payload["trades"]] == [100, 100, 200]
    first_record = payload["records"][0]["values"]
    assert first_record == {
        "last_price": "10.0000",
        "day_open": "10.0000",
        "paused": False,
        "is_st": False,
        "volume": 1000,
    }


def test_post_python_backtest_exposes_joinquant_style_portfolio_snapshot() -> None:
    with build_api_client() as (client, session_local):
        seed_backtest_fixture(session_local, create_run=False)
        tokens = register_user(client, "python-portfolio@example.com")

        response = client.post(
            "/api/v1/backtests/python",
            headers=auth_headers(tokens),
            json={
                "name": "Python 组合快照验证",
                "code": "\n".join(
                    [
                        "from wealthquant import order_value, record",
                        "",
                        "def handle_data(context, data):",
                        "    if str(context.current_date) == '2026-05-11':",
                        "        order_value('600000.SS', 1000, reason='portfolio_entry')",
                        "    position = context.portfolio.positions.get('600000.SS')",
                        "    record(",
                        "        cash=context.portfolio.cash,",
                        "        market_value=context.portfolio.market_value,",
                        "        total_value=context.portfolio.total_value,",
                        "        portfolio_value=context.portfolio.portfolio_value,",
                        "        position_amount=position.total_amount if position else 0,",
                        "        closeable_amount=position.closeable_amount if position else 0,",
                        "        position_value=position.value if position else 0,",
                        "    )",
                    ]
                ),
                "market": "CN",
                "symbols": ["600000.SS"],
                "start_date": "2026-05-11",
                "end_date": "2026-05-14",
                "initial_cash": "3000.00",
                "data_items": ["cn_a_daily_bars"],
            },
        )

    assert response.status_code == 201
    payload = response.json()
    assert payload["trades"][0]["reason"] == "portfolio_entry"
    first_record = payload["records"][0]["values"]
    assert first_record == {
        "cash": "2000.0000",
        "market_value": "1000.0000",
        "total_value": "3000.0000",
        "portfolio_value": "3000.0000",
        "position_amount": 100,
        "closeable_amount": 100,
        "position_value": "1000.0000",
    }
    last_record = payload["records"][-1]["values"]
    assert last_record["market_value"] == "1060.0000"
    assert last_record["total_value"] == "3060.0000"


def test_post_python_backtest_runs_joinquant_style_lifecycle_hooks() -> None:
    with build_api_client() as (client, session_local):
        seed_backtest_fixture(session_local, create_run=False)
        tokens = register_user(client, "python-lifecycle@example.com")

        response = client.post(
            "/api/v1/backtests/python",
            headers=auth_headers(tokens),
            json={
                "name": "Python 生命周期验证",
                "code": "\n".join(
                    [
                        "from wealthquant import order_value, record, run_daily",
                        "",
                        "def initialize(context):",
                        "    run_daily(open_rebalance, time='open')",
                        "    run_daily(close_audit, time='close')",
                        "",
                        "def before_trading_start(context):",
                        "    record(phase='before', day=str(context.current_date))",
                        "",
                        "def open_rebalance(context):",
                        "    record(phase='open_schedule', day=str(context.current_date))",
                        "    if str(context.current_date) == '2026-05-11':",
                        "        order_value('600000.SS', 1000, reason='scheduled_entry')",
                        "",
                        "def handle_data(context, data):",
                        "    record(phase='handle', day=str(context.current_date))",
                        "",
                        "def close_audit(context):",
                        "    record(phase='close_schedule', day=str(context.current_date))",
                        "",
                        "def after_trading_end(context):",
                        "    record(phase='after', day=str(context.current_date))",
                    ]
                ),
                "market": "CN",
                "symbols": ["600000.SS"],
                "start_date": "2026-05-11",
                "end_date": "2026-05-14",
                "initial_cash": "3000.00",
                "data_items": ["cn_a_daily_bars"],
            },
        )

    assert response.status_code == 201
    payload = response.json()
    first_day_phases = [
        record["values"]["phase"]
        for record in payload["records"]
        if record["values"]["day"] == "2026-05-11"
    ]
    assert first_day_phases == [
        "before",
        "open_schedule",
        "handle",
        "close_schedule",
        "after",
    ]
    assert payload["trades"][0]["reason"] == "scheduled_entry"
    assert payload["metrics"]["trade_count"] == 1


def test_post_python_backtest_runs_weekly_and_monthly_rebalance_schedules() -> None:
    with build_api_client() as (client, session_local):
        seed_backtest_fixture(session_local, create_run=False)
        tokens = register_user(client, "python-periodic-schedules@example.com")

        response = client.post(
            "/api/v1/backtests/python",
            headers=auth_headers(tokens),
            json={
                "name": "Python 周度月度调度验证",
                "code": "\n".join(
                    [
                        "from wealthquant import order_target, record, run_monthly, run_weekly",
                        "",
                        "def initialize(context):",
                        "    run_weekly(weekly_rebalance, weekday=1, time='open')",
                        "    run_monthly(monthly_audit, monthday=1, time='close')",
                        "",
                        "def weekly_rebalance(context):",
                        "    record(phase='weekly', day=str(context.current_date))",
                        "    order_target('600000.SS', 100, reason='weekly_target')",
                        "",
                        "def monthly_audit(context):",
                        "    record(",
                        "        phase='monthly',",
                        "        day=str(context.current_date),",
                        "        total_value=context.portfolio.total_value,",
                        "    )",
                    ]
                ),
                "market": "CN",
                "symbols": ["600000.SS"],
                "start_date": "2026-05-11",
                "end_date": "2026-05-14",
                "initial_cash": "3000.00",
                "data_items": ["cn_a_daily_bars"],
            },
        )

    assert response.status_code == 201
    payload = response.json()
    weekly_records = [
        record["values"]
        for record in payload["records"]
        if record["values"]["phase"] == "weekly"
    ]
    monthly_records = [
        record["values"]
        for record in payload["records"]
        if record["values"]["phase"] == "monthly"
    ]
    assert [record["day"] for record in weekly_records] == ["2026-05-11"]
    assert [record["day"] for record in monthly_records] == ["2026-05-11"]
    assert monthly_records[0]["total_value"] == "3000.0000"
    assert [trade["reason"] for trade in payload["trades"]] == ["weekly_target"]


def test_post_python_backtest_injects_strategy_parameters() -> None:
    with build_api_client() as (client, session_local):
        seed_backtest_fixture(session_local, create_run=False)
        tokens = register_user(client, "python-parameters@example.com")

        response = client.post(
            "/api/v1/backtests/python",
            headers=auth_headers(tokens),
            json={
                "name": "Python 参数化验证",
                "code": "\n".join(
                    [
                        "from wealthquant import order_target_percent, parameter, record",
                        "",
                        "def handle_data(context, data):",
                        "    target_weight = parameter('target_weight', 1.0)",
                        "    lookback = context.parameters['lookback']",
                        "    record(target_weight=target_weight, lookback=lookback)",
                        "    order_target_percent(",
                        "        '600000.SS',",
                        "        target_weight,",
                        "        reason=f'parameter_weight_{target_weight}',",
                        "    )",
                    ]
                ),
                "market": "CN",
                "symbols": ["600000.SS"],
                "start_date": "2026-05-11",
                "end_date": "2026-05-14",
                "initial_cash": "2000.00",
                "data_items": ["cn_a_daily_bars"],
                "parameters": {"lookback": 3, "target_weight": 0.5},
            },
        )

    assert response.status_code == 201
    payload = response.json()
    assert payload["parameters"] == {"lookback": 3, "target_weight": 0.5}
    assert payload["trades"][0]["reason"] == "parameter_weight_0.5"
    assert payload["records"][0]["values"] == {"target_weight": 0.5, "lookback": 3}


def test_post_python_backtest_parameter_scan_ranks_candidate_parameters() -> None:
    with build_api_client() as (client, session_local):
        seed_backtest_fixture(session_local, create_run=False)
        tokens = register_user(client, "python-parameter-scan@example.com")

        response = client.post(
            "/api/v1/backtests/python/parameter-scan",
            headers=auth_headers(tokens),
            json={
                "name": "Python 参数扫描",
                "code": "\n".join(
                    [
                        "from wealthquant import order_target_percent, parameter, record",
                        "",
                        "def handle_data(context, data):",
                        "    target_weight = parameter('target_weight', 1.0)",
                        "    record(target_weight=target_weight)",
                        "    order_target_percent('600000.SS', target_weight)",
                    ]
                ),
                "market": "CN",
                "symbols": ["600000.SS"],
                "start_date": "2026-05-11",
                "end_date": "2026-05-14",
                "initial_cash": "2000.00",
                "data_items": ["cn_a_daily_bars"],
                "parameters": {"lookback": 3},
                "parameter_grid": {"target_weight": [0.3, 1.0]},
                "sort_metric": "total_return",
            },
        )

    assert response.status_code == 201
    payload = response.json()
    assert payload["status"] == "completed"
    assert payload["candidate_count"] == 2
    assert payload["sort_metric"] == "total_return"
    assert payload["best_parameters"] == {"lookback": 3, "target_weight": 1.0}
    assert [result["rank"] for result in payload["results"]] == [1, 2]
    assert [result["parameters"]["target_weight"] for result in payload["results"]] == [1.0, 0.3]
    assert (
        Decimal(str(payload["results"][0]["metrics"]["total_return"]))
        > Decimal(str(payload["results"][1]["metrics"]["total_return"]))
    )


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
