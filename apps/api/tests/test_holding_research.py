"""核验持有研究的冻结、来源、时点和私有项目 HTTP 路径。"""

from datetime import date, datetime, timedelta
from uuid import uuid4

import pytest

from app.api.v1.research_projects import Projects, holding_research
from app.application.holding_research import HoldingResearch
from tests.test_research_judgments import (  # noqa: F401
    add_source,
    evidence,
    hypothesis,
    post,
    research,
)
from tests.test_research_projects import case  # noqa: F401

pytest_plugins = ["tests.test_program_run_execution"]
DAYS = [
    current.isoformat()
    for i in range(22)
    if (current := date(2026, 8, 3) + timedelta(days=i)).weekday() < 5
]


@pytest.fixture
def holding(research, monkeypatch):  # noqa: F811
    client, actor, _, _, project, clock = research

    def controlled(projects: Projects) -> HoldingResearch:
        return HoldingResearch(projects, lambda: clock[0])

    monkeypatch.setitem(client.app.dependency_overrides, holding_research, controlled)
    return client, actor, project, clock


def stamp(day, value="16:00"):
    return f"{day}T{value}:00+08:00"


def holding_sample(thesis, source, confirm):
    plan = {
        "title": "第三日反馈及后续持有",
        "hypothesis_id": thesis,
        "strategy": "C1",
        "confirmation_rule": "固定主线方向与此前结构突破，在次开盘模拟成交。",
        "holding_hypothesis": "趋势预期持续，第三日检查价格及残差。",
        "policy": {
            "confirmation_limit": 4,
            "feedback_windows": [2, 3],
            "review_after": 3,
            "holding_windows": [5],
        },
        "cost": {"quantity": 100, "slippage_bps": "0"},
    }
    symbol = "600000.SH"
    cohort = {
        "as_of": stamp(DAYS[0], "19:00"),
        "evidence_id": source,
        "calendar": DAYS,
        "candidates": [
            {
                "case_id": f"case{i}",
                "symbol": symbol,
                "mode": "stock_open",
                "discovered_at": stamp(DAYS[0]),
                "risk_price": "95",
            }
            for i in (1, 2)
        ],
    }
    close = {2: 101, 3: 101, 4: 99, 5: 100, 6: 101, 7: 111}
    opens = {2: 100, 3: 101, 4: 102, 5: 99, 6: 100, 7: 110}
    packet = {
        "as_of": stamp(DAYS[8], "19:00"),
        "origin": "synthetic",
        "evidence_id": source,
        "confirmations": [
            {
                "case_id": "case1",
                "observed_at": stamp(DAYS[1], "15:00"),
                "known_at": stamp(DAYS[1]),
                "decision": "passed",
                "evidence_id": confirm,
                "reason": "确认日结构达到冻结条件。",
            },
        ],
        "instruments": [
            {
                "symbol": symbol,
                "exchange": "SSE",
                "board": "main",
                "risk_warning": False,
                "known_at": stamp(DAYS[0]),
            },
        ],
        "feedback": [
            {
                "case_id": "case1",
                "day": DAYS[i],
                "range_start": stamp(DAYS[i], "09:30"),
                "known_at": stamp(DAYS[i]),
                "high": "108" if i == 2 else "104",
                "low": "97",
                "close": str(close[i]),
                "source_version": "range-fixture",
                "residual": 0.01,
                "residual_start": stamp(DAYS[i], "09:30")
                if i == 2
                else stamp(DAYS[i - 1], "15:00"),
                "model_known_at": stamp(DAYS[1]),
                "model_version": "residual-fixture",
            }
            for i in (2, 3, 4)
        ],
        "daily": [
            {
                "symbol": symbol,
                "day": DAYS[i],
                "open_known_at": stamp(DAYS[i], "09:30"),
                "close_known_at": stamp(DAYS[i]),
                "opening": str(opens[i]),
                "close": str(close[i]),
                "upper": "120",
                "lower": "80",
                "volume_basis": 500000,
                "volume_known_at": stamp(DAYS[i - 1]),
                "suspended": False,
                "corporate_action": False,
                "source_version": "raw-fixture",
            }
            for i in close
        ],
    }
    return plan, cohort, packet


def prepare(client, project):
    source = add_source(client, project, uri="zotero://open-pdf/library/items/HOLD001?page=1")
    confirmation = add_source(
        client,
        project,
        uri="zotero://open-pdf/library/items/HOLD002?page=1",
        known_at=stamp(DAYS[1], "15:30"),
    )
    facts = [
        post(client, project + "/evidence", uuid4().hex, evidence(row["id"])).json()["id"]
        for row in (source, confirmation)
    ]
    thesis = post(client, project + "/hypotheses", uuid4().hex, hypothesis(expires_on="2030-01-01"))
    assert thesis.status_code == 200, thesis.json()
    return source, confirmation, thesis.json()["id"], facts


def test_先冻结候选再用模拟成交回放三个时钟与四组退出(database, holding):
    client, actor, project, _ = holding
    _, confirmation, thesis, facts = prepare(client, project)
    plan, cohort, packet = holding_sample(thesis, *facts)
    defaults = client.get(project + "/holding-presets").json()
    assert defaults["A2"]["holding_windows"][-1] > 250 and defaults["F"]["feedback_windows"] == [
        1,
        2,
    ]
    path = project + "/holding-studies"
    frozen = post(client, path, "plan", plan)
    assert frozen.status_code == 200, frozen.json()
    assert post(client, path, "plan", plan).json() == frozen.json()
    assert post(client, path, "plan", {**plan, "title": "其他方案"}).status_code == 409
    detail = path + "/" + frozen.json()["id"]
    assert client.get(detail + "/inputs").status_code == 404
    assert client.put(detail + "/result", json=packet).status_code == 409
    registered = client.put(detail + "/cohort", json=cohort)
    assert registered.status_code == 200, registered.json()
    assert registered.json()["candidate_count"] == 2
    assert (
        client.put(
            detail + "/cohort", json={**cohort, "candidates": cohort["candidates"][:1]}
        ).status_code
        == 409
    )
    late = {**packet["confirmations"][0], "known_at": stamp(DAYS[1], "15:10")}
    assert (
        client.put(detail + "/result", json={**packet, "confirmations": [late]}).status_code == 422
    )
    completed = client.put(detail + "/result", json=packet)
    assert completed.status_code == 200, completed.json()
    data = completed.json()
    result = data["report"]
    confirmed, idle = result["cases"]
    assert confirmed["entry"]["filled_at"].startswith(DAYS[2])
    assert confirmed["feedback"][1]["mfe_r"] == pytest.approx(1.6)
    assert confirmed["feedback"][1]["mae_r"] == pytest.approx(0.6)
    assert idle["confirmation_state"] == "expired" and idle["entry"] is None
    assert [row["planned_sessions"] for row in confirmed["variants"]] == [5, 3, 3, 5]
    assert result["comparisons"][1]["paired_count"] == 1
    assert client.put(detail + "/result", json=packet).json() == data
    assert client.put(detail + "/result", json={**packet, "feedback": []}).status_code == 409
    assert client.get(detail + "/inputs").json()["replay"]["origin"] == "synthetic"
    assert client.put(f"{project}/references/{confirmation['id']}/withdrawal").status_code == 200
    assert client.get(detail).json()["source_available"] is False
    actor.id = "bob"
    assert client.get(detail).status_code == client.get(detail + "/inputs").status_code == 404


def test_前向登记拒绝回填已经发生的候选和确认(database, holding):
    client, _, project, clock = holding
    _, _, thesis, facts = prepare(client, project)
    plan, cohort, packet = holding_sample(thesis, *facts)
    path = project + "/holding-studies"
    plan["design"] = "prospective"
    later = post(client, path, "late", plan).json()
    assert client.put(path + f"/{later['id']}/cohort", json=cohort).status_code == 422
    clock[0] = datetime.fromisoformat(stamp(DAYS[0], "15:10"))
    before = post(client, path, "before", plan).json()
    detail = path + f"/{before['id']}"
    clock[0] = datetime.fromisoformat(stamp(DAYS[0], "20:00"))
    assert client.put(detail + "/cohort", json=cohort).status_code == 200
    clock[0] = datetime.fromisoformat(stamp(DAYS[8], "20:00"))
    prefilled = {**packet["confirmations"][0], "observed_at": stamp(DAYS[0], "17:00")}
    assert (
        client.put(detail + "/result", json={**packet, "confirmations": [prefilled]}).status_code
        == 422
    )
    assert client.put(detail + "/result", json=packet).status_code == 200


def test_前向持有累积反馈保留原入场且最终冻结使用相同资料(database, holding):
    client, _, project, clock = holding
    _, confirmation, thesis, facts = prepare(client, project)
    plan, cohort, packet = holding_sample(thesis, *facts)
    plan["design"] = "prospective"
    packet["origin"] = "project_evidence"
    clock[0] = datetime.fromisoformat(stamp(DAYS[0], "15:10"))
    freeze = post(client, project + "/holding-studies", "ongoing", plan)
    assert freeze.status_code == 200, freeze.json()
    path = project + "/holding-studies/" + freeze.json()["id"]
    clock[0] = datetime.fromisoformat(stamp(DAYS[0], "20:00"))
    assert client.put(path + "/cohort", json=cohort).status_code == 200
    clock[0] = datetime.fromisoformat(stamp(DAYS[2], "20:00"))
    early = {
        **packet,
        "as_of": stamp(DAYS[2], "19:00"),
        "daily": packet["daily"][:1],
        "feedback": packet["feedback"][:1],
    }
    saved = client.put(path + "/observation", json=early)
    assert saved.status_code == 200, saved.json()
    view = saved.json()
    entry = view["report"]["cases"][0]["entry"]
    assert view["observation_revision"] == 1 and view["evaluated_at"] is None
    assert entry["filled_at"].startswith(DAYS[2])
    assert client.get(path + "/inputs").json()["replay"]["as_of"] == view["observed_through"]
    assert client.put(path + "/observation", json=early).json() == view
    clock[0] = datetime.fromisoformat(stamp(DAYS[4], "20:00"))
    feedback = {
        **packet,
        "as_of": stamp(DAYS[4], "19:00"),
        "daily": packet["daily"][:3],
    }
    replaced = [{**feedback["daily"][0], "opening": "101"}, *feedback["daily"][1:]]
    assert (
        client.put(path + "/observation", json={**feedback, "daily": replaced}).status_code == 409
    )
    middle = client.put(path + "/observation", json=feedback)
    assert middle.status_code == 200, middle.json()
    assert middle.json()["observation_revision"] == 2
    seen = middle.json()["report"]["cases"][0]
    assert seen["entry"] == entry
    assert seen["feedback"][1]["ranges_observed"] == 3
    clock[0] = datetime.fromisoformat(stamp(DAYS[8], "20:00"))
    final = client.put(path + "/result", json=packet)
    assert final.status_code == 200, final.json()
    assert final.json()["observation_revision"] is None
    completed = final.json()["report"]["cases"][0]
    assert completed["entry"] == entry and completed["variants"][0]["execution"]["remaining"] == 0
    assert client.put(path + "/observation", json=packet).status_code == 409
    assert client.put(f"{project}/references/{confirmation['id']}/withdrawal").status_code == 200
    assert client.get(path).json()["source_available"] is False
