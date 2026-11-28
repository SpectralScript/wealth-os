"""行业轮动方案冻结、来源隔离及多版本交易回放。"""

from copy import deepcopy

from tests.test_research_judgments import (  # noqa: F401
    add_source,
    evidence,
    hypothesis,
    post,
    research,
)
from tests.test_research_projects import case  # noqa: F401

pytest_plugins = ["tests.test_program_run_execution"]
DAY = "2026-11-16"
NEXT = "2026-11-17"
SYMBOL = "512000.SH"


def snapshot(day=DAY):
    at = day + "T16:30:00+08:00"
    return {
        "session": 0 if day == DAY else 1,
        "trade_date": day,
        "as_of": day + "T18:00:00+08:00",
        "scope": "industry",
        "market_veto": False,
        "benchmark": {"code": "BENCH", "known_at": at, "return20": 0.02, "return60": 0.03},
        "sectors": [
            {
                "code": "SECTOR",
                "name": "固定样本行业",
                "primary_index": "INDEX",
                "indexes": ["INDEX", "TRACK"],
                "effective_on": "2020-01-01",
                "known_at": at,
                "risk_veto": False,
                "return20": 0.11,
                "return60": 0.15,
                "slope20": 0.005,
                "earnings_growth": 0.2,
                "forecast_revision": 0.1,
                "intraday20": 0.13,
                "overnight20": -0.01,
                "breadth20": 0.65,
                "persistence": 0.55,
            },
        ],
        "products": [
            {
                "symbol": SYMBOL,
                "name": "固定样本基金",
                "kind": "domestic_equity_sector",
                "index": "TRACK",
                "exposure_group": "risk-group",
                "listed_on": "2020-01-01",
                "mapping_from": "2020-01-01",
                "known_at": at,
                "tradable": True,
                "amount20": 80_000_000,
                "tracking_error": 0.02,
                "premium": 0.01,
            },
        ],
    }


def test_行业轮动冻结方案副本与成本回放并在来源撤回后停止计算(research):  # noqa: F811
    client, actor, _, _, project, _ = research
    source = add_source(client, project)
    facts = post(client, f"{project}/evidence", "rotation-source", evidence(source["id"]))
    assert facts.status_code == 200, facts.json()
    fact = facts.json()["id"]
    plan = {"evidence_id": fact, "primary_version": "B-V2", "snapshot": snapshot()}
    path = project + "/hypotheses"
    form = hypothesis(rotation_plan=plan)
    created = post(client, path, "rotation-v1", form)
    assert created.status_code == 200, created.json()
    row = created.json()
    assert "rotation_plan" not in row
    assert row["rotation_review"]["state"] == "research"
    assert row["rotation_review"]["candidate_count"] == 1
    assert post(client, path, "rotation-v1", form).json() == row
    detail_path = f"{path}/{row['id']}/sector-rotation"
    detail = client.get(detail_path).json()
    assert detail["plan"]["policy"]["rebalance_sessions"] == 5
    assert len(detail["result"]["versions"]) == 7
    assert detail["result"]["products"][0]["index"] == "TRACK"
    assert detail["result"]["versions"][2]["targets"] == {SYMBOL: 1}
    replay = {
        "evidence_id": fact,
        "sessions": [DAY, NEXT],
        "snapshots": [snapshot(), snapshot(NEXT)],
        "quotes": [
            {
                "symbol": SYMBOL,
                "at": f"{NEXT}T{clock}+08:00",
                "available_at": f"{NEXT}T{clock}+08:00",
                "price": price,
                "upper": 11,
                "lower": 9,
                "adv_yuan": 80_000_000,
                "adv_as_of": DAY,
                "source_version": "fixed",
                "paused": False,
            }
            for clock, price in (("09:30:00", 10), ("15:00:00", 10.1))
        ],
        "rules": [
            {
                "symbol": SYMBOL,
                "subtype": "境内股票 ETF",
                "effective_from": "2020-01-01",
                "effective_to": NEXT,
                "available_on": "2020-01-01",
                "sell_sessions": 1,
                "cash_sessions": 0,
                "source_version": "fixed",
            }
        ],
        "dividends": [],
        "conversions": [],
    }
    ran = client.post(detail_path + "/replay", json=replay)
    assert ran.status_code == 200, ran.json()
    result = ran.json()["versions"][2]
    assert result["fills"] == 1 and result["fees"] > 0 and result["net_return"] > 0
    assert result["equity"][0]["equity"] == ran.json()["initial_cash"]
    assert (
        ran.json()["input_fingerprint"]
        == client.post(detail_path + "/replay", json=replay).json()["input_fingerprint"]
    )
    edited = deepcopy(replay)
    edited["snapshots"][0]["benchmark"]["return20"] = 0.11
    assert client.post(detail_path + "/replay", json=edited).status_code == 422
    assert client.put(f"{project}/references/{source['id']}/withdrawal").status_code == 200
    archived = client.get(detail_path).json()
    assert archived["review"]["state"] == "source_unavailable"
    assert archived["result"] == detail["result"]
    assert client.post(detail_path + "/replay", json=replay).status_code == 422
    actor.id = "bob"
    assert client.get(detail_path).status_code == 404
