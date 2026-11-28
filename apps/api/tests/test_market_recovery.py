"""验证 D1、D2 的私有研究、来源和成本后回放。"""

from datetime import date, timedelta

from tests.test_research_judgments import (  # noqa: F401
    add_source,
    evidence,
    hypothesis,
    post,
    research,
)
from tests.test_research_projects import case  # noqa: F401

pytest_plugins = ["tests.test_program_run_execution"]
BROAD = "510300.SH"
SECTOR = "512800.SH"


def recovery_sample(scope="D1"):
    start = date(2026, 3, 2)
    days = [
        (start + timedelta(days=i)).isoformat()
        for i in range(200)
        if (start + timedelta(days=i)).weekday() < 5
    ][:139]
    origin, confirmed, replay_end = 100, 106, 131
    shock = [80, 78, 79, 80, 81, 82, 83, 84, 85, 76]
    lows = [90, 80, 70, 60, 50, 18, 14, 12, 10, 30]
    breadth = [15, 15, 18, 20, 23, 24, 30, 33, 35, 16]
    symbol = BROAD if scope == "D1" else SECTOR
    observations = []
    for i, day in enumerate(days):
        j = i - origin
        close = 100 if j < 0 else shock[j] if j < len(shock) else 84
        low_count = 30 if j < 0 else lows[j] if j < len(lows) else 10
        above = 30 if j < 0 else breadth[j] if j < len(breadth) else 40
        observations.append(
            {
                "day": day,
                "known_at": f"{day}T16:00:00+08:00",
                "close": close,
                "high": close + 0.2,
                "low": close - 0.2,
                "systemic_veto": False,
                "local_veto": False if scope == "D2" else None,
                "review_passed": True,
                "limit_down_ratio": 0.01,
                "counts": {
                    "members": 100,
                    "breadth_eligible": 100,
                    "above_ma20": above,
                    "low_eligible": 100,
                    "new_low20": low_count,
                    "advance_eligible": 100,
                    "advancing": 65,
                },
            }
        )
    observed, cutoff = days[confirmed], days[replay_end]
    snapshot = {
        "scope": scope,
        "index": "SAMPLE",
        "name": "合成修复样本",
        "observed_on": observed,
        "as_of": f"{observed}T18:00:00+08:00",
        "calendar": days,
        "bars": observations[: confirmed + 1],
        "products": [
            {
                "symbol": symbol,
                "name": "合成 ETF 映射",
                "index": "SAMPLE",
                "kind": "broad_equity" if scope == "D1" else "sector_equity",
                "known_at": f"{days[0]}T09:00:00+08:00",
                "listed_on": days[0],
                "tracking_from": days[0],
            }
        ],
    }
    followup = {
        "as_of": f"{cutoff}T18:00:00+08:00",
        "followup_sessions": days[confirmed + 1 : replay_end + 1],
        "bars": observations[confirmed + 1 : replay_end + 1],
        "quotes": [
            {
                "symbol": symbol,
                "at": f"{day}T{hour}:00+08:00",
                "available_at": f"{day}T{hour}:00+08:00",
                "price": 10,
                "upper": 11,
                "lower": 9,
                "adv_yuan": 80_000_000,
                "adv_as_of": days[i - 1],
                "source_version": "sample",
                "paused": False,
            }
            for i, day in enumerate(days[origin : replay_end + 1], origin)
            for hour in ("09:30", "15:00")
        ],
        "rules": [
            {
                "symbol": symbol,
                "subtype": "domestic_equity",
                "effective_from": days[0],
                "effective_to": days[-1],
                "available_on": days[0],
                "sell_sessions": 1,
                "cash_sessions": 1,
                "source_version": "sample",
            },
        ],
        "dividends": [],
        "conversions": [],
    }
    return snapshot, followup


def test_修复阶段冻结后独立回放且来源撤回阻断新回放(research):  # noqa: F811
    client, actor, _, _, project, _ = research
    source = add_source(client, project)
    proof = post(client, f"{project}/evidence", "recovery-source", evidence(source["id"]))
    assert proof.status_code == 200, proof.json()
    fact = proof.json()["id"]
    snapshot, followup = recovery_sample()
    plan = {"evidence_id": fact, "snapshot": snapshot, "policy": {"percentile_sessions": 30}}
    path = f"{project}/hypotheses"
    forged = {**snapshot, "bars": [*snapshot["bars"], followup["bars"][0]]}
    failed = post(
        client, path, "future-close", hypothesis(recovery_plan={**plan, "snapshot": forged})
    )
    assert failed.status_code == 422
    form = hypothesis(recovery_plan=plan)
    response = post(client, path, "recovery-v1", form)
    assert response.status_code == 200, response.json()
    saved = response.json()
    assert "recovery_plan" not in saved and saved["recovery_review"]["state"] == "research"
    assert saved["recovery_review"]["phase"] == "PH2"
    url = f"{path}/{saved['id']}/market-recovery"
    detail = client.get(url).json()
    episode = detail["result"]["episodes"][0]
    target = next(row for row in episode["signals"] if row["variant"] == "full_confirmation")
    assert target["symbol"] == BROAD
    assert target["earliest_open"].startswith(followup["followup_sessions"][0])
    assert all(entry["continued"] is None for entry in episode["feedback"])
    assert post(client, path, "recovery-v1", form).json() == saved

    packet = {**followup, "evidence_id": fact}
    replay = client.post(f"{url}/replay", json=packet)
    assert replay.status_code == 200, replay.json()
    result = replay.json()
    assert result["input_fingerprint"] and result["scope"] == "D1"
    event = result["updated"]["episodes"][0]
    assert event["phase"] == "PH3"
    assert "repair_low_broken" in event["failure_reasons"]
    protected = next(row for row in result["outcomes"] if row["variant"] == "protective_exit")
    assert protected["outcomes"][0]["status"] == "closed"
    assert protected["outcomes"][0]["net_return"] < 0
    assert client.get(url).json()["result"] == detail["result"]

    withdrawn = client.put(f"{project}/references/{source['id']}/withdrawal")
    assert withdrawn.status_code == 200
    assert client.get(url).json()["review"]["state"] == "source_unavailable"
    assert client.post(f"{url}/replay", json=packet).status_code == 422
    actor.id = "bob"
    assert client.get(url).status_code == 404


def test_行业修复独立使用行业处置和产品(research):  # noqa: F811
    client, _, _, _, project, _ = research
    source = add_source(client, project)
    fact = post(
        client, f"{project}/evidence", "industry-recovery-source", evidence(source["id"])
    ).json()["id"]
    snapshot, _ = recovery_sample("D2")
    plan = {"evidence_id": fact, "snapshot": snapshot, "policy": {"percentile_sessions": 30}}
    withheld = {
        **snapshot,
        "bars": [*snapshot["bars"][:-1], {**snapshot["bars"][-1], "local_veto": None}],
    }
    path = f"{project}/hypotheses"
    response = post(
        client,
        path,
        "industry-review-missing",
        hypothesis(recovery_plan={**plan, "snapshot": withheld}),
    )
    assert response.status_code == 200, response.json()
    assert response.json()["recovery_review"]["phase"] == "PH1"
    response = post(client, path, "industry-reviewed", hypothesis(recovery_plan=plan))
    assert response.status_code == 200, response.json()
    summary = response.json()["recovery_review"]
    assert (summary["scope"], summary["phase"], summary["confirmed_count"]) == ("D2", "PH2", 1)
