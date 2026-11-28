"""核对盲测遮蔽、完整来源抽样、阶段记录及纪律分类。"""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

from app.api.v1.research_training import router
from app.models import Role
from tests.test_holding_research import DAYS, holding, holding_sample, prepare, stamp  # noqa: F401
from tests.test_research_judgments import case, post, research  # noqa: F401

pytest_plugins = ["tests.test_program_run_execution"]

BASE = "/api/v1/research-training"
JUDGMENT = {
    "market": "M2",
    "sector": "行业主线需要广度与相对收益共同支持。",
    "strategy": "cash",
    "thesis": "未核对可执行性，保留现金观察。",
    "failure": "若行业广度恢复并形成高点突破，再研究机会。",
    "feedback_sessions": 3,
    "confidence": "medium",
}
REVIEW = {
    "case_type": "false_breakout",
    "discipline": "followed",
    "attribution": "supported",
    "analysis": "先按形成时证据复核，收益路径作为结果记录。",
    "improvement": "继续检查行业与个股反馈是否同步。",
}


def ok(response, status=200):
    assert response.status_code == status, response.json()
    return response.json()


def boot(client):
    client.app.include_router(router, prefix="/api/v1")
    return client


def start(client, key, **filters):
    return ok(post(client, BASE + "/attempts", key, filters), 201)


def path(attempt):
    return f"{BASE}/attempts/{attempt['id']}"


def finish(client, attempt, **review):
    url = path(attempt)
    ok(client.put(url + "/judgment", json=JUDGMENT))
    unlocked = ok(client.put(url + "/reveal"))
    approved = ok(client.put(url + "/review", json={**REVIEW, **review}))
    assert approved["result"] == unlocked["result"]
    return approved


def test_跨策略练习在提交和解封之间仍遮蔽后续_复盘及来源只对本人开放(holding):  # noqa: F811
    client, actor, _, _ = holding
    boot(client)
    initial = ok(client.get(BASE))
    assert initial["case_target"] == 50 and len(initial["coverage"]) == 13
    assert [track["code"] for track in initial["tracks"]] == [
        "foundations",
        "B",
        "C",
        "D",
        "A",
        "E",
        "F",
        "portfolio",
    ]
    attempt = start(client, "mixed", origin="demo")
    assert attempt["result"] is None and attempt["strategy"] is None
    assert attempt["outcome"] is None and attempt["judgment"] is None
    assert all(point["session"] <= 0 for point in attempt["preview"]["prices"])
    assert start(client, "mixed", origin="demo")["id"] == attempt["id"]
    ok(post(client, BASE + "/attempts", "mixed", {"strategy": "C1", "origin": "demo"}), 409)
    url = path(attempt)
    ok(client.put(url + "/reveal"), 409)
    ok(client.put(url + "/review", json=REVIEW), 409)
    assert not ok(client.get(BASE + "/attempts?strategy=B1"))["items"]
    assert ok(client.get(BASE + "/attempts"))["items"][0]["strategy"] is None
    sealed = ok(client.put(url + "/judgment", json=JUDGMENT))
    assert sealed["state"] == "sealed" and sealed["result"] is None and sealed["strategy"] is None
    assert ok(client.get(url)) == sealed
    assert ok(client.put(url + "/judgment", json=JUDGMENT)) == sealed
    ok(client.put(url + "/judgment", json={**JUDGMENT, "strategy": "A2"}), 409)
    actor.roles = [Role(code="viewer")]
    ok(client.put(url + "/reveal"), 403)
    actor.roles = [Role(code="researcher")]
    reveal = ok(client.put(url + "/reveal"))
    assert reveal["state"] == "revealed" and reveal["strategy"] and reveal["result"]["prices"]
    assert ok(client.put(url + "/reveal")) == reveal
    ok(client.put(url + "/review", json={**REVIEW, "codes": ["ERR12"]}), 422)
    reviewed = ok(client.put(url + "/review", json={**REVIEW, "codes": ["ERR06"]}))
    assert reviewed["state"] == "reviewed" and reviewed["judgment"] == JUDGMENT
    assert ok(client.get(BASE))["errors"]["ERR06"] == 1
    assert ok(client.get(BASE + "/attempts?error_code=ERR06"))["items"][0]["id"] == reviewed["id"]
    assert ok(client.get(BASE + "/attempts?error_code=ERR07"))["items"] == []
    ok(client.put(url + "/review", json={**REVIEW, "case_type": "other"}), 409)
    actor.id = "bob"
    ok(client.get(url), 404)
    assert ok(client.get(BASE + "/attempts"))["items"] == []
    assert ok(client.get(BASE))["errors"]["ERR06"] == 0


def test_并发封存只接受一次_正常概率性亏损单列(holding):  # noqa: F811
    client, _, _, _ = holding
    boot(client)
    results = []
    for i in range(3):
        attempt = start(client, f"a{i}", origin="demo", strategy="A1")
        url = path(attempt)
        if i == 0:
            with ThreadPoolExecutor(max_workers=2) as executor:
                answers = [
                    {**JUDGMENT, "strategy": "cash"},
                    {**JUDGMENT, "strategy": "A1"},
                ]
                replies = list(
                    executor.map(
                        lambda item, address=url: client.put(address + "/judgment", json=item),
                        answers,
                    )
                )
                assert sorted(item.status_code for item in replies) == [200, 409]
        else:
            ok(client.put(url + "/judgment", json=JUDGMENT))
        unlocked = ok(client.put(url + "/reveal"))
        results.append(unlocked["result"]["classification"])
        command = {**REVIEW, "attribution": "market_variance", "codes": ["ERR14"]}
        if unlocked["result"]["classification"] == "loss":
            ok(client.put(url + "/review", json={**command, "codes": ["ERR14", "ERR06"]}), 422)
            ok(client.put(url + "/review", json=command))
        else:
            ok(client.put(url + "/review", json=command), 422)
            ok(client.put(url + "/review", json=REVIEW))
    assert set(results) == {"gain", "loss", "no_fill"}
    summary = ok(client.get(BASE))
    assert summary["normal_losses"] == 1
    assert "ERR14" not in summary["errors"]
    ok(post(client, BASE + "/attempts", "no-more", {"origin": "demo", "strategy": "A1"}), 404)


def test_历史完整母集导入_点时材料_阶段回放和前向资格(holding):  # noqa: F811
    client, _, project, clock = holding
    boot(client)
    _, confirmation, thesis, facts = prepare(client, project)
    plan, cohort, replay = holding_sample(thesis, *facts)
    replay["origin"] = "project_evidence"
    holding_api = project + "/holding-studies"
    historical = ok(post(client, holding_api, "historical", plan))
    historical_path = holding_api + "/" + historical["id"]
    ok(client.put(historical_path + "/cohort", json=cohort))
    ok(client.put(historical_path + "/result", json=replay))
    project_id = project.rsplit("/", 1)[-1]
    source = {"project_id": project_id, "study_id": historical["id"]}
    context = {
        "case_id": "case1",
        "evidence_id": facts[0],
        "anonymous_excerpt": "行业需求变化仍待核对。",
    }
    ok(
        client.post(
            BASE + "/library",
            json={
                **source,
                "contexts": [{**context, "anonymous_excerpt": "600000.SH 之后上涨。"}],
            },
        ),
        422,
    )
    ok(
        client.post(
            BASE + "/library",
            json={
                **source,
                "contexts": [{**context, "evidence_id": facts[1]}],
            },
        ),
        422,
    )
    imported = ok(client.post(BASE + "/library", json={**source, "contexts": [context]}))
    assert imported == {"cohort_count": 2, "added": 2, "missing_context": 1}
    assert ok(client.post(BASE + "/library", json={**source, "contexts": [context]}))["added"] == 0

    locked_ids = []
    observed = set()
    for i in range(2):
        chosen = start(client, f"real-{i}", origin="historical", strategy="C1")
        assert chosen["preview"]["prices"] == []
        assert chosen["result"] is None and chosen["outcome"] is None
        recorded = finish(client, chosen)
        locked_ids.append(recorded["id"])
        observed.add(recorded["outcome"])
        assert recorded["result"]["symbol"] == "600000.SH"
        assert recorded["result"]["source"] == source
    assert "unresolved" in observed and len(observed) == 2
    assert ok(client.get(BASE + "/attempts?state=reviewed&case_type=false_breakout"))["items"]
    dummy = finish(client, start(client, "demo-c", origin="demo", strategy="C1"))
    payload = {
        "track": "C",
        "submission": "登记可独立复查的训练成果。",
        "self_review": "记录反例、资金与纪律约束。",
    }

    def complete(stage, expected=200, **proofs):
        return ok(
            client.post(BASE + "/milestones", json={**payload, "stage": stage, **proofs}), expected
        )

    complete("T2", 409, attempts=locked_ids)
    assert complete("T1")["stage"] == "T1"
    complete("T2", attempts=locked_ids)
    complete("T3")
    complete("T4", 422)
    complete("T4", study=source)
    complete("T5", 422, attempts=[dummy["id"]])
    complete("T5", attempts=locked_ids)
    complete("T6", 422, study=source)

    clock[0] = datetime.fromisoformat(stamp(DAYS[0], "15:10"))
    forward = ok(post(client, holding_api, "forward", {**plan, "design": "prospective"}))
    forward_path = holding_api + "/" + forward["id"]
    clock[0] = datetime.fromisoformat(stamp(DAYS[0], "20:00"))
    ok(client.put(forward_path + "/cohort", json=cohort))
    clock[0] = datetime.fromisoformat(stamp(DAYS[8], "20:00"))
    ok(client.put(forward_path + "/result", json=replay))
    complete("T6", study={**source, "study_id": forward["id"]})
    assert {row["stage"] for row in ok(client.get(BASE))["milestones"] if row["track"] == "C"} == {
        "T1",
        "T2",
        "T3",
        "T4",
        "T5",
        "T6",
    }
    ok(client.put(f"{project}/references/{confirmation['id']}/withdrawal"))
    assert ok(client.get(f"{BASE}/attempts/{locked_ids[0]}"))["current_source_available"] is False
