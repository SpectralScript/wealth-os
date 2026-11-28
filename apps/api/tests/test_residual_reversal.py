"""检验反转来源、冻结时点、模拟资金账本与后续证据。"""

from datetime import date, timedelta
from math import cos, exp, sin
from uuid import uuid4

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


def _at(day, hour="16:00"):
    return f"{day}T{hour}:00+08:00"


def reversal_sample():
    first = date(2026, 2, 2)
    days = [
        day.isoformat() for i in range(230) if (day := first + timedelta(days=i)).weekday() < 5
    ][:159]
    origin = 141
    observed = days[origin]
    sessions = days[origin + 1 :]
    symbols = [f"600{i:03d}.SH" for i in range(10)]
    market, industry, stocks = [], [], {key: [] for key in symbols}
    m, sector, prices = 100, 100, dict.fromkeys(symbols, 10)
    for i, day in enumerate(days):
        mv, extra = 0.002 * sin(i * 0.7), 0.002 * cos(i * 0.3)
        m *= exp(mv)
        sector *= exp(mv + extra)
        fields = {"day": day, "known_at": _at(day)}
        market.append({**fields, "close": m, "regime": "M3", "risk_veto": False})
        industry.append({**fields, "close": sector})
        for j, key in enumerate(symbols):
            shock = -0.028 if j == 0 and origin - 8 <= i <= origin else 0
            bounce = 0.115 if j == 0 and i == origin + 1 else 0
            prices[key] *= exp(
                0.9 * mv + 0.7 * extra + 0.002 * sin(i * (0.51 + j / 60)) + shock + bounce
            )
            close = prices[key]
            stocks[key].append(
                {
                    **fields,
                    "high": close * 1.007,
                    "low": close * 0.993,
                    "close": close,
                    "eligible": True,
                    "negative_event": False,
                }
            )
    meta = {"known_at": _at(days[0], "09:00"), "effective_on": days[0]}
    snapshot = {
        "formed_on": observed,
        "as_of": _at(observed, "18:00"),
        "calendar": days,
        "benchmark": "BM",
        "market": market[: origin + 1],
        "sectors": [
            {
                "code": "I",
                "name": "样本行业",
                "index": "IDX",
                **meta,
                "bars": industry[: origin + 1],
            }
        ],
        "stocks": [
            {"symbol": key, "name": key, "sector": "I", **meta, "bars": rows[: origin + 1]}
            for key, rows in stocks.items()
        ],
    }
    replay = {
        "as_of": _at(sessions[-1], "18:00"),
        "sessions": sessions,
        "market": market[origin + 1 :],
        "sectors": {"I": industry[origin + 1 :]},
        "stocks": {symbol: rows[origin + 1 :] for symbol, rows in stocks.items()},
        "instruments": [
            {
                "symbol": SYMBOL,
                "exchange": "SSE",
                "board": "main",
                "risk_warning": False,
                "known_at": _at(days[0], "09:00"),
            }
        ],
        "execution": [
            {
                "symbol": SYMBOL,
                "day": day,
                "open_known_at": _at(day, "09:30"),
                "close_known_at": _at(day),
                "volume_known_at": _at(days[i - 1]),
                "source_version": "synthetic-source",
                "opening": "10",
                "close": "10",
                "upper": "11",
                "lower": "9",
                "volume_basis": 1000000,
                "suspended": False,
                "corporate_action": False,
            }
            for i, day in enumerate(sessions, origin + 1)
        ],
    }
    return snapshot, replay


def _fact(client, project, key, **overrides):
    source = add_source(
        client,
        project,
        uri=f"zotero://open-pdf/library/items/{uuid4().hex[:8].upper()}?page=12",
        **overrides,
    )
    result = post(client, f"{project}/evidence", key, evidence(source["id"]))
    assert result.status_code == 200, result.json()
    return result.json()["id"], source["id"]


def _event(snapshot, fact):
    return {
        "symbol": SYMBOL,
        "event_id": "clarification",
        "evidence_id": fact,
        "occurred_at": _at(snapshot["market"][-3]["day"], "10:00"),
        "known_at": _at(snapshot["formed_on"], "12:00"),
        "kind": "clarified_information",
        "verified": True,
        "impact_sessions": 4,
        "rationale": "已核对原始澄清文件与短期影响。",
    }


def test_残差反转通路冻结后可独立回放组合(research):  # noqa: F811
    client, actor, _, _, project, _ = research
    fact, _ = _fact(client, project, "reversal-prices")
    snapshot, replay = reversal_sample()
    plan = {"evidence_id": fact, "scope": "E1", "snapshot": snapshot}
    form = hypothesis(reversal_plan=plan)
    path = project + "/hypotheses"
    response = post(client, path, "reversal-e1", form)
    assert response.status_code == 200, response.json()
    row = response.json()
    assert row["reversal_review"]["state"] == "observe" and "reversal_plan" not in row
    assert post(client, path, "reversal-e1", form).json() == row
    url = f"{path}/{row['id']}/residual-reversal"
    before = client.get(url).json()
    assert before["result"]["stocks"][0]["scores"]["day_10"]["universe"] == 10
    lookahead = {
        **replay["execution"][0],
        "volume_known_at": replay["execution"][0]["close_known_at"],
    }
    bad = client.post(
        url + "/replay", json={**replay, "evidence_id": fact, "execution": [lookahead]}
    )
    assert bad.status_code == 422
    result = client.post(url + "/replay", json={**replay, "evidence_id": fact})
    assert result.status_code == 200, result.json()
    report = result.json()
    assert report["input_fingerprint"] and report["confirmation_complete"]
    outcome = next(
        row for row in report["outcomes"] if row["symbol"] == SYMBOL and row["variant"] == "full"
    )
    assert outcome["signal"]["earliest_open"].startswith(replay["sessions"][1])
    assert report["portfolio"][0]["state"] == "closed" and report["portfolio"][0]["request_hash"]
    assert client.get(url).json()["result"] == before["result"]
    actor.id = "bob"
    assert client.get(url).status_code == 404


def test_事件研究绑定同项目时点凭据并响应撤回(research):  # noqa: F811
    client, _, _, _, project, _ = research
    fact, _ = _fact(client, project, "reversal-events-prices")
    snapshot, replay = reversal_sample()
    timely, reference = _fact(client, project, "reversal-event-timely")
    late, _ = _fact(client, project, "reversal-event-late", known_at=replay["as_of"])
    plan = {"evidence_id": fact, "scope": "E2", "snapshot": snapshot}
    path = project + "/hypotheses"
    for foreign, code in ((late, 422), (str(uuid4()), 404)):
        invalid = hypothesis(reversal_plan={**plan, "events": [_event(snapshot, foreign)]})
        assert post(client, path, f"invalid-{code}", invalid).status_code == code
    valid = hypothesis(reversal_plan={**plan, "events": [_event(snapshot, timely)]})
    response = post(client, path, "reversal-e2", valid)
    assert response.status_code == 200, response.json()
    saved = response.json()
    url = f"{path}/{saved['id']}/residual-reversal"
    packet = {**replay, "evidence_id": fact}
    run = client.post(url + "/replay", json=packet)
    assert run.status_code == 200, run.json()
    report = run.json()
    signal = next(
        row for row in report["outcomes"] if row["symbol"] == SYMBOL and row["variant"] == "full"
    )
    assert signal["signal"]["event_id"] == "clarification"
    assert report["events"][0]["evidence_id"] == timely
    assert client.put(f"{project}/references/{reference}/withdrawal").status_code == 200
    assert client.get(url).json()["review"]["state"] == "source_unavailable"
    assert client.post(url + "/replay", json=packet).status_code == 422
