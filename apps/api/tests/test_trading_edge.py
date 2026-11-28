"""核对财富平台授权、百分数转换与量化库直算的一致性。"""

from decimal import Decimal

from fastapi import FastAPI
from fastapi.testclient import TestClient
from wealth_quant.strategy.trading_edge import trade_expectancy

from app.api.v1.auth import get_current_user
from app.api.v1.quant_runtime import router
from app.models.auth import User


def test_交易优势数学演示通过实际网关并核对输入边界():
    application = FastAPI()
    application.include_router(router, prefix="/api/v1")
    path = "/api/v1/quant/trading-edge"
    example = {
        "win_rate_percent": "45",
        "average_win_percent": "6",
        "average_loss_percent": "3",
        "round_trip_cost_percent": "0.30",
    }
    with TestClient(application) as client:
        assert client.post(path + "/expectancy", json=example).status_code == 401
        application.dependency_overrides[get_current_user] = lambda: User(
            id="reader", is_active=True
        )
        residual = client.post(
            path + "/residual-return",
            json={
                "market_percent": "5",
                "industry_percent": "12",
                "stock_percent": "25",
                "market_beta": "1.0",
                "industry_beta": "1.2",
            },
        )
        assert residual.status_code == 200, residual.json()
        assert Decimal(residual.json()["common_return"]) == Decimal("0.134")
        assert Decimal(residual.json()["residual_return"]) == Decimal("0.116")
        result = client.post(path + "/expectancy", json=example)
        assert result.status_code == 200, result.json()
        native = trade_expectancy(
            Decimal("0.45"), Decimal("0.06"), Decimal("0.03"), Decimal("0.003")
        )
        assert Decimal(result.json()["expected_net_return"]) == native.expected_net_return
        assert Decimal(result.json()["recovery"][-1]["required_return"]) == 4
        assert (
            client.post(
                path + "/expectancy", json={**example, "win_rate_percent": "101"}
            ).status_code
            == 422
        )
        response = client.post(
            path + "/earnings-valuation",
            json={
                "start_eps": "1",
                "end_eps": "1.2",
                "start_pe": "10",
                "end_pe": "11",
                "cash_dividend_per_share": "0.2",
            },
        )
        assert response.status_code == 200, response.json()
        assert Decimal(response.json()["holding_return"]) == Decimal("0.34")
        repricing = {"future_eps": "5", "pe": "25", "reference_price": "100", "current_eps": "2"}
        response = client.post(path + "/fundamental-repricing", json=repricing)
        assert response.status_code == 200, response.json()
        scenario = {key: Decimal(value) for key, value in response.json().items()}
        assert scenario == {
            "price": 125,
            "relative_change": Decimal("0.25"),
            "implied_eps": 4,
            "implied_eps_growth": 1,
        }
        assert (
            client.post(path + "/fundamental-repricing", json={**repricing, "pe": "0"}).status_code
            == 422
        )
