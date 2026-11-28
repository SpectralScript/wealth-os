"""检查冻结区间、层次升级和前向登记边界。"""

from datetime import UTC, datetime
from uuid import uuid4

from app.api.v1.research_projects import Projects, research_judgments
from app.application.research_judgments import ResearchJudgments
from tests.test_research_judgments import hypothesis, post
from tests.test_research_projects import case  # noqa: F401
from tests.test_research_synthesis import APPROVE, synthesis  # noqa: F401

pytest_plugins = ["tests.test_program_run_execution"]


def test_无冻结方案的文献结论不能作为最高层证据(synthesis, monkeypatch, database):  # noqa: F811
    client, _, project, draft, _, _, _, _, _, clock = synthesis
    path = project + "/conclusions"
    result = post(client, path, "top", {**draft, "evidence_level": "out_of_sample_forward"})
    assert result.status_code == 200, result.json()
    assert result.json()["evidence_level"] == "out_of_sample_forward"
    assert "已登记样本外或前向验证计划" in result.json()["review_blockers"][0]
    assert client.put(path + f"/{result.json()['id']}/review", json=APPROVE).status_code == 409
    observed = post(client, path, "observation", {**draft, "evidence_level": "market_observation"})
    assert observed.status_code == 200, observed.json()
    assert client.put(path + f"/{observed.json()['id']}/review", json=APPROVE).status_code == 200
    selected = client.get(path, params={"evidence_level": "market_observation"}).json()
    assert [item["id"] for item in selected["items"]] == [observed.json()["id"]]

    def clocked_judgments(projects: Projects) -> ResearchJudgments:
        return ResearchJudgments(projects, lambda: clock[0])

    monkeypatch.setitem(
        client.app.dependency_overrides,
        research_judgments,
        clocked_judgments,
    )
    candidate = {
        "strategy_version_id": str(uuid4()),
        "mode": "out_of_sample",
        "start": "2026-11-15",
        "end": "2026-11-23",
        "training_end": "2026-11-15",
        "benchmark": "同会话的固定指数对照。",
    }
    base = hypothesis(expires_on="2099-01-01", validation_plan=candidate)
    assert post(client, project + "/hypotheses", "overlap", base).status_code == 422
    clock[0] = datetime(2026, 11, 24, tzinfo=UTC)
    forward = {**candidate, "mode": "forward", "training_end": None}
    too_late = post(
        client, project + "/hypotheses", "too-late", {**base, "validation_plan": forward}
    )
    assert too_late.status_code == 422 and "起始日之前" in too_late.text
    future = {**forward, "start": "2026-12-01", "end": "2026-12-02"}
    assert (
        post(
            client, project + "/hypotheses", "unknown", {**base, "validation_plan": future}
        ).status_code
        == 404
    )
