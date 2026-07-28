from __future__ import annotations

import hashlib
from collections.abc import Generator
from contextlib import contextmanager
from datetime import datetime, time, timedelta
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, delete, select, update
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.application.data_products import (
    create_pipeline_run_use_case,
    execute_pipeline_run_use_case,
    query_pipeline_lineage,
)
from app.artifacts.storage import LocalObjectStorage
from app.core.config import Settings
from app.core.time import CHINA_TZ, now_china
from app.db.base import Base
from app.db.session import get_db
from app.main import app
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
    Market,
    Portfolio,
    Position,
    TargetPortfolio,
    TargetPosition,
    User,
)
from app.schemas.data_products import DataPipelineRunCreate


@contextmanager
def build_api_client() -> Generator[
    tuple[TestClient, sessionmaker[Session]],
    None,
    None,
]:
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


def register(client: TestClient, email: str) -> dict[str, object]:
    response = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "SecurePass123!",
            "display_name": "组合风险测试用户",
        },
    )
    assert response.status_code == 201
    return response.json()


def headers(tokens: dict[str, object]) -> dict[str, str]:
    return {"Authorization": f"Bearer {tokens['access_token']}"}


def seed_risk_portfolio(
    client: TestClient,
    session_local: sessionmaker[Session],
    tokens: dict[str, object],
    *,
    email: str,
) -> str:
    response = client.post(
        "/api/v1/portfolios",
        headers=headers(tokens),
        json={
            "name": "协方差风险组合",
            "account_name": "人民币现金账户",
            "base_currency": "CNY",
            "initial_cash": "50000",
        },
    )
    assert response.status_code == 201
    portfolio_id = response.json()["portfolio"]["id"]
    as_of = now_china().date()

    with session_local() as db:
        user = db.scalar(select(User).where(User.email == email))
        portfolio = db.get(Portfolio, portfolio_id)
        account = db.scalar(select(Account).where(Account.portfolio_id == portfolio_id))
        assert user is not None
        assert portfolio is not None
        assert account is not None
        market = Market(
            code="CN",
            name="中国内地",
            currency="CNY",
            timezone="Asia/Shanghai",
        )
        exchange = Exchange(code="SSE", name="上海证券交易所", market=market)
        first = Instrument(
            market=market,
            exchange=exchange,
            symbol="510300.SH",
            name="沪深300ETF",
            instrument_type="etf",
            lot_size=100,
            tick_size="0.001",
            listing_status="listed",
        )
        second = Instrument(
            market=market,
            exchange=exchange,
            symbol="510500.SH",
            name="中证500ETF",
            instrument_type="etf",
            lot_size=100,
            tick_size="0.001",
            listing_status="listed",
        )
        provider = DataProviderRecord(
            code="risk-fixture",
            name="风险行情测试源",
            provider_type="file",
            config={},
            is_active=True,
        )
        db.add_all([market, exchange, first, second, provider])
        db.flush()
        db.add_all(
            [
                Position(
                    portfolio=portfolio,
                    account=account,
                    instrument=first,
                    market="CN",
                    symbol=first.symbol,
                    quantity=Decimal("1000"),
                    available_quantity=Decimal("1000"),
                    average_cost=Decimal("100"),
                    last_price=Decimal("115"),
                    market_value=Decimal("115000"),
                    industry="宽基指数",
                ),
                Position(
                    portfolio=portfolio,
                    account=account,
                    instrument=second,
                    market="CN",
                    symbol=second.symbol,
                    quantity=Decimal("800"),
                    available_quantity=Decimal("800"),
                    average_cost=Decimal("80"),
                    last_price=Decimal("90"),
                    market_value=Decimal("72000"),
                    industry="宽基指数",
                ),
            ]
        )
        known_at = datetime.combine(as_of, time.min, tzinfo=CHINA_TZ)
        for index in range(181):
            trade_date = as_of - timedelta(days=180 - index)
            first_price = (
                Decimal("100")
                + Decimal(index) * Decimal("0.10")
                + Decimal(index % 7) * Decimal("0.07")
            )
            second_price = (
                Decimal("80")
                + Decimal(index) * Decimal("0.06")
                + Decimal(index % 11) * Decimal("0.09")
            )
            for instrument, price in (
                (first, first_price),
                (second, second_price),
            ):
                if instrument is second and index >= 40 and index % 10 == 5:
                    continue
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
                        volume=100000,
                        amount=price * Decimal("100000"),
                    )
                )
                source_hash = hashlib.sha256(
                    f"{instrument.symbol}:{trade_date.isoformat()}".encode()
                ).hexdigest()
                db.add(
                    AdjustmentFactorRecord(
                        provider=provider,
                        instrument=instrument,
                        market="CN",
                        symbol=instrument.symbol,
                        trade_date=trade_date,
                        adj_factor=Decimal("1"),
                        source_hash=source_hash,
                        known_at=known_at,
                        ingested_at=known_at,
                    )
                )
        db.commit()
    return portfolio_id


def test_risk_snapshot_is_reproducible_private_and_audited() -> None:
    with build_api_client() as (client, session_local):
        owner_email = "risk-snapshot-owner@example.com"
        owner = register(client, owner_email)
        viewer = register(client, "risk-snapshot-viewer@example.com")
        portfolio_id = seed_risk_portfolio(
            client,
            session_local,
            owner,
            email=owner_email,
        )
        with session_local() as db:
            instruments = list(db.scalars(select(Instrument).order_by(Instrument.symbol)))
            target = TargetPortfolio(
                user_id=db.scalar(select(User.id).where(User.email == owner_email)),
                portfolio_id=portfolio_id,
                name="风险目标",
                version=1,
                as_of=now_china().date(),
                status="active",
                source_type="manual",
                cash_target_weight=Decimal("0.10"),
                input_snapshot={},
            )
            target.positions = [
                TargetPosition(
                    instrument=instrument,
                    market="CN",
                    symbol=instrument.symbol,
                    target_weight=weight,
                )
                for instrument, weight in zip(
                    instruments,
                    (Decimal("0.50"), Decimal("0.40")),
                    strict=True,
                )
            ]
            db.add(target)
            account = db.scalar(
                select(Account).where(Account.portfolio_id == portfolio_id)
            )
            assert account is not None
            action = CorporateAction(
                instrument=instruments[0],
                action_type="dividend_and_stock",
                provider_code="test-provider",
                source_event_id="risk-lineage-dividend",
                source_hash="c" * 64,
                ex_date=now_china().date(),
                record_date=now_china().date(),
                payable_date=now_china().date(),
                effective_at=now_china(),
                known_at=now_china(),
                ingested_at=now_china(),
                status="implemented",
                terms={"cash_dividend_after_tax_per_share": "0.1"},
            )
            db.add(action)
            db.flush()
            entitlement = CorporateActionEntitlement(
                user_id=target.user_id,
                portfolio_id=portfolio_id,
                account_id=account.id,
                corporate_action_id=action.id,
                instrument_id=instruments[0].id,
                provider_code=action.provider_code,
                source_event_id=action.source_event_id,
                source_hash=action.source_hash,
                action_type=action.action_type,
                record_date=now_china().date(),
                ex_date=now_china().date(),
                payable_date=now_china().date(),
                currency="CNY",
                execution_mode="simulated",
                status="accrued",
                quantity_basis=Decimal("100"),
                gross_cash_amount=Decimal("10"),
                estimated_tax_amount=Decimal("0"),
                net_cash_amount=Decimal("10"),
                share_quantity=Decimal("0"),
                price_adjustment_policy="raw_prices_with_explicit_cashflows",
                input_hash="d" * 64,
                terms={},
                evidence={},
            )
            db.add(entitlement)
            db.flush()
            event = CorporateActionLedgerEvent(
                entitlement_id=entitlement.id,
                event_type="cash_accrual",
                effective_date=now_china().date(),
                quantity_delta=Decimal("0"),
                cash_delta=Decimal("10"),
                input_hash="e" * 64,
                evidence={},
                applied_at=now_china(),
            )
            db.add(event)
            db.commit()
            target_id = target.id
            corporate_action_event_id = event.id
        payload = {
            "portfolio_id": portfolio_id,
            "target_portfolio_id": target_id,
            "as_of": now_china().date().isoformat(),
            "lookback_days": 140,
            "minimum_observations": 140,
        }

        first = client.post(
            "/api/v1/risk/snapshots",
            headers=headers(owner),
            json=payload,
        )
        repeated = client.post(
            "/api/v1/risk/snapshots",
            headers=headers(owner),
            json=payload,
        )

        assert first.status_code == 201
        assert repeated.status_code == 201
        result = first.json()
        assert result["id"] == repeated.json()["id"]
        assert result["status"] == "ready"
        assert result["target_portfolio_id"] == target_id
        assert result["dataset_snapshot_id"] is None
        assert result["dataset_release_id"] is None
        assert result["dataset_read_mode"] == "legacy_hot_projection"
        assert (
            result["data_lineage"]["daily_bar_dataset"]["read_mode"]
            == "legacy_hot_projection"
        )
        assert result["data_lineage"]["target_portfolio_id"] == target_id
        assert result["model_version"] == "pypfopt-ledoit-wolf-base-currency-v2"
        assert result["observation_count"] == 140
        assert Decimal(result["annualized_volatility"]) > 0
        assert Decimal(result["daily_var_95"]) > 0
        historical_tail = result["historical_tail_risk"]
        assert historical_tail["model_version"] == ("fixed-weight-historical-simulation-95-v1")
        assert historical_tail["current"]["observation_count"] == 140
        assert historical_tail["current"]["tail_observation_count"] == 8
        assert (
            historical_tail["current"]["historical_expected_shortfall_95"]
            >= historical_tail["current"]["historical_var_95"]
        )
        assert len(historical_tail["current"]["scenarios"]) == 5
        assert historical_tail["target"] is not None
        assert historical_tail["target"]["observation_count"] == 140
        forward_scenarios = result["forward_scenario_risk"]
        assert forward_scenarios["model_version"] == (
            "student-t-and-block-bootstrap-forward-scenarios-v1"
        )
        assert forward_scenarios["current"]["horizon_days"] == 20
        assert forward_scenarios["current"]["total_path_count"] == 20_000
        assert {engine["engine"] for engine in forward_scenarios["current"]["engines"]} == {
            "student_t",
            "moving_block_bootstrap",
        }
        assert (
            forward_scenarios["current"]["conservative"]["expected_shortfall_99"]
            >= forward_scenarios["current"]["conservative"]["expected_shortfall_95"]
        )
        assert forward_scenarios["target"] is not None
        assert forward_scenarios["current"]["seed"] != forward_scenarios["target"]["seed"]
        assert len(result["contributions"]) == 2
        assert len(result["data_lineage"]["daily_bar_ids"]) == 282
        assert len(result["data_lineage"]["adjustment_factor_ids"]) == 282
        corporate_action_state = result["data_lineage"]["corporate_action_state"]
        assert corporate_action_state["ledger_event_ids"] == [
            corporate_action_event_id
        ]
        assert corporate_action_state["pending_entitlement_ids"] == [
            entitlement.id
        ]

        owner_list = client.get(
            f"/api/v1/risk/snapshots?portfolio_id={portfolio_id}",
            headers=headers(owner),
        )
        viewer_list = client.get(
            "/api/v1/risk/snapshots",
            headers=headers(viewer),
        )
        assert [item["id"] for item in owner_list.json()] == [result["id"]]
        assert viewer_list.json() == []

        with session_local() as db:
            audit = db.scalar(
                select(AuditLog).where(
                    AuditLog.action == "risk.snapshot_created",
                    AuditLog.entity_id == result["id"],
                )
            )
            assert audit is not None


def test_risk_snapshot_reads_production_dataset_and_registers_consumer(
    tmp_path,
    monkeypatch,
) -> None:
    with build_api_client() as (client, session_local):
        email = "risk-production-snapshot@example.com"
        owner = register(client, email)
        portfolio_id = seed_risk_portfolio(
            client,
            session_local,
            owner,
            email=email,
        )
        as_of = now_china().date()
        settings = Settings(artifact_local_root=str(tmp_path))
        monkeypatch.setattr(
            "app.services.risk_analytics.get_settings",
            lambda: settings,
        )
        with session_local() as db:
            user_id = db.scalar(select(User.id).where(User.email == email))
            assert user_id is not None
            run = create_pipeline_run_use_case(
                db,
                product_code="cn_a_daily_bars",
                payload=DataPipelineRunCreate(
                    start=as_of - timedelta(days=180),
                    end=as_of,
                    release_alias="production",
                ),
                user_id=user_id,
                idempotency_key="risk-production-snapshot",
            )
            snapshot = execute_pipeline_run_use_case(
                db,
                pipeline_run_id=run.id,
                settings=settings,
                storage=LocalObjectStorage(str(tmp_path)),
            )
            assert snapshot is not None
            db.commit()
            pipeline_run_id = run.id
            snapshot_id = snapshot.id

        response = client.post(
            "/api/v1/risk/snapshots",
            headers=headers(owner),
            json={
                "portfolio_id": portfolio_id,
                "dataset_snapshot_id": snapshot_id,
                "as_of": as_of.isoformat(),
                "lookback_days": 60,
                "minimum_observations": 60,
            },
        )

        assert response.status_code == 201, response.json()
        result = response.json()
        assert result["dataset_snapshot_id"] == snapshot_id
        assert result["dataset_release_id"] is not None
        assert result["dataset_read_mode"] == "dataset_snapshot"
        dataset_lineage = result["data_lineage"]["daily_bar_dataset"]
        assert dataset_lineage["dual_read_status"] == "matched"
        assert dataset_lineage["query_engines"] == ["duckdb-parquet"]
        assert dataset_lineage["snapshot_rows_sha256"] == dataset_lineage[
            "legacy_rows_sha256"
        ]

        with session_local() as db:
            lineage = query_pipeline_lineage(db, pipeline_run_id=pipeline_run_id)
        risk_consumers = [
            consumer
            for consumer in lineage.consumers
            if consumer.consumer_type == "risk_snapshot"
        ]
        assert len(risk_consumers) == 1
        assert risk_consumers[0].consumer_id == result["id"]
        assert risk_consumers[0].status == result["status"]

        with session_local() as db:
            hot_bar = db.scalar(
                select(DailyBarRecord).where(
                    DailyBarRecord.instrument_id.is_not(None),
                    DailyBarRecord.trade_date == as_of,
                )
            )
            assert hot_bar is not None
            hot_bar.close += Decimal("1")
            db.commit()
        mismatch = client.post(
            "/api/v1/risk/snapshots",
            headers=headers(owner),
            json={
                "portfolio_id": portfolio_id,
                "dataset_snapshot_id": snapshot_id,
                "as_of": as_of.isoformat(),
                "lookback_days": 60,
                "minimum_observations": 60,
            },
        )
        assert mismatch.status_code == 400
        assert "失败关闭" in mismatch.json()["detail"]


def test_incomplete_adjustment_factors_create_review_only_snapshot() -> None:
    with build_api_client() as (client, session_local):
        email = "risk-snapshot-review@example.com"
        owner = register(client, email)
        portfolio_id = seed_risk_portfolio(
            client,
            session_local,
            owner,
            email=email,
        )
        with session_local() as db:
            db.execute(
                delete(AdjustmentFactorRecord).where(
                    AdjustmentFactorRecord.symbol == "510300.SH",
                    AdjustmentFactorRecord.trade_date == now_china().date(),
                )
            )
            db.execute(
                update(AdjustmentFactorRecord)
                .where(
                    AdjustmentFactorRecord.symbol == "510500.SH",
                    AdjustmentFactorRecord.trade_date == now_china().date(),
                )
                .values(adj_factor=Decimal("0"))
            )
            db.commit()

        response = client.post(
            "/api/v1/risk/snapshots",
            headers=headers(owner),
            json={
                "portfolio_id": portfolio_id,
                "as_of": now_china().date().isoformat(),
                "lookback_days": 140,
                "minimum_observations": 120,
            },
        )

        assert response.status_code == 201
        result = response.json()
        assert result["status"] == "review"
        assert {finding["code"] for finding in result["findings"]} == {
            "invalid_adjustment_factor_fallback",
            "unadjusted_price_fallback",
        }


def test_historical_snapshot_is_rejected_without_position_history() -> None:
    with build_api_client() as (client, session_local):
        email = "risk-snapshot-history@example.com"
        owner = register(client, email)
        portfolio_id = seed_risk_portfolio(
            client,
            session_local,
            owner,
            email=email,
        )

        response = client.post(
            "/api/v1/risk/snapshots",
            headers=headers(owner),
            json={
                "portfolio_id": portfolio_id,
                "as_of": (now_china().date() - timedelta(days=1)).isoformat(),
            },
        )

        assert response.status_code == 400
        assert "只能生成当日" in response.json()["detail"]


def test_cross_currency_risk_uses_base_currency_prices_and_fx_lineage() -> None:
    with build_api_client() as (client, session_local):
        email = "risk-snapshot-fx@example.com"
        owner = register(client, email)
        portfolio_id = seed_risk_portfolio(
            client,
            session_local,
            owner,
            email=email,
        )
        as_of = now_china().date()
        with session_local() as db:
            portfolio = db.get(Portfolio, portfolio_id)
            provider = db.scalar(
                select(DataProviderRecord).where(DataProviderRecord.code == "risk-fixture")
            )
            assert portfolio is not None
            assert provider is not None
            market = Market(
                code="US",
                name="美国",
                currency="USD",
                timezone="America/New_York",
            )
            exchange = Exchange(
                code="NASDAQ",
                name="纳斯达克",
                market=market,
            )
            instrument = Instrument(
                market=market,
                exchange=exchange,
                symbol="AAPL.US",
                name="Apple",
                instrument_type="stock",
                lot_size=1,
                tick_size="0.01",
                listing_status="listed",
            )
            account = Account(
                portfolio=portfolio,
                name="美元风险账户",
                account_type="simulated",
                currency="USD",
                cash_balance=Decimal("1000"),
                available_cash=Decimal("1000"),
            )
            position = Position(
                portfolio=portfolio,
                account=account,
                instrument=instrument,
                market="US",
                symbol=instrument.symbol,
                quantity=Decimal("100"),
                available_quantity=Decimal("100"),
                average_cost=Decimal("150"),
                last_price=Decimal("180"),
                market_value=Decimal("18000"),
                industry="信息技术",
            )
            db.add_all([market, exchange, instrument, account, position])
            db.flush()
            known_at = datetime.combine(as_of, time.min, tzinfo=CHINA_TZ)
            for index in range(181):
                trade_date = as_of - timedelta(days=180 - index)
                price = (
                    Decimal("150")
                    + Decimal(index) * Decimal("0.15")
                    + Decimal(index % 9) * Decimal("0.08")
                )
                db.add(
                    DailyBarRecord(
                        provider=provider,
                        instrument=instrument,
                        market="US",
                        symbol=instrument.symbol,
                        trade_date=trade_date,
                        open=price,
                        high=price,
                        low=price,
                        close=price,
                        volume=200000,
                        amount=price * Decimal("200000"),
                    )
                )
                db.add(
                    AdjustmentFactorRecord(
                        provider=provider,
                        instrument=instrument,
                        market="US",
                        symbol=instrument.symbol,
                        trade_date=trade_date,
                        adj_factor=Decimal("1"),
                        source_hash=hashlib.sha256(
                            f"{instrument.symbol}:{trade_date.isoformat()}".encode()
                        ).hexdigest(),
                        known_at=known_at,
                        ingested_at=known_at,
                    )
                )
                rate = Decimal("7.0000") + Decimal(index) * Decimal("0.0005")
                db.add(
                    FxRateRecord(
                        provider=provider,
                        base_currency="USD",
                        quote_currency="CNY",
                        rate_date=trade_date,
                        rate=rate,
                        source_reference="跨币种风险测试汇率",
                        source_hash=hashlib.sha256(
                            f"USD/CNY:{trade_date.isoformat()}:{rate}".encode()
                        ).hexdigest(),
                        known_at=known_at,
                        ingested_at=known_at,
                        created_at=known_at,
                    )
                )
            db.add(
                DataSourceSelection(
                    dataset="global_fx_rates",
                    market=None,
                    provider_code=provider.code,
                    priority=10,
                    is_enabled=True,
                    purpose="primary",
                    config={},
                    notes="跨币种风险测试数据源",
                )
            )
            db.commit()
            instrument_id = instrument.id

        response = client.post(
            "/api/v1/risk/snapshots",
            headers=headers(owner),
            json={
                "portfolio_id": portfolio_id,
                "as_of": as_of.isoformat(),
                "lookback_days": 140,
                "minimum_observations": 120,
            },
        )

        assert response.status_code == 201
        result = response.json()
        assert result["status"] == "ready"
        assert result["model_version"] == ("pypfopt-ledoit-wolf-base-currency-v2")
        assert result["data_lineage"]["base_currency"] == "CNY"
        assert result["data_lineage"]["price_matrix_currency"] == "CNY"
        assert result["historical_tail_risk"]["current"]["observation_count"] == 140
        assert result["historical_tail_risk"]["target"] is None
        assert result["forward_scenario_risk"]["current"]["horizon_days"] == 20
        assert result["forward_scenario_risk"]["target"] is None
        assert result["data_lineage"]["fx_max_age_days"] == 7
        assert len(result["data_lineage"]["fx_rate_record_ids"]) == 141
        fx_history = result["data_lineage"]["fx_histories"][0]
        assert fx_history["currency"] == "USD"
        assert fx_history["base_currency"] == "CNY"
        assert fx_history["conversion_method"] == "direct"
        assert fx_history["target_date_count"] == 141
        usd_holding = next(
            holding for holding in result["holdings"] if holding["instrument_id"] == instrument_id
        )
        assert usd_holding["currency"] == "USD"
        assert Decimal(usd_holding["fx_rate"]) > Decimal("7")
        assert Decimal(usd_holding["market_value"]) == (
            Decimal(usd_holding["market_value_local"]) * Decimal(usd_holding["fx_rate"])
        )
        usd_cash = next(
            row for row in result["data_lineage"]["cash_by_account"] if row["currency"] == "USD"
        )
        assert Decimal(usd_cash["cash_balance_base"]) == (
            Decimal("1000") * Decimal(usd_cash["fx_rate"])
        )


def test_cross_currency_risk_fails_closed_without_fx_history() -> None:
    with build_api_client() as (client, session_local):
        email = "risk-snapshot-missing-fx@example.com"
        owner = register(client, email)
        portfolio_id = seed_risk_portfolio(
            client,
            session_local,
            owner,
            email=email,
        )
        with session_local() as db:
            portfolio = db.get(Portfolio, portfolio_id)
            assert portfolio is not None
            db.add(
                Account(
                    portfolio=portfolio,
                    name="缺汇率美元账户",
                    account_type="simulated",
                    currency="USD",
                    cash_balance=Decimal("1000"),
                    available_cash=Decimal("1000"),
                )
            )
            db.commit()

        response = client.post(
            "/api/v1/risk/snapshots",
            headers=headers(owner),
            json={
                "portfolio_id": portfolio_id,
                "as_of": now_china().date().isoformat(),
                "lookback_days": 140,
                "minimum_observations": 120,
            },
        )

        assert response.status_code == 400
        assert "尚未为外汇行情选择" in response.json()["detail"]
