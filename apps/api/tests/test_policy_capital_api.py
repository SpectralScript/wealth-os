"""验证政策资金持续读取、冻结写入和租户隔离。"""

from datetime import date, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from wealth_quant.providers.csrc_policy_notices import CsrcPolicyNotice, CsrcPolicyPage

from app.api.v1.auth import get_current_user
from app.api.v1.policy_capital import router
from app.db.session import get_db
from app.infrastructure.wealth_quant import policy_capital_live
from app.models import Role, User
from tests.managed_data_fixtures import seed_managed_source

pytest_plugins = ["tests.test_program_run_execution"]
PATH = "/api/v1/market-monitor/policy-capital"


def test_公开要闻按标准数据授权读取且不会用固定样本填充(database, monkeypatch):
    app = FastAPI()
    app.include_router(router, prefix="/api/v1")
    actor = User(id="alice", is_active=True, roles=[Role(code="viewer")])
    app.dependency_overrides[get_current_user] = lambda: actor

    def connection():
        with Session(database) as db:
            yield db

    app.dependency_overrides[get_db] = connection
    published = datetime(2024, 2, 6, 10, 8, tzinfo=ZoneInfo("Asia/Shanghai"))
    notice = CsrcPolicyNotice(
        "证监会就中央汇金公司增持公告答记者问",
        "https://www.csrc.gov.cn/csrc/c100028/c7462111/content.shtml",
        published,
    )
    monkeypatch.setattr(
        policy_capital_live, "cached_projection", lambda _op, _key, _schema, load, **_: load()
    )
    calls = []

    def fetch(*, page, as_of):
        calls.append(page)
        return CsrcPolicyPage((notice,), date(2024, 2, 1), as_of.date(), 6)

    monkeypatch.setattr(policy_capital_live, "csrc_policy_notices", fetch)
    with TestClient(app) as client:
        assert client.get(f"{PATH}/notices").json()["status"] == "unconfigured"
        assert (
            client.get(f"{PATH}/stock-holdings", params={"symbol": "601398.SH"}).json()["status"]
            == "unconfigured"
        )
        assert (
            client.get(f"{PATH}/etf-shares", params={"symbol": "510300.SH"}).json()["status"]
            == "unconfigured"
        )
        assert client.get(f"{PATH}/etf-shares", params={"symbol": "600000.SH"}).status_code == 422
        assert calls == []
        with Session(database) as db:
            seed_managed_source(db, "csrc_public")
            db.commit()
        response = client.get(f"{PATH}/notices").json()
        assert response["status"] == "ok" and response["items"][0]["url"] == notice.url
        assert response["next_page"] == 6 and calls == [1]


def test_公开持仓区间及私有截面保存(database):
    app = FastAPI()
    app.include_router(router, prefix="/api/v1")
    actor = User(id="alice", is_active=True, roles=[Role(code="researcher")])
    app.dependency_overrides[get_current_user] = lambda: actor

    def connection():
        with Session(database) as db:
            yield db

    app.dependency_overrides[get_db] = connection
    with TestClient(app) as client:
        inactive = client.get(f"{PATH}/catalog").json()
        assert inactive["example"] is None and not inactive["import_enabled"]
        with Session(database) as db:
            seed_managed_source(db, "policy_public_disclosure")
            db.commit()
        disclosed = client.get(f"{PATH}/catalog").json()
        assert disclosed["example"] is not None and not disclosed["import_enabled"]
        assert client.post(f"{PATH}/snapshots", json=disclosed["example"]).status_code == 409
        with Session(database) as db:
            seed_managed_source(db, "research_file_import")
            db.commit()
        response = client.get(f"{PATH}/catalog")
        assert response.status_code == 200, response.json()
        data = response.json()
        report = data["example_report"]
        assert report["score"] is None and report["state"] == "data_insufficient"
        cap = report["bounds"][0]
        assert Decimal(cap["earlier_named_units"]) == 73_513_073_833
        assert Decimal(cap["upper_units"]) == 11_660_211_416
        assert Decimal(cap["minimum_reduction"]) == 61_852_862_417
        assert report["events"][0]["kind"] == "support_policy"
        earlier = {
            **data["example"],
            "title": "月中报公布前",
            "day": "2026-08-28",
            "as_of": "2026-08-28T19:00:00+08:00",
        }
        before = client.post(f"{PATH}/snapshots", json=earlier)
        assert before.status_code == 200, before.json()
        assert before.json()["report"]["bounds"] == []

        saved = client.post(f"{PATH}/snapshots", json=data["example"])
        assert saved.status_code == 200, saved.json()
        result = saved.json()
        assert result["report"] == report
        assert client.post(f"{PATH}/snapshots", json=data["example"]).json() == result
        assert client.get(f"{PATH}/snapshots?mode=intraday").json()["items"] == []
        assert len(client.get(f"{PATH}/snapshots?mode=after_close").json()["items"]) == 2
        identifier = result["snapshot"]["id"]
        assert client.get(f"{PATH}/snapshots/{identifier}").json() == result

        bad_url = {
            **data["example"],
            "sources": [{**data["example"]["sources"][0], "url": "javascript:alert(1)"}],
        }
        assert client.post(f"{PATH}/snapshots", json=bad_url).status_code == 422
        actor.roles = [Role(code="viewer")]
        assert client.get(f"{PATH}/snapshots/{identifier}").status_code == 200
        assert client.post(f"{PATH}/snapshots", json=data["example"]).status_code == 403
        actor.id = "bob"
        assert client.get(f"{PATH}/snapshots").json()["items"] == []
        assert client.get(f"{PATH}/snapshots", params={"cursor": identifier}).status_code == 422
        assert client.get(f"{PATH}/snapshots/{identifier}").status_code == 404
