"""主线龙头研究的私有冻结、后续回放以及来源授权。"""

from datetime import date, timedelta
from math import cos, exp, sin

from tests.test_research_judgments import (  # noqa: F401
    add_source,
    evidence,
    hypothesis,
    post,
    research,
)
from tests.test_research_projects import case  # noqa: F401

pytest_plugins = ["tests.test_program_run_execution"]
SYMBOL = "600000.SH"


def day_stamp(day, hour):
    return f"{day}T{hour:02d}:00:00+08:00"


def leading_sample(origin=144, start=date(2026, 4, 13)):
    days = [
        (start + timedelta(days=i)) for i in range(400) if (start + timedelta(days=i)).weekday() < 5
    ]
    dates = [day.isoformat() for day in days[: origin + 11]]
    market, sector, stock = 100, 100, 10
    m, i, s = [], [], []
    for j, day in enumerate(dates):
        move = 0.0002 + 0.003 * sin(j / 3)
        relative = 0.0015 + 0.002 * cos(j / 4)
        shock = 0.003 * sin(j / 1.3) + (0.002 if j >= origin - 19 else 0)
        market *= exp(move)
        sector *= exp(move + relative)
        stock *= exp(0.9 * move + 0.4 * relative + shock + (0.018 if j == origin else 0))
        base = {"day": day, "known_at": day_stamp(day, 16)}
        m.append({**base, "close": market, "regime": "M2", "risk_veto": False})
        i.append({**base, "close": sector, "breadth20": 0.75})
        s.append(
            {**base, "close": stock, "high": stock * 1.012, "low": stock * 0.988, "eligible": True}
        )
    limit = origin + 1
    formed, later = dates[origin], dates[limit:]
    known = {"known_at": "2020-01-01T16:00:00+08:00", "effective_on": "2020-01-01"}
    snapshot = {
        "formed_on": formed,
        "as_of": day_stamp(formed, 18),
        "calendar": dates,
        "benchmark": "BM",
        "market": m[:limit],
        "sectors": [{"code": "S", "name": "样本行业", "index": "IDX", **known, "bars": i[:limit]}],
        "stocks": [
            {"symbol": SYMBOL, "name": "样本证券", "sector": "S", **known, "bars": s[:limit]}
        ],
    }
    followup = {
        "as_of": day_stamp(later[-1], 18),
        "sessions": later,
        "market": m[limit:],
        "sectors": {"S": i[limit:]},
        "stocks": {SYMBOL: s[limit:]},
        "instruments": [
            {
                "symbol": SYMBOL,
                "exchange": "SSE",
                "board": "main",
                "risk_warning": False,
                "known_at": day_stamp(formed, 16),
            }
        ],
        "execution": [
            {
                "symbol": SYMBOL,
                "day": day,
                "open_known_at": day_stamp(day, 9),
                "close_known_at": day_stamp(day, 16),
                "opening": "10",
                "close": "10",
                "upper": "11",
                "lower": "9",
                "volume_basis": 1000000,
                "suspended": False,
                "corporate_action": False,
            }
            for day in later
        ],
    }
    return snapshot, followup


def test_主线研究冻结后单独接收反馈且撤回来源阻断回放(research):  # noqa: F811
    client, actor, _, _, project, _ = research
    source = add_source(client, project)
    result = post(client, f"{project}/evidence", "leading-source", evidence(source["id"]))
    assert result.status_code == 200, result.json()
    fact = result.json()["id"]
    snapshot, followup = leading_sample()
    plan = {"evidence_id": fact, "primary_shape": "C1", "snapshot": snapshot}
    path = project + "/hypotheses"
    banned = {**snapshot, "market": [*snapshot["market"], followup["market"][0]]}
    assert (
        post(
            client, path, "future-data", hypothesis(leading_plan={**plan, "snapshot": banned})
        ).status_code
        == 422
    )
    form = hypothesis(leading_plan=plan)
    response = post(client, path, "leading-v1", form)
    assert response.status_code == 200, response.json()
    saved = response.json()
    assert "leading_plan" not in saved and saved["leading_review"]["state"] == "research"
    assert saved["leading_review"]["model_count"] == 1
    url = f"{path}/{saved['id']}/leading-momentum"
    detail = client.get(url).json()
    item = detail["result"]["stocks"][0]
    assert (
        item["shapes"][0]["state"] == "candidate"
        and item["residual"]["model"]["observations"] == 120
    )
    assert item["shapes"][0]["next_open_at"].startswith(followup["sessions"][0])
    assert post(client, path, "leading-v1", form).json() == saved
    replay = client.post(url + "/replay", json={**followup, "evidence_id": fact})
    assert replay.status_code == 200, replay.json()
    report = replay.json()
    assert report["input_fingerprint"] and report["feedback"][0]["abnormal"]["2"] is not None
    immediate = next(row for row in report["outcomes"] if row["variant"] == "c1_origin")
    assert immediate["executions"][0]["status"] == "closed"
    assert immediate["executions"][-1]["status"] == "pending"
    assert client.get(url).json()["result"] == detail["result"]
    assert client.put(f"{project}/references/{source['id']}/withdrawal").status_code == 200
    assert client.get(url).json()["review"]["state"] == "source_unavailable"
    assert client.post(url + "/replay", json={**followup, "evidence_id": fact}).status_code == 422
    actor.id = "bob"
    assert client.get(url).status_code == 404


def leading_core_sample():
    snapshot, followup = leading_sample(190, date(2025, 11, 3))
    base = snapshot["stocks"][0]
    for bar in (*base["bars"], *followup["stocks"][SYMBOL]):
        bar.update(negative_event=False, raw_close=bar["close"], crowded=False)
    base["listed_on"] = base["effective_on"]
    for j in range(1, 10):
        symbol = f"600{j:03d}.SH"
        bars = []
        for k, original in enumerate(base["bars"]):
            factor = exp(-j * 0.001 * max(0, k - 170))
            bars.append(
                {
                    **original,
                    **{
                        field: original[field] * factor
                        for field in ("close", "high", "low", "raw_close")
                    },
                }
            )
        snapshot["stocks"].append({**base, "symbol": symbol, "name": f"同行样本 {j}", "bars": bars})
    first_tape = followup["execution"]
    first_ref = followup["instruments"][0]
    execution = []
    for member in snapshot["stocks"][:2]:
        symbol = member["symbol"]
        price = max(row["high"] for row in member["bars"][-21:-1]) + 0.05
        for bar in first_tape:
            execution.append(
                {
                    **bar,
                    "symbol": symbol,
                    "opening": f"{price:.4f}",
                    "close": f"{price:.4f}",
                    "upper": f"{price * 1.1:.4f}",
                    "lower": f"{price * 0.9:.4f}",
                    "volume_known_at": bar["open_known_at"],
                    "source_version": "固定合成原价",
                }
            )
        if symbol != SYMBOL:
            followup["instruments"].append({**first_ref, "symbol": symbol})
    followup["execution"] = execution
    return snapshot, followup


def test_C_Core冻结同行样本和归因并按次日原价回放(research):  # noqa: F811
    client, _, _, _, project, _ = research
    source = add_source(client, project)
    fact = post(client, f"{project}/evidence", "c-core-source", evidence(source["id"])).json()["id"]
    snapshot, later = leading_core_sample()
    plan = {
        "evidence_id": fact,
        "primary_shape": "C1",
        "snapshot": snapshot,
        "policy": {"profile": "c_core"},
    }
    path = project + "/hypotheses"
    created = post(client, path, "c-core-fixed", hypothesis(leading_plan=plan))
    assert created.status_code == 200, created.json()
    saved = created.json()
    assert saved["leading_review"]["profile"] == "c_core"
    assert saved["leading_review"]["model_count"] == 10
    assert saved["leading_review"]["candidate_count"] >= 1
    url = f"{path}/{saved['id']}/leading-momentum"
    detail = client.get(url).json()
    assert detail["result"]["engine_version"] == "leading-momentum-v2"
    assert detail["plan"]["policy"]["extension_limit"] == 3
    assert detail["result"]["sectors"][0]["persistence5"] == 5
    target = next(row for row in detail["result"]["stocks"] if row["symbol"] == SYMBOL)
    assert target["peer_count"] == 10 and len(target["attribution"]) == 20
    assert target["shapes"][0]["state"] == "candidate" and target["shapes"][0]["entry_low"] > 0
    response = client.post(url + "/replay", json={**later, "evidence_id": fact})
    assert response.status_code == 200, response.json()
    report = response.json()
    assert (
        report["engine_version"] == "leading-momentum-v2"
        and report["effective_participation"] == "1"
    )
    entry = next(
        row for row in report["outcomes"] if row["variant"] == "C1" and row["symbol"] == SYMBOL
    )
    assert entry["executions"][0]["buy_on"] == later["sessions"][0], entry
    assert entry["executions"][0]["entry_price"] is not None, entry
    cohort = report["portfolio"][0]
    assert cohort["state"] == "closed" and cohort["opened"] >= 1 and cohort["equity"]
    missing = {**later, "instruments": later["instruments"][:1], "evidence_id": fact}
    blocked = client.post(url + "/replay", json=missing)
    assert blocked.status_code == 200 and blocked.json()["portfolio"][0]["state"] == "coverage_gap"
    assert any(
        row["variant"] == "rm_q5" and row["observations"] >= 1 for row in report["comparison"]
    )
