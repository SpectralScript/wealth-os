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


def core_snapshot(day=DAY):
    value = snapshot(day)
    at = value["benchmark"]["known_at"]
    value["session"] += 5
    value["benchmark"].update(
        price_basis="total_return", rank_stability=0.7, close=100 if day == DAY else 102
    )
    previous = "2026-11-13" if day == DAY else DAY
    value["market_window"] = [
        {
            "session": session,
            "trade_date": observed,
            "known_at": observed + "T16:30:00+08:00",
            "close": 100,
            "ma60": 98,
            "return20": 0.02,
            "breadth20": 0.63,
        }
        for session, observed in ((value["session"] - 1, previous), (value["session"], day))
    ]
    template = value["sectors"][0]
    value["sectors"] = [
        {
            **template,
            "code": f"SW{i}",
            "name": f"验收行业 {i + 1}",
            "primary_index": f"INDEX{i}",
            "indexes": [f"INDEX{i}"],
            "return20": 0.11 - 0.002 * i,
            "return60": 0.15 - 0.002 * i,
            "close": 110,
            "ma20": 107,
            "atr20": 2,
            "prior_high20": 109,
            "prior_high3": 109,
            "pullback_distance_atr": 0.3,
            "revision_breadth30": 0.8,
            "breadth_change5": 0.05,
            "below_ma20_sessions": 0,
            "relative10": 0.02,
        }
        for i in range(12)
    ]
    value["products"][0].update(
        index="INDEX0",
        premium=0.003,
        aum=300_000_000,
        listing_sessions=81,
        index_sessions=130,
        close=10 if day == DAY else 10.1,
        high=10.5,
        atr20=0.25,
        volatility20=0.015,
        known_at=at,
    )
    return value


def test_B_Core在项目冻结后提供九组对照与全收益回放(research):  # noqa: F811
    client, _, _, _, project, _ = research
    source = add_source(client, project)
    fact = post(client, f"{project}/evidence", "b-core-fact", evidence(source["id"])).json()["id"]
    plan = {
        "evidence_id": fact,
        "primary_version": "B-V8",
        "snapshot": core_snapshot(),
        "policy": {
            "profile": "b_core",
            "confirmation": "breakout",
            "allocation": "inverse_volatility",
        },
    }
    path = f"{project}/hypotheses"
    wrong = post(
        client, path, "b-core-requires-profile", hypothesis(rotation_plan={**plan, "policy": {}})
    )
    assert wrong.status_code == 422
    created = post(client, path, "b-core-plan", hypothesis(rotation_plan=plan))
    assert created.status_code == 200, created.json()
    assert created.json()["rotation_review"]["candidate_count"] == 1
    detail_path = f"{path}/{created.json()['id']}/sector-rotation"
    detail = client.get(detail_path).json()
    assert detail["result"]["engine_version"] == "sector-rotation-v2"
    assert detail["result"]["benchmark_basis"] == "total_return"
    assert detail["result"]["market"]["observed_sectors"] == 12
    assert detail["plan"]["policy"]["min_amount20"] == 30_000_000
    assert [v["version"] for v in detail["result"]["versions"]] == [f"B-V{i}" for i in range(9)]
    tape = {
        "evidence_id": fact,
        "sessions": [DAY, NEXT],
        "snapshots": [core_snapshot(), core_snapshot(NEXT)],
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
                "source_version": "验收样本",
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
                "source_version": "验收样本",
            }
        ],
        "dividends": [],
        "conversions": [],
    }
    replay = client.post(detail_path + "/replay", json=tape)
    assert replay.status_code == 200, replay.json()
    result = replay.json()
    assert result["slippage_bps"] == 8
    assert abs(result["benchmark_return"] - 0.02) < 1e-10
    assert result["versions"][-1]["fills"] == 1
    assert result["versions"][-1]["equity"][0]["decision"]["ranks"]["SW0"] == 1
    assert result["versions"][-1]["equity"][1]["decision"]["holdings"][0]["symbol"] == SYMBOL
    assert result["versions"][-1]["excess_vs_market"] < 0
    changed = client.post(
        detail_path + "/replay", json={**tape, "cost": {"slippage_bps": 5}}
    ).json()
    assert (
        changed["slippage_bps"] == 5 and changed["input_fingerprint"] != result["input_fingerprint"]
    )
