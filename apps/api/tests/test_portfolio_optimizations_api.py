from datetime import timedelta
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.core.time import now_china
from app.models import (
    Account,
    AuditLog,
    Exchange,
    Instrument,
    Market,
    Portfolio,
    PortfolioOptimizationRun,
    RiskSnapshot,
    TargetPortfolio,
    TargetPosition,
    User,
)
from app.services.policy import ensure_default_investment_policy
from app.services.risk_budget import ensure_default_risk_budget
from tests.test_risk_analytics_api import build_api_client, headers, register


def _seed_optimization_case(
    client: TestClient,
    session_local: sessionmaker[Session],
    tokens: dict[str, object],
    *,
    email: str,
) -> tuple[str, str, str]:
    response = client.post(
        "/api/v1/portfolios",
        headers=headers(tokens),
        json={
            "name": "组合优化测试",
            "account_name": "人民币账户",
            "base_currency": "CNY",
            "initial_cash": "100000",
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
        instruments = [
            Instrument(
                market=market,
                exchange=exchange,
                symbol=symbol,
                name=name,
                instrument_type="etf",
                lot_size=100,
                tick_size="0.001",
                listing_status="listed",
            )
            for symbol, name in (
                ("510300.SH", "沪深300ETF"),
                ("510500.SH", "中证500ETF"),
                ("512100.SH", "中证1000ETF"),
            )
        ]
        db.add_all([market, exchange, *instruments])
        db.flush()
        policy = ensure_default_investment_policy(
            db,
            user_id=user.id,
            portfolio_id=portfolio_id,
            effective_from=as_of,
        )
        risk_budget = ensure_default_risk_budget(
            db,
            user_id=user.id,
            portfolio_id=portfolio_id,
            effective_from=as_of,
        )
        target = TargetPortfolio(
            user_id=user.id,
            portfolio=portfolio,
            investment_policy=policy,
            risk_budget=risk_budget,
            name="优化基准",
            version=1,
            as_of=as_of,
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
                currency="CNY",
                target_weight=Decimal("0.30"),
            )
            for instrument in instruments
        ]
        db.add(target)
        db.flush()
        covariance_values = (
            (0.04, 0.01, 0.005),
            (0.01, 0.09, 0.008),
            (0.005, 0.008, 0.16),
        )
        covariance = {
            row.id: {
                column.id: covariance_values[row_index][column_index]
                for column_index, column in enumerate(instruments)
            }
            for row_index, row in enumerate(instruments)
        }
        snapshot = RiskSnapshot(
            user_id=user.id,
            portfolio_id=portfolio_id,
            target_portfolio_id=target.id,
            as_of=as_of,
            window_start=as_of - timedelta(days=120),
            window_end=as_of,
            lookback_days=120,
            minimum_observations=60,
            observation_count=100,
            model_version="pypfopt-ledoit-wolf-base-currency-v2",
            status="ready",
            input_hash="a" * 64,
            total_equity=Decimal("100000"),
            annualized_volatility=Decimal("0.20"),
            daily_var_95=Decimal("1000"),
            daily_expected_shortfall_95=Decimal("1200"),
            concentration_hhi=Decimal("0.27"),
            covariance=covariance,
            correlation=covariance,
            data_lineage={"account_ids": [account.id]},
        )
        db.add(snapshot)
        db.commit()
        return portfolio_id, target.id, snapshot.id


def _optimization_payload(
    *,
    portfolio_id: str,
    target_id: str,
    snapshot_id: str,
    idempotency_key: str,
    max_asset_weight: str = "0.35",
) -> dict[str, object]:
    return {
        "portfolio_id": portfolio_id,
        "source_target_portfolio_id": target_id,
        "risk_snapshot_id": snapshot_id,
        "max_turnover": "0.15",
        "max_asset_weight": max_asset_weight,
        "l2_gamma": "0.05",
        "preserve_industry_exposure": False,
        "preserve_factor_exposure": False,
        "idempotency_key": idempotency_key,
    }


def test_optimization_candidate_is_private_idempotent_and_adoptable() -> None:
    with build_api_client() as (client, session_local):
        owner_email = "optimizer-owner@example.com"
        owner = register(client, owner_email)
        viewer = register(client, "optimizer-viewer@example.com")
        portfolio_id, target_id, snapshot_id = _seed_optimization_case(
            client,
            session_local,
            owner,
            email=owner_email,
        )
        payload = _optimization_payload(
            portfolio_id=portfolio_id,
            target_id=target_id,
            snapshot_id=snapshot_id,
            idempotency_key="optimization-case-001",
        )

        first = client.post(
            "/api/v1/portfolio-optimizations",
            headers=headers(owner),
            json=payload,
        )
        repeated = client.post(
            "/api/v1/portfolio-optimizations",
            headers=headers(owner),
            json=payload,
        )

        assert first.status_code == 201
        assert repeated.status_code == 201
        run = first.json()
        assert repeated.json()["id"] == run["id"]
        assert run["status"] == "ready"
        assert run["decision_status"] == "pending"
        assert run["model_version"] == "pypfopt-constrained-minimum-variance-v1"
        assert len(run["candidate_weights"]) == 3
        assert Decimal(str(run["metrics"]["estimated_turnover"])) <= Decimal("0.15")
        assert (
            Decimal(str(run["metrics"]["after_annualized_volatility"]))
            < Decimal(str(run["metrics"]["before_annualized_volatility"]))
        )

        owner_list = client.get(
            f"/api/v1/portfolio-optimizations?portfolio_id={portfolio_id}",
            headers=headers(owner),
        )
        viewer_list = client.get(
            "/api/v1/portfolio-optimizations",
            headers=headers(viewer),
        )
        assert [item["id"] for item in owner_list.json()] == [run["id"]]
        assert viewer_list.json() == []

        adopted_response = client.post(
            f"/api/v1/portfolio-optimizations/{run['id']}/adopt",
            headers=headers(owner),
            json={
                "expected_review_version": 0,
                "target_name": "优化基准",
                "reason": "风险下降且约束全部通过，采纳为下一目标版本。",
            },
        )

        assert adopted_response.status_code == 200
        adopted_run = adopted_response.json()
        assert adopted_run["decision_status"] == "adopted"
        assert adopted_run["review_version"] == 1
        assert adopted_run["adopted_target_portfolio_id"] is not None
        with session_local() as db:
            adopted_target = db.get(
                TargetPortfolio,
                adopted_run["adopted_target_portfolio_id"],
            )
            source_target = db.get(TargetPortfolio, target_id)
            assert adopted_target is not None
            assert source_target is not None
            assert adopted_target.version == 2
            assert adopted_target.source_type == "portfolio_optimization"
            assert adopted_target.source_id == run["id"]
            assert source_target.status == "superseded"
            assert db.scalar(
                select(AuditLog).where(
                    AuditLog.action == "portfolio_optimization.adopted",
                    AuditLog.entity_id == run["id"],
                )
            ) is not None


def test_infeasible_candidate_is_persisted_and_cannot_be_adopted() -> None:
    with build_api_client() as (client, session_local):
        email = "optimizer-infeasible@example.com"
        owner = register(client, email)
        portfolio_id, target_id, snapshot_id = _seed_optimization_case(
            client,
            session_local,
            owner,
            email=email,
        )
        response = client.post(
            "/api/v1/portfolio-optimizations",
            headers=headers(owner),
            json=_optimization_payload(
                portfolio_id=portfolio_id,
                target_id=target_id,
                snapshot_id=snapshot_id,
                idempotency_key="optimization-case-infeasible",
                max_asset_weight="0.20",
            ),
        )

        assert response.status_code == 201
        run = response.json()
        assert run["status"] == "infeasible"
        assert run["solver_status"] == "infeasible"
        assert run["candidate_weights"] == []
        assert run["diagnostics"]["code"] == "constraints_infeasible"
        adoption = client.post(
            f"/api/v1/portfolio-optimizations/{run['id']}/adopt",
            headers=headers(owner),
            json={
                "expected_review_version": 0,
                "target_name": "不可行候选",
                "reason": "尝试采纳一个不可行的组合优化候选。",
            },
        )
        assert adoption.status_code == 400
        with session_local() as db:
            stored = db.get(PortfolioOptimizationRun, run["id"])
            assert stored is not None
            assert stored.decision_status == "pending"
