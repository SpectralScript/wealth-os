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


def leading_sample():
    start = date(2026, 4, 13)
    days = [
        (start + timedelta(days=i)) for i in range(250) if (start + timedelta(days=i)).weekday() < 5
    ]
    dates = [day.isoformat() for day in days[:155]]
    origin = 144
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
