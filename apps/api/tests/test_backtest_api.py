import gzip
import json
from collections.abc import Generator
from contextlib import contextmanager
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from fastapi.testclient import TestClient
from httpx import Response
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.v1 import backtests as backtests_api
from app.core.config import Settings
from app.core.time import now_china
from app.db.base import Base
from app.db.session import get_db
from app.jobs.types import JobType
from app.main import app
from app.models import (
    AuditLog,
    BacktestRun,
    DailyBarRecord,
    DataItemRecord,
    DataProviderRecord,
    DatasetRelease,
    DatasetSnapshot,
    Exchange,
    Instrument,
    Market,
    MarketCalendar,
    MarketRule,
    ResearchRun,
    Signal,
    Strategy,
    StrategyRun,
    StrategyVersion,
)
from app.models.job import JobRun
from app.services.backtests import run_backtest
from app.services.instrument_identity import ensure_ticker_identifier
from app.services.jobs import claim_job, recover_stale_jobs
from app.services.research_jobs import execute_research_job
from app.workers.dispatcher import get_job_dispatcher


class FakeJobDispatcher:
    def __init__(self) -> None:
        self.dispatched: list[tuple[str, JobType]] = []
        self.cancelled: list[str] = []

    def dispatch(self, job_id: str, job_type: JobType) -> str:
        self.dispatched.append((job_id, job_type))
        return f"task-{job_id}"

    def cancel(self, celery_task_id: str) -> None:
        self.cancelled.append(celery_task_id)


class FailingJobDispatcher(FakeJobDispatcher):
    def dispatch(self, job_id: str, job_type: JobType) -> str:
        raise RuntimeError("fixture queue unavailable")


def execute_python_research_request(
    client: TestClient,
    session_local: sessionmaker[Session],
    *,
    headers: dict[str, str],
    json: dict[str, object],
    job_type: JobType = JobType.PYTHON_BACKTEST,
) -> Response:
    dispatcher = FakeJobDispatcher()
    app.dependency_overrides[get_job_dispatcher] = lambda: dispatcher
    path = (
        "/api/v1/backtests/python/runs"
        if job_type == JobType.PYTHON_BACKTEST
        else (
            "/api/v1/backtests/python/vectorized-scans"
            if job_type == JobType.PYTHON_VECTORIZED_SCAN
            else "/api/v1/backtests/python/parameter-scans"
        )
    )
    created = client.post(path, headers=headers, json=json)
    if created.status_code != 202:
        return created
    job_id = created.json()["id"]
    with session_local() as db:
        job = execute_research_job(db, job_id)
    if job is None or job.status != "succeeded" or job.result is None:
        return Response(
            status_code=400,
            json={"detail": (job.error_message if job is not None else "研究任务未能领取执行。")},
        )
    return Response(status_code=201, json=job.result)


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
        instrument = Instrument(
            market=market,
            exchange=exchange,
            symbol="600000.SS",
            name="浦发银行",
            instrument_type="stock",
            lot_size=100,
            tick_size="0.01",
            listing_status="listed",
            listed_on=date(1999, 11, 10),
        )
        db.add_all(
            [
                market,
                exchange,
                provider,
                strategy,
                instrument,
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
        db.flush()
        ensure_ticker_identifier(
            db,
            instrument=instrument,
            provider_code=provider.code,
        )
        for index, close in enumerate(["10.00", "10.20", "10.50", "10.60"]):
            trade_date = date(2026, 5, 11) + timedelta(days=index)
            close_price = Decimal(close)
            db.add(MarketCalendar(market=market, trade_date=trade_date, is_open=True))
            db.add(
                DailyBarRecord(
                    provider=provider,
                    instrument=instrument,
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


def test_post_backtest_rejects_incomplete_corporate_action_research_snapshot() -> None:
    with build_api_client() as (client, session_local):
        seed_backtest_fixture(session_local, create_run=False)
        tokens = register_user(client, "backtest-action-snapshot@example.com")
        with session_local() as db:
            snapshot = DatasetSnapshot(
                product_code="cn_a_corporate_actions",
                product_spec_id="corporate-action-product-spec",
                pipeline_run_id="corporate-action-pipeline",
                status="ready",
                as_of=datetime(2026, 5, 14, 12, tzinfo=UTC),
                quality_status="passed",
                manifest_object_key="corporate-actions/manifest.json",
                manifest_sha256="a" * 64,
                schema_hash="b" * 64,
                row_count=0,
                effective_start=date(2026, 5, 14),
                effective_end=date(2026, 5, 14),
                findings=[],
                created_by_user_id=tokens["user"]["id"],
            )
            db.add(snapshot)
            db.flush()
            db.add(
                DatasetRelease(
                    product_code="cn_a_corporate_actions",
                    alias="research",
                    generation=1,
                    snapshot_id=snapshot.id,
                    released_by_user_id=tokens["user"]["id"],
                    reason="验证研究事件回测区间覆盖失败关闭。",
                )
            )
            db.commit()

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
                "corporate_action_dataset_snapshot_id": snapshot.id,
            },
        )

    assert response.status_code == 409
    assert "未完整覆盖研究日期范围" in response.json()["detail"]


def test_backtest_runs_are_scoped_to_owner_while_legacy_runs_remain_read_only() -> None:
    with build_api_client() as (client, session_local):
        seed_backtest_fixture(session_local, create_run=False)
        owner_tokens = register_user(client, "backtest-owner@example.com")
        other_tokens = register_user(client, "backtest-other@example.com")
        created = client.post(
            "/api/v1/backtests",
            headers=auth_headers(owner_tokens),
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
        backtest_id = created.json()["id"]

        owner_detail = client.get(
            f"/api/v1/backtests/{backtest_id}",
            headers=auth_headers(owner_tokens),
        )
        other_detail = client.get(
            f"/api/v1/backtests/{backtest_id}",
            headers=auth_headers(other_tokens),
        )
        other_equity = client.get(
            f"/api/v1/backtests/{backtest_id}/equity",
            headers=auth_headers(other_tokens),
        )
        other_trades = client.get(
            f"/api/v1/backtests/{backtest_id}/trades",
            headers=auth_headers(other_tokens),
        )
        other_report = client.get(
            f"/api/v1/backtests/{backtest_id}/report",
            headers=auth_headers(other_tokens),
        )
        other_list = client.get(
            "/api/v1/backtests",
            headers=auth_headers(other_tokens),
        )

        with session_local() as db:
            persisted_run = db.get(BacktestRun, backtest_id)

    assert created.status_code == 201
    assert owner_detail.status_code == 200
    assert other_detail.status_code == 404
    assert other_equity.status_code == 404
    assert other_trades.status_code == 404
    assert other_report.status_code == 404
    assert other_list.status_code == 200
    assert backtest_id not in {run["id"] for run in other_list.json()}
    assert persisted_run is not None
    assert persisted_run.owner_user_id == owner_tokens["user"]["id"]


def test_post_python_backtest_runs_joinquant_style_code_against_daily_bar_data() -> None:
    with build_api_client() as (client, session_local):
        seed_backtest_fixture(session_local, create_run=False)
        tokens = register_user(client, "python-backtest@example.com")

        response = execute_python_research_request(
            client,
            session_local,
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

        response = execute_python_research_request(
            client,
            session_local,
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
    dependencies = {item["data_item_code"]: item for item in payload["data_dependencies"]}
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

        response = execute_python_research_request(
            client,
            session_local,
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

        response = execute_python_research_request(
            client,
            session_local,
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
    dependencies = {item["data_item_code"]: item for item in response.json()["data_dependencies"]}
    assert dependencies["llm_announcement_factors"]["status"] == "missing"
    assert dependencies["llm_announcement_factors"]["record_count"] == 0
    assert "数据项记录表尚未初始化" in dependencies["llm_announcement_factors"]["message"]


def test_post_python_backtest_uses_llm_factor_default_when_data_item_table_is_absent() -> None:
    with build_api_client() as (client, session_local):
        seed_backtest_fixture(session_local, create_run=False)
        with session_local() as db:
            DataItemRecord.__table__.drop(bind=db.get_bind())
        tokens = register_user(client, "python-backtest-missing-llm-factor-table@example.com")

        response = execute_python_research_request(
            client,
            session_local,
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
    dependencies = {item["data_item_code"]: item for item in payload["data_dependencies"]}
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
                    effective_at=datetime(2026, 5, 12, 0, 0, tzinfo=UTC),
                    known_at=datetime(2026, 5, 11, 10, 0, tzinfo=UTC),
                    ingested_at=datetime(2026, 5, 12, 10, 0, tzinfo=UTC),
                )
            )
            db.commit()
        tokens = register_user(client, "python-backtest-llm-factor@example.com")

        response = execute_python_research_request(
            client,
            session_local,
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
                    effective_at=datetime(2026, 5, 12, 0, 0, tzinfo=UTC),
                    known_at=datetime(2026, 5, 11, 10, 0, tzinfo=UTC),
                    ingested_at=datetime(2026, 5, 12, 10, 0, tzinfo=UTC),
                )
            )
            db.commit()
        tokens = register_user(client, "python-backtest-llm-factor-helper@example.com")

        response = execute_python_research_request(
            client,
            session_local,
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

        response = execute_python_research_request(
            client,
            session_local,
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

        response = execute_python_research_request(
            client,
            session_local,
            headers=auth_headers(tokens),
            json={
                "name": "Python attribute_history 验证",
                "code": "\n".join(
                    [
                        ("from wealthquant import attribute_history, order_target_percent, record"),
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
    assert last_record["last_close"] == 10.5
    assert last_record["momentum"] > 0
    assert last_record["volume_sum"] == 3003


def test_post_python_backtest_reports_institutional_risk_metrics() -> None:
    with build_api_client() as (client, session_local):
        seed_backtest_fixture(session_local, create_run=False)
        tokens = register_user(client, "python-backtest-risk-metrics@example.com")

        response = execute_python_research_request(
            client,
            session_local,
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

        response = execute_python_research_request(
            client,
            session_local,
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
    equity = response.json()["equity"]
    assert equity[0]["benchmark_cumulative_return"] == "0.0000"
    assert equity[-1]["benchmark_cumulative_return"] == "0.0050"
    assert equity[-1]["cumulative_return"] == "0.0600"
    assert all(Decimal(point["drawdown"]) <= 0 for point in equity)


def test_post_python_backtest_applies_commission_and_slippage_costs() -> None:
    with build_api_client() as (client, session_local):
        seed_backtest_fixture(session_local, create_run=False)
        tokens = register_user(client, "python-cost-model@example.com")

        response = execute_python_research_request(
            client,
            session_local,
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

        response = execute_python_research_request(
            client,
            session_local,
            headers=auth_headers(tokens),
            json={
                "name": "Python 下单函数验证",
                "code": "\n".join(
                    [
                        ("from wealthquant import order_shares, order_target_value, order_value"),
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

        response = execute_python_research_request(
            client,
            session_local,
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
        "volume": 0,
    }


def test_post_python_backtest_exposes_joinquant_style_portfolio_snapshot() -> None:
    with build_api_client() as (client, session_local):
        seed_backtest_fixture(session_local, create_run=False)
        tokens = register_user(client, "python-portfolio@example.com")

        response = execute_python_research_request(
            client,
            session_local,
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

        response = execute_python_research_request(
            client,
            session_local,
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

        response = execute_python_research_request(
            client,
            session_local,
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
        record["values"] for record in payload["records"] if record["values"]["phase"] == "weekly"
    ]
    monthly_records = [
        record["values"] for record in payload["records"] if record["values"]["phase"] == "monthly"
    ]
    assert [record["day"] for record in weekly_records] == ["2026-05-11"]
    assert [record["day"] for record in monthly_records] == ["2026-05-11"]
    assert monthly_records[0]["total_value"] == "3000.0000"
    assert [trade["reason"] for trade in payload["trades"]] == ["weekly_target"]


def test_post_python_backtest_injects_strategy_parameters() -> None:
    with build_api_client() as (client, session_local):
        seed_backtest_fixture(session_local, create_run=False)
        tokens = register_user(client, "python-parameters@example.com")

        response = execute_python_research_request(
            client,
            session_local,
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

        response = execute_python_research_request(
            client,
            session_local,
            job_type=JobType.PYTHON_PARAMETER_SCAN,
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
    assert Decimal(str(payload["results"][0]["metrics"]["total_return"])) > Decimal(
        str(payload["results"][1]["metrics"]["total_return"])
    )


def test_legacy_synchronous_python_research_routes_are_removed() -> None:
    with build_api_client() as (client, _):
        tokens = register_user(client, "python-sync-route-removed@example.com")
        headers = auth_headers(tokens)

        backtest_response = client.post(
            "/api/v1/backtests/python",
            headers=headers,
            json=python_job_payload(),
        )
        scan_response = client.post(
            "/api/v1/backtests/python/parameter-scan",
            headers=headers,
            json={
                **python_job_payload(),
                "parameter_grid": {"target_weight": [0.5, 1]},
                "sort_metric": "total_return",
            },
        )

    assert backtest_response.status_code == 405
    assert scan_response.status_code == 404
    paths = app.openapi()["paths"]
    assert "/api/v1/backtests/python" not in paths
    assert "/api/v1/backtests/python/parameter-scan" not in paths


def test_post_python_backtest_job_persists_and_dispatches_async_run() -> None:
    with build_api_client() as (client, session_local):
        tokens = register_user(client, "python-async-job@example.com")
        dispatcher = FakeJobDispatcher()
        app.dependency_overrides[get_job_dispatcher] = lambda: dispatcher

        response = client.post(
            "/api/v1/backtests/python/runs",
            headers={
                **auth_headers(tokens),
                "Idempotency-Key": "python-async-job-001",
            },
            json=python_job_payload(),
        )

        duplicate_response = client.post(
            "/api/v1/backtests/python/runs",
            headers={
                **auth_headers(tokens),
                "Idempotency-Key": "python-async-job-001",
            },
            json=python_job_payload(),
        )
        with session_local() as db:
            persisted_job = db.get(JobRun, response.json()["id"])

    assert response.status_code == 202
    assert persisted_job is not None
    assert persisted_job.payload["dataset_read_mode"] == "legacy_hot_projection"
    assert persisted_job.payload["dataset_snapshot_id"] is None
    payload = response.json()
    assert payload["job_type"] == "python_backtest"
    assert payload["status"] == "queued"
    assert payload["progress"] == 0
    assert payload["steps"] == []
    assert response.headers["location"] == f"/api/v1/jobs/{payload['id']}"
    assert duplicate_response.status_code == 202
    assert duplicate_response.json()["id"] == payload["id"]
    assert dispatcher.dispatched == [(payload["id"], JobType.PYTHON_BACKTEST)]


def test_post_strategy_validation_job_persists_strict_walk_forward_contract() -> None:
    with build_api_client() as (client, _):
        tokens = register_user(client, "python-validation-job@example.com")
        dispatcher = FakeJobDispatcher()
        app.dependency_overrides[get_job_dispatcher] = lambda: dispatcher
        payload = {
            **python_job_payload(),
            "parameter_grid": {"target_weight": [0.5, 1]},
            "sort_metric": "total_return",
            "training_days": 252,
            "test_days": 63,
            "step_days": 63,
            "minimum_folds": 3,
            "anchored_training": False,
            "cost_multipliers": [1, 1.5, 2],
        }

        response = client.post(
            "/api/v1/backtests/python/strategy-validations",
            headers={
                **auth_headers(tokens),
                "Idempotency-Key": "python-validation-job-001",
            },
            json=payload,
        )
        weak_cost_response = client.post(
            "/api/v1/backtests/python/strategy-validations",
            headers=auth_headers(tokens),
            json={
                **payload,
                "cost_multipliers": [1, 1.25, 1.5],
            },
        )

    assert response.status_code == 202
    assert response.json()["job_type"] == "python_strategy_validation"
    assert response.headers["location"] == f"/api/v1/jobs/{response.json()['id']}"
    assert dispatcher.dispatched == [(response.json()["id"], JobType.PYTHON_STRATEGY_VALIDATION)]
    assert weak_cost_response.status_code == 422
    assert "至少覆盖 2 倍成本" in str(weak_cost_response.json())


def test_post_vectorized_scan_job_persists_explicit_dual_path_contract() -> None:
    with build_api_client() as (client, _):
        tokens = register_user(client, "python-vectorized-scan-job@example.com")
        dispatcher = FakeJobDispatcher()
        app.dependency_overrides[get_job_dispatcher] = lambda: dispatcher
        payload = {
            **python_job_payload(),
            "code": "\n".join(
                [
                    "import pandas as pd",
                    "",
                    "def handle_data(context, data):",
                    "    pass",
                    "",
                    "def build_target_weights(data, parameters):",
                    "    close = data['600000.SS']['close']",
                    "    return pd.DataFrame(",
                    "        {'600000.SS': 0.5}, index=close.index",
                    "    )",
                ]
            ),
            "parameter_grid": {"lookback": [20, 60]},
            "sort_metric": "total_return",
            "shortlist_size": 2,
        }

        response = client.post(
            "/api/v1/backtests/python/vectorized-scans",
            headers={
                **auth_headers(tokens),
                "Idempotency-Key": "python-vectorized-scan-job-001",
            },
            json=payload,
        )
        oversized_response = client.post(
            "/api/v1/backtests/python/vectorized-scans",
            headers=auth_headers(tokens),
            json={
                **payload,
                "parameter_grid": {
                    "lookback": list(range(11)),
                    "threshold": list(range(10)),
                },
            },
        )

    assert response.status_code == 202
    assert response.json()["job_type"] == "python_vectorized_scan"
    assert response.headers["location"] == f"/api/v1/jobs/{response.json()['id']}"
    assert dispatcher.dispatched == [(response.json()["id"], JobType.PYTHON_VECTORIZED_SCAN)]
    assert oversized_response.status_code == 422
    assert "最多允许 100 组" in str(oversized_response.json())


def test_post_qlib_workflow_job_persists_allowlisted_native_contract() -> None:
    with build_api_client() as (client, _):
        tokens = register_user(client, "qlib-native-job@example.com")
        dispatcher = FakeJobDispatcher()
        app.dependency_overrides[get_job_dispatcher] = lambda: dispatcher
        payload = {
            "name": "Qlib Ridge 因子研究",
            "market": "CN",
            "symbols": ["600000.SS", "000001.SZ", "600036.SS"],
            "start_date": "2024-01-01",
            "end_date": "2025-12-31",
            "train": {
                "start_date": "2024-01-01",
                "end_date": "2024-12-31",
            },
            "valid": {
                "start_date": "2025-01-06",
                "end_date": "2025-06-30",
            },
            "test": {
                "start_date": "2025-07-07",
                "end_date": "2025-12-31",
            },
            "model": "linear_ridge",
            "model_parameters": {"alpha": 2.0},
            "feature_set": "wealthquant_price_volume_v1",
            "label_horizon_sessions": 1,
            "purge_sessions": 3,
            "seed": 42,
            "data_items": ["cn_a_daily_bars"],
        }

        response = client.post(
            "/api/v1/research/qlib/workflows",
            headers={
                **auth_headers(tokens),
                "Idempotency-Key": "qlib-native-job-001",
            },
            json=payload,
        )
        unsafe_response = client.post(
            "/api/v1/research/qlib/workflows",
            headers=auth_headers(tokens),
            json={
                **payload,
                "model_parameters": {
                    "module_path": "custom.model",
                },
            },
        )

    assert response.status_code == 202
    assert response.json()["job_type"] == "qlib_workflow"
    assert response.headers["location"] == (f"/api/v1/jobs/{response.json()['id']}")
    assert dispatcher.dispatched == [(response.json()["id"], JobType.QLIB_WORKFLOW)]
    assert unsafe_response.status_code == 422
    assert "不支持参数" in str(unsafe_response.json())


def test_completed_python_job_persists_one_formal_research_run() -> None:
    with build_api_client() as (client, session_local):
        seed_backtest_fixture(session_local, create_run=False)
        tokens = register_user(client, "python-research-run@example.com")
        dispatcher = FakeJobDispatcher()
        app.dependency_overrides[get_job_dispatcher] = lambda: dispatcher
        created = client.post(
            "/api/v1/backtests/python/runs",
            headers=auth_headers(tokens),
            json={
                **python_job_payload(),
                "data_items": ["cn_a_daily_bars", "missing_research_factor"],
            },
        )
        job_id = created.json()["id"]

        with session_local() as db:
            completed_job = execute_research_job(db, job_id)
            duplicate_delivery = execute_research_job(db, job_id)
            research_runs = list(
                db.scalars(select(ResearchRun).where(ResearchRun.job_run_id == job_id))
            )

        assert completed_job is not None
        assert duplicate_delivery is None
        assert len(research_runs) == 1
        research_run_id = research_runs[0].id

        job_response = client.get(
            f"/api/v1/jobs/{job_id}",
            headers=auth_headers(tokens),
        )
        run_response = client.get(
            f"/api/v1/research/runs/{research_run_id}",
            headers=auth_headers(tokens),
        )
        run_payload = run_response.json()
        result_artifact = next(
            artifact for artifact in run_payload["artifacts"] if artifact["kind"] == "result"
        )
        manifest_artifact = next(
            artifact
            for artifact in run_payload["artifacts"]
            if artifact["kind"] == "dataset_manifest"
        )
        snapshot_artifact = next(
            artifact
            for artifact in run_payload["artifacts"]
            if artifact["kind"] == "dataset_snapshot"
        )
        execution_log_artifact = next(
            artifact for artifact in run_payload["artifacts"] if artifact["kind"] == "execution_log"
        )
        artifact_response = client.get(
            f"/api/v1/research/artifacts/{result_artifact['id']}/content",
            headers=auth_headers(tokens),
        )
        manifest_response = client.get(
            f"/api/v1/research/artifacts/{manifest_artifact['id']}/content",
            headers=auth_headers(tokens),
        )
        snapshot_response = client.get(
            f"/api/v1/research/artifacts/{snapshot_artifact['id']}/content",
            headers=auth_headers(tokens),
        )
        execution_log_response = client.get(
            f"/api/v1/research/artifacts/{execution_log_artifact['id']}/content",
            headers=auth_headers(tokens),
        )
        other_tokens = register_user(client, "python-research-run-other@example.com")
        forbidden_response = client.get(
            f"/api/v1/research/runs/{research_run_id}",
            headers=auth_headers(other_tokens),
        )
        forbidden_artifact_response = client.get(
            f"/api/v1/research/artifacts/{result_artifact['id']}/content",
            headers=auth_headers(other_tokens),
        )
        blocked_approval_response = client.patch(
            f"/api/v1/research/runs/{research_run_id}/review",
            headers=auth_headers(tokens),
            json={
                "review_status": "approved",
                "expected_review_version": 0,
            },
        )

    assert created.status_code == 202
    assert job_response.status_code == 200
    assert job_response.json()["domain_run_id"] == research_run_id
    assert run_response.status_code == 200
    assert forbidden_response.status_code == 404
    assert forbidden_artifact_response.status_code == 404
    assert blocked_approval_response.status_code == 400
    assert "质量门禁存在阻断项" in blocked_approval_response.json()["detail"]
    assert artifact_response.status_code == 200
    assert artifact_response.headers["etag"] == f'"{result_artifact["sha256"]}"'
    assert json.loads(gzip.decompress(artifact_response.content))["status"] == "completed"
    assert {artifact["kind"] for artifact in run_payload["artifacts"]} == {
        "dataset_manifest",
        "dataset_snapshot",
        "equity",
        "execution_log",
        "records",
        "result",
        "trades",
    }
    manifest = json.loads(gzip.decompress(manifest_response.content))
    snapshot = json.loads(gzip.decompress(snapshot_response.content))
    execution_log = json.loads(gzip.decompress(execution_log_response.content))
    assert manifest["hashes"]["dataset_snapshot_sha256"] == run_payload["dataset_snapshot_hash"]
    assert manifest["data_product_reference"]["read_mode"] == "legacy_hot_projection"
    assert manifest["data_product_reference"]["snapshot_id"] is None
    assert manifest["quality_gate"]["policy_version"] == ("personal-medium-low-frequency-v1")
    assert manifest["execution_semantics"]["version"] == "daily-open-decision-v1"
    assert manifest["protocol_version"] == 3
    assert manifest["execution_semantics"]["close_and_after_orders"].startswith(
        "下一交易日开盘成交"
    )
    assert manifest["symbol_coverage"]["600000.SS"]["row_count"] == len(
        snapshot["bars_by_symbol"]["600000.SS"]
    )
    instrument_id = snapshot["instrument_ids_by_symbol"]["600000.SS"]
    assert instrument_id is not None
    assert manifest["instrument_ids_by_symbol"] == {"600000.SS": instrument_id}
    assert manifest["symbol_coverage"]["600000.SS"]["instrument_id"] == instrument_id
    assert run_payload["universe"]["instrument_ids_by_symbol"] == {"600000.SS": instrument_id}
    assert {row["instrument_id"] for row in snapshot["bars_by_symbol"]["600000.SS"]} == {
        instrument_id
    }
    assert set(snapshot) == {
        "bars_by_symbol",
        "data_dependencies",
        "data_item_records",
        "instrument_ids_by_symbol",
    }
    assert execution_log["status"] == "succeeded"
    assert execution_log["sandbox_backend"] == "subprocess"
    assert execution_log["phases"][-1] == "persist_artifacts"
    assert run_payload["job_run_id"] == job_id
    assert run_payload["review_status"] == "pending"
    assert run_payload["review_version"] == 0
    assert run_payload["quality_status"] == "blocked"
    assert any(finding["status"] == "missing" for finding in run_payload["quality_findings"])
    assert run_payload["quality_policy_version"] == ("personal-medium-low-frequency-v1")
    assert run_payload["quality_policy_snapshot"]["profile"] == ("personal_medium_low_frequency")
    assert run_payload["status"] == "completed"
    assert len(run_payload["code_hash"]) == 64
    assert len(run_payload["dataset_snapshot_hash"]) == 64
    assert run_payload["dataset_snapshot_id"] is None
    assert run_payload["dataset_read_mode"] == "legacy_hot_projection"
    assert len(run_payload["environment_hash"]) == 64
    assert len(run_payload["result_hash"]) == 64


def test_unified_research_history_merges_formal_owned_and_shared_legacy_runs() -> None:
    with build_api_client() as (client, session_local):
        shared_legacy_id = seed_backtest_fixture(session_local, create_run=True)
        owner_tokens = register_user(client, "research-history-owner@example.com")
        other_tokens = register_user(client, "research-history-other@example.com")
        owned_legacy = client.post(
            "/api/v1/backtests",
            headers=auth_headers(owner_tokens),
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
        dispatcher = FakeJobDispatcher()
        app.dependency_overrides[get_job_dispatcher] = lambda: dispatcher
        created_job = client.post(
            "/api/v1/backtests/python/runs",
            headers=auth_headers(owner_tokens),
            json=python_job_payload(),
        )
        with session_local() as db:
            execute_research_job(db, created_job.json()["id"])

        owner_history = client.get(
            "/api/v1/research/history",
            headers=auth_headers(owner_tokens),
        )
        formal_history = client.get(
            "/api/v1/research/history",
            headers=auth_headers(owner_tokens),
            params={"source_type": "formal"},
        )
        other_history = client.get(
            "/api/v1/research/history",
            headers=auth_headers(other_tokens),
        )

    assert owner_history.status_code == 200
    owner_items = owner_history.json()
    assert {item["id"] for item in owner_items} == {
        shared_legacy_id,
        owned_legacy.json()["id"],
        formal_history.json()[0]["id"],
    }
    formal_item = formal_history.json()[0]
    assert formal_item["source_type"] == "formal"
    assert formal_item["artifact_count"] == 7
    assert formal_item["review_supported"] is True
    owned_legacy_item = next(
        item for item in owner_items if item["id"] == owned_legacy.json()["id"]
    )
    assert owned_legacy_item["source_type"] == "legacy"
    assert owned_legacy_item["is_shared_legacy"] is False
    assert owned_legacy_item["review_supported"] is False
    assert {item["id"] for item in other_history.json()} == {shared_legacy_id}
    assert other_history.json()[0]["is_shared_legacy"] is True


def test_research_review_uses_quality_gate_versioning_and_audit_log() -> None:
    with build_api_client() as (client, session_local):
        seed_backtest_fixture(session_local, create_run=False)
        owner_tokens = register_user(client, "research-review-owner@example.com")
        other_tokens = register_user(client, "research-review-other@example.com")
        dispatcher = FakeJobDispatcher()
        app.dependency_overrides[get_job_dispatcher] = lambda: dispatcher
        created = client.post(
            "/api/v1/backtests/python/runs",
            headers=auth_headers(owner_tokens),
            json=python_job_payload(),
        )
        job_id = created.json()["id"]
        with session_local() as db:
            completed_job = execute_research_job(db, job_id)
            assert completed_job is not None
            research_run_id = completed_job.domain_run_id
        assert research_run_id is not None

        run_response = client.get(
            f"/api/v1/research/runs/{research_run_id}",
            headers=auth_headers(owner_tokens),
        )
        other_review_response = client.patch(
            f"/api/v1/research/runs/{research_run_id}/review",
            headers=auth_headers(other_tokens),
            json={
                "review_status": "approved",
                "expected_review_version": 0,
            },
        )
        short_rejection_response = client.patch(
            f"/api/v1/research/runs/{research_run_id}/review",
            headers=auth_headers(owner_tokens),
            json={
                "review_status": "rejected",
                "note": "不足",
                "expected_review_version": 0,
            },
        )
        approval_response = client.patch(
            f"/api/v1/research/runs/{research_run_id}/review",
            headers=auth_headers(owner_tokens),
            json={
                "review_status": "approved",
                "expected_review_version": 0,
            },
        )
        idempotent_response = client.patch(
            f"/api/v1/research/runs/{research_run_id}/review",
            headers=auth_headers(owner_tokens),
            json={
                "review_status": "approved",
                "expected_review_version": 1,
            },
        )
        stale_reopen_response = client.patch(
            f"/api/v1/research/runs/{research_run_id}/review",
            headers=auth_headers(owner_tokens),
            json={
                "review_status": "pending",
                "note": "重新检查数据",
                "expected_review_version": 0,
            },
        )
        direct_rejection_response = client.patch(
            f"/api/v1/research/runs/{research_run_id}/review",
            headers=auth_headers(owner_tokens),
            json={
                "review_status": "rejected",
                "note": "发现策略问题",
                "expected_review_version": 1,
            },
        )
        reopen_response = client.patch(
            f"/api/v1/research/runs/{research_run_id}/review",
            headers=auth_headers(owner_tokens),
            json={
                "review_status": "pending",
                "note": "补充检查回测假设",
                "expected_review_version": 1,
            },
        )
        rejection_response = client.patch(
            f"/api/v1/research/runs/{research_run_id}/review",
            headers=auth_headers(owner_tokens),
            json={
                "review_status": "rejected",
                "note": "样本外表现仍需验证",
                "expected_review_version": 2,
            },
        )

        with session_local() as db:
            audit_logs = list(
                db.scalars(
                    select(AuditLog)
                    .where(
                        AuditLog.action == "research.run_review",
                        AuditLog.entity_id == research_run_id,
                    )
                    .order_by(AuditLog.created_at)
                )
            )

    assert created.status_code == 202
    assert run_response.status_code == 200
    assert run_response.json()["quality_status"] == "review"
    assert run_response.json()["quality_findings"][0]["record_count"] == 4
    observation_finding = next(
        finding
        for finding in run_response.json()["quality_findings"]
        if finding["rule_code"] == "minimum_observations"
    )
    assert observation_finding["status"] == "warning"
    assert observation_finding["actual"] == 4
    assert run_response.json()["quality_policy_version"] == ("personal-medium-low-frequency-v1")
    assert other_review_response.status_code == 404
    assert short_rejection_response.status_code == 400
    assert approval_response.status_code == 200
    assert approval_response.json()["review_status"] == "approved"
    assert approval_response.json()["review_version"] == 1
    assert approval_response.json()["reviewed_at"] is not None
    assert idempotent_response.status_code == 200
    assert idempotent_response.json()["review_version"] == 1
    assert stale_reopen_response.status_code == 409
    assert direct_rejection_response.status_code == 400
    assert reopen_response.status_code == 200
    assert reopen_response.json()["review_status"] == "pending"
    assert reopen_response.json()["review_version"] == 2
    assert rejection_response.status_code == 200
    assert rejection_response.json()["review_status"] == "rejected"
    assert rejection_response.json()["review_note"] == "样本外表现仍需验证"
    assert rejection_response.json()["review_version"] == 3
    assert len(audit_logs) == 3
    assert [log.details["to_status"] for log in audit_logs] == [
        "approved",
        "pending",
        "rejected",
    ]


def test_python_research_execution_is_blocked_outside_development_and_test(
    monkeypatch,
) -> None:
    with build_api_client() as (client, _):
        tokens = register_user(client, "python-production-block@example.com")
        dispatcher = FakeJobDispatcher()
        app.dependency_overrides[get_job_dispatcher] = lambda: dispatcher
        monkeypatch.setattr(
            backtests_api,
            "get_settings",
            lambda: Settings.model_construct(environment="production"),
        )

        response = client.post(
            "/api/v1/backtests/python/runs",
            headers=auth_headers(tokens),
            json=python_job_payload(),
        )

    assert response.status_code == 403
    assert "Sandbox Gateway" in response.json()["detail"]
    assert dispatcher.dispatched == []


def test_python_research_execution_allows_gateway_in_production(
    monkeypatch,
) -> None:
    with build_api_client() as (client, _):
        tokens = register_user(client, "python-production-gateway@example.com")
        dispatcher = FakeJobDispatcher()
        app.dependency_overrides[get_job_dispatcher] = lambda: dispatcher
        monkeypatch.setattr(
            backtests_api,
            "get_settings",
            lambda: Settings.model_construct(
                environment="production",
                research_sandbox_backend="gateway",
                research_execution_enabled=True,
                research_sandbox_gateway_url="http://sandbox-gateway:8090",
                research_sandbox_gateway_token="a" * 32,
            ),
        )

        response = client.post(
            "/api/v1/backtests/python/runs",
            headers=auth_headers(tokens),
            json=python_job_payload(),
        )

    assert response.status_code == 202
    assert dispatcher.dispatched == [(response.json()["id"], JobType.PYTHON_BACKTEST)]


def test_post_python_backtest_job_rejects_idempotency_key_with_different_input() -> None:
    with build_api_client() as (client, _):
        tokens = register_user(client, "python-async-conflict@example.com")
        dispatcher = FakeJobDispatcher()
        app.dependency_overrides[get_job_dispatcher] = lambda: dispatcher
        headers = {
            **auth_headers(tokens),
            "Idempotency-Key": "python-async-conflict-001",
        }

        first_response = client.post(
            "/api/v1/backtests/python/runs",
            headers=headers,
            json=python_job_payload(),
        )
        changed_payload = python_job_payload()
        changed_payload["name"] = "不同的研究输入"
        conflict_response = client.post(
            "/api/v1/backtests/python/runs",
            headers=headers,
            json=changed_payload,
        )

    assert first_response.status_code == 202
    assert conflict_response.status_code == 409
    assert "相同 Idempotency-Key" in conflict_response.json()["detail"]


def test_post_python_backtest_job_preserves_failed_run_when_queue_is_unavailable() -> None:
    with build_api_client() as (client, _):
        tokens = register_user(client, "python-async-queue-failure@example.com")
        app.dependency_overrides[get_job_dispatcher] = lambda: FailingJobDispatcher()

        create_response = client.post(
            "/api/v1/backtests/python/runs",
            headers=auth_headers(tokens),
            json=python_job_payload(),
        )
        job_id = create_response.json()["detail"]["job_id"]
        detail_response = client.get(
            f"/api/v1/jobs/{job_id}",
            headers=auth_headers(tokens),
        )

    assert create_response.status_code == 503
    assert detail_response.status_code == 200
    assert detail_response.json()["status"] == "failed"
    assert detail_response.json()["error_code"] == "research_queue_unavailable"


def test_python_backtest_job_executes_and_exposes_persisted_result() -> None:
    with build_api_client() as (client, session_local):
        seed_backtest_fixture(session_local, create_run=False)
        tokens = register_user(client, "python-async-execute@example.com")
        dispatcher = FakeJobDispatcher()
        app.dependency_overrides[get_job_dispatcher] = lambda: dispatcher

        create_response = client.post(
            "/api/v1/backtests/python/runs",
            headers=auth_headers(tokens),
            json=python_job_payload(),
        )
        job_id = create_response.json()["id"]
        with session_local() as db:
            executed_job = execute_research_job(db, job_id)

        detail_response = client.get(
            f"/api/v1/jobs/{job_id}",
            headers=auth_headers(tokens),
        )

    assert create_response.status_code == 202
    assert executed_job is not None
    assert executed_job.status == "succeeded"
    assert detail_response.status_code == 200
    payload = detail_response.json()
    assert payload["status"] == "succeeded"
    assert payload["progress"] == 100
    assert payload["result"]["engine"] == "python_research_v1"
    assert payload["result"]["metrics"]["trade_count"] >= 1
    assert payload["steps"][0]["status"] == "succeeded"
    assert payload["steps"][0]["progress"] == 100


def test_python_backtest_job_persists_validation_failure() -> None:
    with build_api_client() as (client, session_local):
        tokens = register_user(client, "python-async-validation-failure@example.com")
        dispatcher = FakeJobDispatcher()
        app.dependency_overrides[get_job_dispatcher] = lambda: dispatcher
        invalid_payload = python_job_payload()
        invalid_payload["code"] = "def broken(:\n    pass"

        create_response = client.post(
            "/api/v1/backtests/python/runs",
            headers=auth_headers(tokens),
            json=invalid_payload,
        )
        job_id = create_response.json()["id"]
        with session_local() as db:
            failed_job = execute_research_job(db, job_id)

    assert create_response.status_code == 202
    assert failed_job is not None
    assert failed_job.status == "failed"
    assert failed_job.error_code == "invalid_research_input"
    assert failed_job.finished_at is not None
    assert failed_job.steps[0].status == "failed"


def test_stale_research_job_retries_once_then_times_out() -> None:
    with build_api_client() as (client, session_local):
        tokens = register_user(client, "python-stale-recovery@example.com")
        dispatcher = FakeJobDispatcher()
        app.dependency_overrides[get_job_dispatcher] = lambda: dispatcher
        create_response = client.post(
            "/api/v1/backtests/python/runs",
            headers=auth_headers(tokens),
            json=python_job_payload(),
        )
        job_id = create_response.json()["id"]

        with session_local() as db:
            first_attempt = claim_job(db, job_id)
            assert first_attempt is not None
            first_attempt.heartbeat_at = now_china() - timedelta(minutes=10)
            db.commit()
            recovery = recover_stale_jobs(
                db,
                stale_before=now_china() - timedelta(minutes=5),
            )
            db.commit()
            assert [job.id for job in recovery.requeued] == [job_id]

            retried_job = db.get(JobRun, job_id)
            assert retried_job is not None
            assert retried_job.status == "queued"
            assert retried_job.celery_task_id is None
            assert retried_job.steps[0].status == "timed_out"

            second_attempt = claim_job(db, job_id)
            assert second_attempt is not None
            second_attempt.heartbeat_at = now_china() - timedelta(minutes=10)
            db.commit()
            final_recovery = recover_stale_jobs(
                db,
                stale_before=now_china() - timedelta(minutes=5),
            )
            db.commit()

            timed_out_job = db.get(JobRun, job_id)

    assert create_response.status_code == 202
    assert final_recovery.requeued == []
    assert [job.id for job in final_recovery.timed_out] == [job_id]
    assert timed_out_job is not None
    assert timed_out_job.status == "timed_out"
    assert timed_out_job.error_code == "stale_worker_timeout"
    assert len(timed_out_job.steps) == 2
    assert all(step.status == "timed_out" for step in timed_out_job.steps)


def test_job_list_and_cancel_are_scoped_to_current_user() -> None:
    with build_api_client() as (client, _):
        owner_tokens = register_user(client, "python-job-owner@example.com")
        other_tokens = register_user(client, "python-job-other@example.com")
        dispatcher = FakeJobDispatcher()
        app.dependency_overrides[get_job_dispatcher] = lambda: dispatcher

        create_response = client.post(
            "/api/v1/backtests/python/runs",
            headers=auth_headers(owner_tokens),
            json=python_job_payload(),
        )
        job_id = create_response.json()["id"]
        other_detail_response = client.get(
            f"/api/v1/jobs/{job_id}",
            headers=auth_headers(other_tokens),
        )
        list_response = client.get(
            "/api/v1/jobs",
            headers=auth_headers(owner_tokens),
            params={"status": "queued"},
        )
        cancel_response = client.post(
            f"/api/v1/jobs/{job_id}/cancel",
            headers=auth_headers(owner_tokens),
        )

    assert create_response.status_code == 202
    assert other_detail_response.status_code == 404
    assert list_response.status_code == 200
    assert [item["id"] for item in list_response.json()] == [job_id]
    assert cancel_response.status_code == 200
    assert cancel_response.json()["status"] == "cancelled"
    assert dispatcher.cancelled == [f"task-{job_id}"]


def python_job_payload() -> dict[str, object]:
    return {
        "name": "Python 异步动量验证",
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
    }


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
