"""验证短线研究冻结、证据来源和分钟回放入口。"""

from datetime import date, timedelta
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


def stamp(day, clock="16:00"):
    return f"{day}T{clock}:00+08:00"


def sentiment_sample(scope="F2", event_evidence=""):
    first = date(2026, 8, 3)
    days = [day.isoformat() for i in range(48) if (day := first + timedelta(days=i)).weekday() < 5][
        :31
    ]
    origin = 21 if scope == "F1" else 22
    symbols = [f"600{i:03d}.SH" for i in range(10)]
    changes = {
        20: [9, 10.12, 10.13, 9.98, 9, 10.1, 10, 10.14, 10.25, 10],
        21: [10, 10.44, 10.38, 9.99, 10, 10.14, 11, 10.12, 10.35, 9.98],
        22: [10.4, 10.6, 10.4, 10.68, 10.2, 10.14, 10.23, 10.12, 10.2, 9.98],
    }
    observations = []
    for i, day in enumerate(days):
        close_values = changes.get(i, [11, 10.1, 10.06, 10, 10, 9.98, 10, 10.1, 10, 10])
        bars = []
        for j, (symbol, close) in enumerate(zip(symbols, close_values, strict=True)):
            opening = 9.95 if i == 21 and j == 0 else 10
            bars.append(
                {
                    "symbol": symbol,
                    "previous": 10,
                    "opening": opening,
                    "close": close,
                    "high": min(11, max(opening, close) + 0.01),
                    "low": max(9, min(opening, close) - 0.01),
                    "upper": 11,
                    "lower": 9,
                    "turnover_yuan": 75_000_000,
                    "board": "main",
                }
            )
        observations.append(
            {
                "day": day,
                "known_at": stamp(day),
                "universe": 10,
                "suspended": 0,
                "systemic_veto": False,
                "bars": bars,
            }
        )
    events = (
        [
            {
                "event_id": "sample-event",
                "theme": "芯片",
                "evidence_id": event_evidence,
                "occurred_at": stamp(days[20], "10:00"),
                "first_public_at": stamp(days[20], "11:30"),
                "known_at": stamp(days[20], "13:00"),
                "rationale": "公开活动及其短期影响的合成样本。",
                "impact": "short_term",
            }
        ]
        if scope == "F2"
        else []
    )
    snapshot = {
        "scope": scope,
        "segment": {"board": "main", "band": "10", "rule_period": "fixture"},
        "formed_on": days[origin],
        "as_of": stamp(days[origin], "18:00"),
        "calendar": days,
        "observations": observations[: origin + 1],
        "themes": [
            {
                "symbol": symbol,
                "theme": "芯片" if j < 5 else "软件",
                "known_at": stamp(days[0], "08:00"),
                "effective_on": days[0],
            }
            for j, symbol in enumerate(symbols)
        ],
        "events": events,
    }
    sessions = days[origin + 1 :]
    packet = {
        "as_of": stamp(days[-1], "18:00"),
        "sessions": sessions,
        "observations": observations[origin + 1 :],
        "quotes": [
            {
                "symbol": symbol,
                "at": stamp(day, "09:31"),
                "known_at": stamp(day, "09:31"),
                "bid": "10",
                "ask": "10.01",
                "bid_shares": 4000,
                "ask_shares": 4000,
                "upper": "11",
                "lower": "9",
                "suspended": False,
                "source_version": "fixture-minute",
            }
            for day in sessions
            for symbol in symbols
        ],
        "marks": [
            {
                "symbol": symbol,
                "day": day,
                "known_at": stamp(day),
                "opening": "9.8" if i == 1 else "10",
                "close": "10",
                "upper": "11",
                "lower": "9",
                "source_version": "fixture-settlement",
                "corporate_action": False,
            }
            for i, day in enumerate(sessions)
            for symbol in symbols
        ],
        "instruments": [
            {
                "symbol": symbol,
                "exchange": "SSE",
                "board": "main",
                "risk_warning": False,
                "known_at": stamp(days[0], "09:00"),
            }
            for symbol in symbols
        ],
        "queues": [],
    }
    return snapshot, packet


def _fact(client, project, title, known_at):
    ref = add_source(
        client,
        project,
        title=title,
        uri=f"zotero://open-pdf/library/items/{uuid4().hex[:8].upper()}?page=12",
        known_at=known_at,
    )
    proof = post(client, project + "/evidence", uuid4().hex, evidence(ref["id"]))
    assert proof.status_code == 200, proof.json()
    return proof.json()["id"], ref["id"]


def test_情绪实验冻结后只能用分钟盘口确认模拟成交(research):  # noqa: F811
    client, actor, _, _, project, _ = research
    fact, _ = _fact(client, project, "分组及盘口样本", "2026-07-01T09:00:00+08:00")
    snapshot, packet = sentiment_sample("F1")
    plan = {"evidence_id": fact, "snapshot": snapshot, "policy": {"concentration_high": 0.8}}
    form = hypothesis(sentiment_plan=plan)
    path = project + "/hypotheses"
    result = post(client, path, "sentiment-f1", form)
    assert result.status_code == 200, result.json()
    saved = result.json()
    assert saved["sentiment_review"]["phase"] == "repair" and "sentiment_plan" not in saved
    assert post(client, path, "sentiment-f1", form).json() == saved
    url = f"{path}/{saved['id']}/sentiment-events"
    before = client.get(url).json()
    response = client.post(url + "/replay", json={**packet, "evidence_id": fact})
    assert response.status_code == 200, response.json()
    full = next(
        row
        for row in response.json()["outcomes"]
        if row["variant"] == "full" and row["executions"][0]["entry"]
    )
    outcome = full["executions"][0]
    assert outcome["entry"]["at"].startswith(packet["sessions"][0])
    assert outcome["exit"]["at"].startswith(packet["sessions"][1])
    assert outcome["status"] == "closed" and outcome["request_hash"]
    incomplete = client.post(url + "/replay", json={**packet, "evidence_id": fact, "quotes": []})
    missing = next(
        row
        for row in incomplete.json()["outcomes"]
        if row["symbol"] == full["symbol"] and row["variant"] == "full"
    )["executions"][0]
    assert missing["status"] == "missing_minute" and missing["net_return"] is None
    assert client.get(url).json()["result"] == before["result"]
    actor.id = "bob"
    assert client.get(url).status_code == 404


def test_公开事件和后续证伪绑定同项目证据(research):  # noqa: F811
    client, _, _, _, project, _ = research
    prices, _ = _fact(client, project, "量价来源", "2026-07-01T09:00:00+08:00")
    early, reference = _fact(client, project, "公开活动原件", "2026-08-01T09:00:00+08:00")
    snapshot, packet = sentiment_sample("F2", early)
    late, _ = _fact(client, project, "后续澄清", stamp(packet["sessions"][0], "08:00"))
    forged = {**snapshot, "events": [{**snapshot["events"][0], "evidence_id": late}]}
    base = project + "/hypotheses"
    assert (
        post(
            client,
            base,
            "sentiment-future-proof",
            hypothesis(sentiment_plan={"evidence_id": prices, "snapshot": forged}),
        ).status_code
        == 422
    )
    response = post(
        client,
        base,
        "sentiment-f2",
        hypothesis(sentiment_plan={"evidence_id": prices, "snapshot": snapshot}),
    )
    assert response.status_code == 200, response.json()
    url = f"{base}/{response.json()['id']}/sentiment-events"
    detail = client.get(url).json()
    event = detail["result"]["events"][0]
    assert (
        event["state"] == "spreading"
        and event["initial_feedback_on"] != event["first_public_at"][:10]
    )
    revised = {
        **snapshot["events"][0],
        "known_at": stamp(packet["sessions"][0], "08:30"),
        "evidence_id": late,
        "impact": "falsified",
        "rationale": "活动取消。",
    }
    replay = client.post(
        url + "/replay", json={**packet, "evidence_id": prices, "events": [revised]}
    )
    assert replay.status_code == 200, replay.json()
    assert replay.json()["updated"]["events"][0]["state"] == "falsified"
    assert any(
        row["executions"][0]["status"] == "cancelled"
        for row in replay.json()["outcomes"]
        if row["variant"] == "full"
    )
    assert client.put(f"{project}/references/{reference}/withdrawal").status_code == 200
    assert client.get(url).json()["review"]["state"] == "source_unavailable"
    assert client.post(url + "/replay", json={**packet, "evidence_id": prices}).status_code == 422
