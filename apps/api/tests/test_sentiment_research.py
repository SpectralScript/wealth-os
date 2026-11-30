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


def core_sample(event_evidence, scope="F2"):
    snapshot, packet = sentiment_sample("F2", event_evidence)
    snapshot["scope"] = scope
    days = snapshot["calendar"]
    for i, day in enumerate(snapshot["observations"]):
        closes = (
            [11, 10.7, 10.6, 10.3, 10.1, 10, 10.65, 11, 10, 10]
            if i == 22
            else [10.1, 10.02, 9.98, 10, 10, 10.01, 10.04, 10.03, 10, 10]
        )
        if i < 22:
            closes[(i % 5 + 5) if i != 21 else 6] = 11
        if scope == "F1":
            if i == 15:
                closes[1] = 10.6
            elif i == 20:
                closes[1] = closes[4] = closes[6] = 9
            elif i == 21:
                closes = [9, 10.02, 9.98, 9, 10, 9, 11, 10.03, 10, 10]
            elif i == 22:
                closes = [10.55, 10.7, 10.45, 10.3, 10.1, 10, 10.01, 10.56, 10, 10]
        day.update(benchmark_return=0, portfolio_veto=False)
        for j, (bar, close) in enumerate(zip(day["bars"], closes, strict=True)):
            bar.update(
                opening=10,
                close=close,
                high=11
                if (i + 2) % 5 + 5 == j
                or i == 22
                and j in {8, 9}
                or scope == "F1"
                and i == 21
                and j in {1, 7, 8, 9}
                else min(11, max(close, 10) + 0.01),
                low=max(9, min(close, 10) - 0.01),
                risk_veto=False,
                turnover_yuan=300_000_000 if i == 22 else 150_000_000,
            )
    for j, link in enumerate(snapshot["themes"]):
        link.update(role="core" if j == 0 else "direct", evidence_id=event_evidence)
    if scope == "F2":
        snapshot["events"][0].update(
            occurred_at=stamp(days[21], "10:00"),
            first_public_at=stamp(days[21], "11:30"),
            known_at=stamp(days[21], "13:00"),
            cluster_id="fixture-release",
            score=dict(
                reliability=25,
                novelty=18,
                significance=18,
                transmission=14,
                market_response=9,
                remaining_space=8,
            ),
        )
    else:
        snapshot["events"] = []
    first = packet["sessions"][0]
    for quote in packet["quotes"]:
        minute = quote["at"][:10]
        quote.update(
            at=stamp(minute, "10:01"),
            known_at=stamp(minute, "10:01"),
            buy_ceiling="10.20",
            sell_floor="9.80",
            corporate_action=False,
        )
        if quote["symbol"] == "600001.SH" and minute == first:
            quote.update(bid="10.70", ask="10.71", upper="11.77", lower="9.63", buy_ceiling="10.90")
    for mark in packet["marks"]:
        if mark["symbol"] == "600001.SH" and mark["day"] == first:
            mark.update(opening="10.70", close="10.70", upper="11.77", lower="9.63")
    packet["confirmations"] = [
        {
            "symbol": "600001.SH",
            "theme": "芯片",
            "at": stamp(first, "10:00"),
            "known_at": stamp(first, "10:00"),
            "opening": "10.70",
            "price": "10.72",
            "vwap": "10.70",
            "turnover": "150000000",
            "median_turnover": "100000000",
            "theme_excess": "0.02",
            "strong_feedback": "0.02",
            "stop": "10.38",
            "target": "11.50",
            "risk_veto": False,
            "source_version": "fixture-confirmation",
        }
    ]
    # 第二天以后强势组反馈转弱，用于检验动态退出及固定持有对照。
    for day in packet["observations"]:
        day.update(benchmark_return=0, portfolio_veto=False)
    return snapshot, packet


def test_短线新版分支使用可知确认和独立报价(research):  # noqa: F811
    client, _, _, _, project, _ = research
    fact, source = _fact(client, project, "历史截面与直接受益资料", "2026-07-01T09:00:00+08:00")
    snapshot, packet = core_sample(fact)
    snapshot["events"].append(
        {
            **snapshot["events"][0],
            "event_id": "syndication",
            "first_public_at": stamp(snapshot["calendar"][21], "12:30"),
            "rationale": "同一信息的聚合转载。",
        }
    )
    base = project + "/hypotheses"
    saved = post(
        client,
        base,
        "f-core",
        hypothesis(
            sentiment_plan={
                "evidence_id": fact,
                "snapshot": snapshot,
                "policy": {"profile": "f_core", "history": 10},
            }
        ),
    )
    assert saved.status_code == 200, saved.json()
    url = f"{base}/{saved.json()['id']}/sentiment-events"
    detail = client.get(url).json()
    assert detail["result"]["latest"]["cycle"]["state"] == "S2"
    assert detail["result"]["events"][0]["event_score"] == 92
    assert len(detail["result"]["events"]) == 1
    assert detail["review"]["module_counts"]["F2A"] >= 1
    assert detail["review"]["module_counts"]["F2B"] >= 1
    assert "F1A" not in detail["review"]["module_counts"]
    packet["evidence_id"] = fact
    replay = client.post(url + "/replay", json=packet)
    assert replay.status_code == 200, replay.json()
    value = replay.json()
    focus = next(
        row for row in value["outcomes"] if row["symbol"] == "600001.SH" and row["variant"] == "F2A"
    )
    assert focus["confirmation"]["admitted"] is True
    assert all(
        row["entry"]["at"].startswith(stamp(packet["sessions"][0], "10:01")[:16])
        for row in focus["executions"]
    )
    assert focus["executions"][0]["status"] == "closed"
    assert focus["executions"][0]["exit_attempts"][0]["side"] == "sell"
    assert {row["horizon"] for row in value["comparisons"]} == {1, 2, 3, 5}
    assert any(
        row["variant"] == "F2A" and row["reference_variant"] == "F2A:unconfirmed"
        for row in value["comparisons"]
    )
    first = packet["sessions"][0]
    early = {
        **packet,
        "as_of": stamp(first, "10:02"),
        "sessions": [first],
        "observations": [],
        "marks": [],
        "quotes": [row for row in packet["quotes"] if row["at"].startswith(first)],
    }
    ongoing = client.post(url + "/replay", json=early)
    assert ongoing.status_code == 200, ongoing.json()
    result = next(
        row
        for row in ongoing.json()["outcomes"]
        if row["symbol"] == "600001.SH" and row["variant"] == "F2A"
    )
    assert result["executions"][0]["entry"]["filled"] > 0
    assert result["executions"][0]["net_return"] is None
    second = packet["sessions"][1]
    exit_day = {
        **packet,
        "as_of": stamp(second, "10:02"),
        "sessions": [first, second],
        "observations": [packet["observations"][0]],
        "marks": [row for row in packet["marks"] if row["day"] == first],
        "quotes": [row for row in packet["quotes"] if row["at"][:10] in {first, second}],
    }
    exited = client.post(url + "/replay", json=exit_day)
    assert exited.status_code == 200, exited.json()
    result = next(
        row
        for row in exited.json()["outcomes"]
        if row["symbol"] == "600001.SH" and row["variant"] == "F2A"
    )
    assert result["executions"][0]["status"] == "closed"
    assert result["executions"][0]["overnight"] is None
    locked = [
        {**row, "bid": None, "bid_shares": 0, "ask": row["lower"]}
        if row["symbol"] == "600001.SH" and row["at"].startswith(second)
        else row
        for row in packet["quotes"]
    ]
    retried = client.post(url + "/replay", json={**packet, "quotes": locked})
    assert retried.status_code == 200, retried.json()
    result = next(
        row
        for row in retried.json()["outcomes"]
        if row["symbol"] == "600001.SH" and row["variant"] == "F2A"
    )["executions"][0]
    assert result["exit_attempts"][0]["status"] == "queue_unverified"
    assert result["exit_attempts"][0]["filled"] == 0
    assert result["exit_attempts"][1]["at"].startswith(packet["sessions"][2])
    assert result["status"] == "closed"
    absent = client.post(url + "/replay", json={**early, "confirmations": []})
    result = next(
        row
        for row in absent.json()["outcomes"]
        if row["symbol"] == "600001.SH" and row["variant"] == "F2A"
    )
    assert result["confirmation"]["admitted"] is None
    assert result["executions"][0]["status"] == "confirmation_pending"
    now = stamp(first, "09:30")
    later_fact, _ = _fact(client, project, "当日确认前官方事件撤回", stamp(first, "09:00"))
    terminal = {
        **snapshot["events"][0],
        "known_at": now,
        "evidence_id": later_fact,
        "impact": "falsified",
        "rationale": "合成事件已撤回。",
    }
    cancelled = client.post(url + "/replay", json={**early, "events": [terminal]})
    assert cancelled.status_code == 200, cancelled.json()
    result = next(
        row
        for row in cancelled.json()["outcomes"]
        if row["symbol"] == "600001.SH" and row["variant"] == "F2A"
    )
    assert result["executions"][0]["status"] == "cancelled"
    assert client.get(url).json()["result"] == detail["result"]
    assert client.put(f"{project}/references/{source}/withdrawal").status_code == 200
    assert client.get(url).json()["review"]["state"] == "source_unavailable"


def test_首修复只使用冰点后的已知历史并独立保留分支(research):  # noqa: F811
    client, _, _, _, project, _ = research
    fact, _ = _fact(client, project, "历史情绪截面与题材成分", "2026-07-01T09:00:00+08:00")
    snapshot, _ = core_sample(fact, "F1")
    response = post(
        client,
        project + "/hypotheses",
        "f-core-first-repair",
        hypothesis(
            sentiment_plan={
                "evidence_id": fact,
                "snapshot": snapshot,
                "policy": {"profile": "f_core", "history": 10},
            },
        ),
    )
    assert response.status_code == 200, response.json()
    result = response.json()
    detail = client.get(f"{project}/hypotheses/{result['id']}/sentiment-events").json()["result"]
    assert detail["observations"][-2]["cycle"]["state"] == "S0"
    assert detail["latest"]["cycle"]["state"] == "S1"
    assert result["sentiment_review"]["module_counts"] == {"F1A": 2, "F1B": 0}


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
