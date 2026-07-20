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
from app.models import DailyBarRecord, DataProviderRecord, Signal, Strategy, StrategyRun
from app.services.strategy_signals import run_strategy_version, seed_default_strategies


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


def seed_strategy_signal(session_local: sessionmaker[Session]) -> str:
    with session_local() as db:
        provider = DataProviderRecord(
            code="strategy-api-fixture",
            name="策略 API 测试数据",
            provider_type="fixture",
            config={},
            is_active=True,
        )
        db.add(provider)
        start_day = date(2026, 5, 11)
        for index, close in enumerate(["10.00", "10.10", "10.20", "10.35", "10.60"]):
            close_price = Decimal(close)
            db.add(
                DailyBarRecord(
                    provider=provider,
                    market="CN",
                    symbol="600000.SS",
                    trade_date=start_day + timedelta(days=index),
                    open=close_price,
                    high=close_price,
                    low=close_price,
                    close=close_price,
                    volume=1_000 + index,
                    amount=close_price * Decimal("1000"),
                )
            )
        seed_default_strategies(db)
        run_strategy_version(
            db,
            strategy_code="simple_momentum",
            version="v1",
            market="CN",
            symbols=["600000.SS"],
        )
        db.commit()
        strategy = db.scalar(select(Strategy).where(Strategy.code == "simple_momentum"))
        assert strategy is not None
        return strategy.id


def test_signals_require_authentication() -> None:
    with build_api_client() as (client, _):
        response = client.get("/api/v1/signals")

    assert response.status_code in {401, 403}


def test_strategies_return_current_version_summary() -> None:
    with build_api_client() as (client, session_local):
        seed_strategy_signal(session_local)
        tokens = register_user(client, "strategy-list@example.com")

        response = client.get("/api/v1/strategies", headers=auth_headers(tokens))

    assert response.status_code == 200
    payload = response.json()
    simple_momentum = next(item for item in payload if item["code"] == "simple_momentum")
    assert simple_momentum["name"] == "简单动量"
    assert simple_momentum["is_active"] is True
    assert simple_momentum["current_version"]["version"] == "v1"
    assert simple_momentum["current_version"]["parameters"]["threshold"] == "0.03"


def test_post_python_strategy_persists_source_code_runtime_and_data_items() -> None:
    with build_api_client() as (client, _):
        tokens = register_user(client, "python-strategy-create@example.com")

        response = client.post(
            "/api/v1/strategies/python",
            headers=auth_headers(tokens),
            json={
                "code": "llm_factor_momentum",
                "name": "LLM 因子动量",
                "description": "融合公告情绪与价格动量的 Python 策略。",
                "version": "v1",
                "source_code": "\n".join(
                    [
                        "from wealthquant import data_items, record",
                        "",
                        "def handle_data(context, data):",
                        "    rows = data_items('cn_a_daily_bars', symbol='600000.SS', count=3)",
                        "    record(rows=len(rows))",
                    ]
                ),
                "parameters": {"lookback": 3, "llm_factor": "announcement_sentiment"},
                "data_items": ["cn_a_daily_bars", "llm_announcement_factors"],
            },
        )

        list_response = client.get("/api/v1/strategies", headers=auth_headers(tokens))

    assert response.status_code == 201
    payload = response.json()
    assert payload["code"] == "llm_factor_momentum"
    assert payload["current_version"]["version"] == "v1"
    assert payload["current_version"]["language"] == "python"
    assert payload["current_version"]["runtime"] == "python_research_v1"
    assert payload["current_version"]["lifecycle_status"] == "active"
    assert payload["current_version"]["health_status"] == "blocked"
    assert payload["current_version"]["health_findings"][0]["code"] == (
        "strategy_promotion_missing"
    )
    assert payload["current_version"]["data_items"] == [
        "cn_a_daily_bars",
        "llm_announcement_factors",
    ]
    assert "data_items('cn_a_daily_bars'" in payload["current_version"]["source_code"]
    assert list_response.status_code == 200
    listed = next(item for item in list_response.json() if item["code"] == "llm_factor_momentum")
    assert listed["current_version"]["source_code"] == payload["current_version"]["source_code"]


def test_strategy_versions_return_parameter_snapshots() -> None:
    with build_api_client() as (client, session_local):
        strategy_id = seed_strategy_signal(session_local)
        tokens = register_user(client, "strategy-version@example.com")

        response = client.get(
            f"/api/v1/strategies/{strategy_id}/versions",
            headers=auth_headers(tokens),
        )

    assert response.status_code == 200
    payload = response.json()
    assert payload == [
        {
            "id": payload[0]["id"],
            "strategy_id": strategy_id,
            "version": "v1",
            "parameters": {"lookback": 3, "threshold": "0.03", "expires_days": 5},
            "description": "默认参数快照。",
            "language": "builtin",
            "source_code": None,
            "runtime": "signal_engine_v1",
            "data_items": ["cn_a_daily_bars"],
            "is_active": True,
            "lifecycle_status": "active",
            "lifecycle_version": 0,
            "lifecycle_reason": None,
            "lifecycle_updated_at": None,
            "health_status": "healthy",
            "health_policy_version": "personal-strategy-health-v1",
            "health_findings": [],
            "health_checked_at": payload[0]["health_checked_at"],
            "promotion_status": "not_promoted",
            "promotion_id": None,
            "exploration_research_run_id": None,
            "validation_research_run_id": None,
            "promotion_policy_version": None,
            "promoted_at": None,
            "created_at": payload[0]["created_at"],
        }
    ]


def test_python_strategy_versions_are_user_owned_and_immutable() -> None:
    with build_api_client() as (client, _):
        first = register_user(client, "python-owner-first@example.com")
        second = register_user(client, "python-owner-second@example.com")
        payload = {
            "code": "owned_python_strategy",
            "name": "用户隔离策略",
            "version": "v1",
            "source_code": "def handle_data(context, data):\n    pass",
            "parameters": {"lookback": 20},
            "data_items": ["cn_a_daily_bars"],
        }

        first_create = client.post(
            "/api/v1/strategies/python",
            headers=auth_headers(first),
            json=payload,
        )
        first_retry = client.post(
            "/api/v1/strategies/python",
            headers=auth_headers(first),
            json=payload,
        )
        conflict = client.post(
            "/api/v1/strategies/python",
            headers=auth_headers(first),
            json={**payload, "parameters": {"lookback": 60}},
        )
        second_create = client.post(
            "/api/v1/strategies/python",
            headers=auth_headers(second),
            json=payload,
        )

    assert first_create.status_code == 201
    assert first_retry.status_code == 201
    assert (
        first_retry.json()["current_version"]["id"]
        == first_create.json()["current_version"]["id"]
    )
    assert conflict.status_code == 409
    assert "新的版本号" in conflict.json()["detail"]
    assert second_create.status_code == 201
    assert second_create.json()["id"] != first_create.json()["id"]


def test_private_strategy_signals_and_runs_are_not_visible_to_other_users() -> None:
    with build_api_client() as (client, session_local):
        owner = register_user(client, "private-signal-owner@example.com")
        observer = register_user(client, "private-signal-observer@example.com")
        created = client.post(
            "/api/v1/strategies/python",
            headers=auth_headers(owner),
            json={
                "code": "private_signal_strategy",
                "name": "私有信号策略",
                "version": "v1",
                "source_code": "def handle_data(context, data):\n    pass",
                "parameters": {},
                "data_items": ["cn_a_daily_bars"],
            },
        )
        assert created.status_code == 201
        with session_local() as db:
            strategy = db.scalar(
                select(Strategy).where(Strategy.id == created.json()["id"])
            )
            assert strategy is not None
            version = strategy.versions[0]
            started_at = datetime.now(UTC)
            run = StrategyRun(
                strategy_version=version,
                run_type="manual",
                status="completed",
                universe={"market": "CN", "symbols": ["600000.SS"]},
                start_date=date(2026, 5, 15),
                end_date=date(2026, 5, 15),
                started_at=started_at,
                finished_at=started_at,
                message="私有运行。",
            )
            db.add(run)
            db.flush()
            db.add(
                Signal(
                    strategy_version=version,
                    strategy_run=run,
                    market="CN",
                    symbol="600000.SS",
                    signal_date=date(2026, 5, 15),
                    signal_type="strategy_signal",
                    direction="buy",
                    confidence=Decimal("0.8"),
                    status="reviewed",
                    reason="私有信号。",
                    details={},
                )
            )
            db.commit()

        owner_signals = client.get(
            "/api/v1/signals",
            headers=auth_headers(owner),
        )
        observer_signals = client.get(
            "/api/v1/signals",
            headers=auth_headers(observer),
        )
        observer_runs = client.get(
            "/api/v1/strategy-runs",
            headers=auth_headers(observer),
        )
        owner_overview = client.get(
            "/api/v1/research/overview",
            headers=auth_headers(owner),
        )
        highlighted_overview = client.get(
            "/api/v1/research/overview",
            params={"highlighted_signal_id": owner_signals.json()[0]["id"]},
            headers=auth_headers(owner),
        )
        observer_overview = client.get(
            "/api/v1/research/overview",
            headers=auth_headers(observer),
        )

    assert [item["strategy_code"] for item in owner_signals.json()] == [
        "private_signal_strategy"
    ]
    assert observer_signals.json() == []
    assert observer_runs.json() == []
    assert owner_overview.json()["signals"] == []
    assert [
        item["strategy_code"] for item in highlighted_overview.json()["signals"]
    ] == ["private_signal_strategy"]
    assert observer_overview.json()["signals"] == []
    assert observer_overview.json()["strategy_runs"] == []


def test_python_strategy_lifecycle_requires_health_and_retirement_is_terminal() -> None:
    with build_api_client() as (client, _):
        tokens = register_user(client, "python-lifecycle@example.com")
        created = client.post(
            "/api/v1/strategies/python",
            headers=auth_headers(tokens),
            json={
                "code": "lifecycle_strategy",
                "name": "生命周期策略",
                "version": "v1",
                "source_code": "def handle_data(context, data):\n    pass",
                "parameters": {"lookback": 20},
                "data_items": ["cn_a_daily_bars"],
            },
        )
        strategy = created.json()
        version = strategy["current_version"]
        health = client.post(
            f"/api/v1/strategies/{strategy['id']}/versions/{version['id']}/health-check",
            headers=auth_headers(tokens),
        )
        health_history = client.get(
            f"/api/v1/strategies/{strategy['id']}/versions/{version['id']}/health-checks",
            headers=auth_headers(tokens),
        )
        paused = client.post(
            f"/api/v1/strategies/{strategy['id']}/versions/{version['id']}/lifecycle",
            headers=auth_headers(tokens),
            json={
                "target_status": "paused",
                "reason": "等待完成最新样本外验收。",
                "expected_version": 0,
            },
        )
        stale_update = client.post(
            f"/api/v1/strategies/{strategy['id']}/versions/{version['id']}/lifecycle",
            headers=auth_headers(tokens),
            json={
                "target_status": "retired",
                "reason": "使用旧版本号验证乐观锁。",
                "expected_version": 0,
            },
        )
        resume = client.post(
            f"/api/v1/strategies/{strategy['id']}/versions/{version['id']}/lifecycle",
            headers=auth_headers(tokens),
            json={
                "target_status": "active",
                "reason": "尝试恢复未经晋级的策略。",
                "expected_version": 1,
            },
        )
        retired = client.post(
            f"/api/v1/strategies/{strategy['id']}/versions/{version['id']}/lifecycle",
            headers=auth_headers(tokens),
            json={
                "target_status": "retired",
                "reason": "研究假设已经失效，永久停止使用。",
                "expected_version": 1,
            },
        )
        restore_retired = client.post(
            f"/api/v1/strategies/{strategy['id']}/versions/{version['id']}/lifecycle",
            headers=auth_headers(tokens),
            json={
                "target_status": "active",
                "reason": "退役版本不应允许重新启用。",
                "expected_version": 2,
            },
        )

    assert created.status_code == 201
    assert health.status_code == 200
    assert health.json()["health_status"] == "blocked"
    assert health_history.status_code == 200
    assert len(health_history.json()) == 1
    assert health_history.json()[0]["trigger"] == "manual"
    assert health_history.json()[0]["status"] == "blocked"
    assert health_history.json()[0]["auto_action"] == "none"
    assert paused.status_code == 200
    assert paused.json()["lifecycle_status"] == "paused"
    assert paused.json()["lifecycle_version"] == 1
    assert paused.json()["is_active"] is False
    assert stale_update.status_code == 409
    assert resume.status_code == 400
    assert "healthy" in resume.json()["detail"]
    assert retired.status_code == 200
    assert retired.json()["lifecycle_status"] == "retired"
    assert retired.json()["lifecycle_version"] == 2
    assert restore_retired.status_code == 400
    assert "不能恢复" in restore_retired.json()["detail"]


def test_builtin_strategy_lifecycle_cannot_be_changed_by_user() -> None:
    with build_api_client() as (client, session_local):
        strategy_id = seed_strategy_signal(session_local)
        tokens = register_user(client, "builtin-lifecycle@example.com")
        listed = client.get(
            f"/api/v1/strategies/{strategy_id}/versions",
            headers=auth_headers(tokens),
        ).json()

        response = client.post(
            f"/api/v1/strategies/{strategy_id}/versions/{listed[0]['id']}/lifecycle",
            headers=auth_headers(tokens),
            json={
                "target_status": "paused",
                "reason": "共享内置策略不能由个人修改。",
                "expected_version": 0,
            },
        )

    assert response.status_code == 400
    assert "当前用户" in response.json()["detail"]


def test_signals_support_filters_limit_and_offset() -> None:
    with build_api_client() as (client, session_local):
        seed_strategy_signal(session_local)
        tokens = register_user(client, "strategy-signal@example.com")

        response = client.get(
            "/api/v1/signals",
            headers=auth_headers(tokens),
            params={
                "market": "CN",
                "symbol": "600000.SS",
                "status": "active",
                "direction": "buy",
                "strategy_code": "simple_momentum",
                "limit": 1,
                "offset": 0,
            },
        )

    assert response.status_code == 200
    payload = response.json()
    assert len(payload) == 1
    assert payload[0]["market"] == "CN"
    assert payload[0]["symbol"] == "600000.SS"
    assert payload[0]["status"] == "active"
    assert payload[0]["direction"] == "buy"
    assert payload[0]["strategy_code"] == "simple_momentum"
    assert payload[0]["reason"]


def test_signals_support_exact_signal_id_filter() -> None:
    with build_api_client() as (client, session_local):
        seed_strategy_signal(session_local)
        with session_local() as db:
            signal = db.scalar(select(Signal))
            assert signal is not None
            signal_id = signal.id
        tokens = register_user(client, "strategy-signal-id@example.com")

        response = client.get(
            "/api/v1/signals",
            headers=auth_headers(tokens),
            params={"id": signal_id, "limit": 1},
        )

    assert response.status_code == 200
    payload = response.json()
    assert [item["id"] for item in payload] == [signal_id]
    assert payload[0]["symbol"] == "600000.SS"


def test_strategy_runs_return_status_and_message() -> None:
    with build_api_client() as (client, session_local):
        seed_strategy_signal(session_local)
        tokens = register_user(client, "strategy-run@example.com")

        response = client.get(
            "/api/v1/strategy-runs",
            headers=auth_headers(tokens),
            params={"strategy_code": "simple_momentum", "limit": 10, "offset": 0},
        )

    assert response.status_code == 200
    payload = response.json()
    assert len(payload) == 1
    assert payload[0]["strategy_code"] == "simple_momentum"
    assert payload[0]["run_type"] == "manual"
    assert payload[0]["status"] == "completed"
    assert payload[0]["message"] == "created_or_updated_signals=1"
