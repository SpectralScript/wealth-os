from datetime import date, timedelta

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.api.dependencies.data_platform import get_data_platform_principal
from app.application.source_control_contracts import CatalogPrincipal
from app.db.session import get_db
from app.main import create_app
from tests.managed_data_fixtures import seed_managed_source

pytest_plugins = ["tests.test_program_run_execution"]

_PATH = "/api/v1/market-monitor/environment/validation"
_ASSET = "600000.SH"


def _request():
    start = date(2025, 1, 2)
    days = [start + timedelta(days=n) for n in range(55)]
    dates = [day.isoformat() for day in days if day.weekday() < 5][:32]
    return {
        "train_sessions": 20,
        "test_sessions": 10,
        "evidence": {
            "schema_version": "wealth-os.market-validation-input/v1",
            "sources": {
                key: "a" * 64
                for key in (
                    "calendar",
                    "universe",
                    "environment",
                    "targets",
                    "execution",
                    "corporate_actions",
                    "lifecycle",
                )
            },
            "sessions": dates,
            "securities": [{"symbol": _ASSET, "list_on": "2000-01-01", "delist_on": None}],
            "decisions": [
                {
                    "trade_date": day,
                    "known_at": f"{day}T17:00:00+08:00",
                    "environment": {"benchmark": {"ma20": 11, "ma60": 10}, "risk": "veto"},
                    "targets": {"A": {_ASSET: 0.8}, "B": {}, "C": {}, "D": {}, "E": {}},
                }
                for day in dates[:-1]
            ],
            "execution": [
                {
                    "date": day,
                    "symbol": _ASSET,
                    "open": 10,
                    "close": 10 + (i % 3) / 10,
                    "volume_shares": 1000000,
                    "up_limit": 11,
                    "down_limit": 9,
                    "buy_usable": True,
                    "sell_usable": True,
                    "mark_usable": True,
                    "limit_rule": "restricted",
                }
                for i, day in enumerate(dates)
            ],
            "corporate_actions": [],
            "exit_actions": [],
        },
    }


def _app(role, database):
    app = create_app()
    app.dependency_overrides[get_data_platform_principal] = lambda: CatalogPrincipal(
        "user:market-validation", frozenset({role})
    )

    def session():
        with Session(database) as db:
            yield db

    app.dependency_overrides[get_db] = session
    return app


def test_市场验证运行权限及输入格式(database):
    with TestClient(_app("researcher", database)) as client:
        assert client.post(_PATH, json=_request()).status_code == 409
    with Session(database) as db:
        seed_managed_source(db, "research_file_import")
        db.commit()
    with TestClient(_app("viewer", database)) as client:
        assert client.post(_PATH, json=_request()).status_code == 403
    with TestClient(_app("researcher", database)) as client:
        schema = client.get(f"{_PATH}/schema").json()
        response = client.post(_PATH, json=_request())
    assert "BenchmarkState" in schema["$defs"]
    assert response.status_code == 200, response.json()
    result = response.json()
    assert len(result["input_sha256"]) == 64
    assert result["configuration"]["train_sessions"] == 20
    assert [row["code"] for row in result["experiments"]] == list("ABCDE")
    assert result["risk_veto_days"] == 10
    assert result["experiments"][0]["metrics"]["filled_orders"] > 0
    assert result["experiments"][-1]["verdict"] == "insufficient"


def test_上市日期缺失或收盘证据超出可知日时拒绝运行(database):
    with Session(database) as db:
        seed_managed_source(db, "research_file_import")
        db.commit()
    payload = _request()
    with TestClient(_app("researcher", database)) as client:
        security = payload["evidence"]["securities"][0]
        security["list_on"] = "2025-04-01"
        assert client.post(_PATH, json=payload).status_code == 422
        security["list_on"] = "2000-01-01"
        decision = payload["evidence"]["decisions"][0]
        decision["known_at"] = "2025-04-01T22:00:00+08:00"
        failed = client.post(_PATH, json=payload)
        assert failed.status_code == 422
        assert "集合竞价前" in str(failed.json())
