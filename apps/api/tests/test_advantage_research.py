"""覆盖固定因子与优势研究的 HTTP 工作流。"""

from datetime import date, timedelta

from tests.test_research_judgments import add_source, evidence, post, research  # noqa: F401
from tests.test_research_projects import case  # noqa: F401

pytest_plugins = ["tests.test_program_run_execution"]


def advantage_sample(evidence_id=""):
    start = date(2026, 8, 3)
    dates = [day.isoformat() for i in range(90) if (day := start + timedelta(days=i)).weekday() < 5]

    def stamp(i, clock="16:00"):
        return f"{dates[i]}T{clock}:00+08:00"

    plan = {
        "title": "主线突破条件收益复核",
        "design": "retrospective_holdout",
        "plan": {
            "kind": "edge",
            "strategy": "C1",
            "regime": "M2",
            "horizon": 2,
            "start": dates[1],
            "validation_start": dates[20],
            "end": dates[44],
            "benchmark": "同行业价格收益",
            "universe": "合成可投资证券母集",
            "execution": "信号后开盘模拟成交",
            "costs": "使用每笔成交后已扣除费用的净收益",
            "parameters": "冻结两交易日结算口径",
            "conditions": [{"code": "MOM_RESIDUAL", "lower": 0.5}],
            "minimum_clusters": 4,
        },
    }
    packet = {
        "evidence_id": evidence_id,
        "origin": "synthetic",
        "as_of": stamp(len(dates) - 1),
        "calendar": dates,
        "events": [
            {
                "event": f"event-{i}",
                "strategy": "C1",
                "regime": "M2",
                "at": stamp(i),
                "conditions_known_at": stamp(i),
                "exit_on": dates[i + 2],
                "outcome_known_at": stamp(i + 2),
                "theme": f"theme-{i}",
                "cycle": f"cycle-{i}",
                "values": {"MOM_RESIDUAL": 0.6},
                "net_return": 0.02,
                "benchmark_return": 0.0075,
                "occupied_sessions": 2,
            }
            for i in (1, 5, 9, 13, 19, 20, 24, 28, 32)
        ],
    }
    return plan, packet


def test_冻结数据和结果可复验且来源撤回后保留历史(database, research):  # noqa: F811
    client, actor, _, _, project, _ = research
    source = add_source(client, project)
    fact = post(client, project + "/evidence", "study-fact", evidence(source["id"]))
    assert fact.status_code == 200, fact.json()
    plan, packet = advantage_sample(fact.json()["id"])
    path = project + "/advantage-studies"
    assert post(client, path, "prospective", {**plan, "design": "prospective"}).status_code == 422
    response = post(client, path, "edge-study", plan)
    assert response.status_code == 200, response.json()
    study = response.json()
    assert post(client, path, "edge-study", plan).json() == study
    assert post(client, path, "edge-study", {**plan, "title": "另一方案"}).status_code == 409
    detail = f"{path}/{study['id']}"
    assert client.get(detail + "/inputs").status_code == 404
    late = {**packet["events"][0], "conditions_known_at": packet["as_of"]}
    invalid = {**packet, "events": [late]}
    assert client.put(detail + "/result", json=invalid).status_code == 422

    response = client.put(detail + "/result", json=packet)
    assert response.status_code == 200, response.json()
    saved = response.json()
    assert saved["origin"] == "synthetic" and saved["source_available"]
    assert len(saved["fingerprint"]) == 64
    report = saved["report"]["edge"]
    assert report["embargoed"] == 1
    assert report["validation"]["matched"] == report["validation"]["known_outcomes"] == 4
    assert report["validation"]["net_expectancy"] == 0.02
    assert report["validation"]["benchmark_increment"] == 0.0125
    estimate = saved["edge_estimate"]
    assert estimate["validation_status"] == "synthetic"
    assert estimate["median_net_return"] == estimate["return_quantile_10"] == 0.02
    assert estimate["strategy_version"] is None and estimate["certification_level"] is None
    assert estimate["benchmark_excess_return"] == 0.0125
    assert client.get(path).json()["items"][0]["fingerprint"] == saved["fingerprint"]
    assert client.get(detail + "/inputs").json()["events"][0]["event"] == "event-1"
    assert client.put(detail + "/result", json={**packet, "events": []}).status_code == 409
    assert client.put(detail + "/result", json=packet).json() == saved
    assert client.put(f"{project}/references/{source['id']}/withdrawal").status_code == 200
    historical = client.get(detail).json()
    assert not historical["source_available"] and historical["report"] == saved["report"]
    assert historical["edge_estimate"]["validation_status"] == "source_unavailable"
    assert historical["edge_estimate"]["mean_net_return"] == estimate["mean_net_return"]
    assert client.put(detail + "/result", json=packet).json() == historical
    actor.id = "bob"
    assert client.get(detail).status_code == 404
    assert client.get(detail + "/inputs").status_code == 404


def test_因子研究保留成本后多头及参数对照(database, research):  # noqa: F811
    client, _, _, _, project, _ = research
    source = add_source(client, project)
    fact = post(client, project + "/evidence", "factor-fact", evidence(source["id"])).json()
    edge_plan, packet = advantage_sample(fact["id"])
    dates = packet["calendar"]
    times = edge_plan["plan"]
    path = project + "/advantage-studies"
    definition = {
        "title": "残差动量参数对照",
        "design": "retrospective_holdout",
        "plan": {
            **{
                key: times[key]
                for key in (
                    "horizon",
                    "start",
                    "validation_start",
                    "end",
                    "benchmark",
                    "universe",
                    "execution",
                    "costs",
                    "parameters",
                )
            },
            "kind": "factor",
            "factor": "MOM_RESIDUAL",
            "parameter_variants": ["base", "alt"],
        },
    }
    wrong = {**definition, "plan": {**definition["plan"], "factor": "RISK_ATR"}}
    assert post(client, path, "risk", wrong).status_code == 422
    response = post(client, path, "factor", definition)
    assert response.status_code == 200, response.json()
    study = response.json()
    factors = []
    for i in (5, 9, 24, 28):
        for parameter in ("base", "alt"):
            for j in range(10):
                factors.append(
                    {
                        "security": f"stock-{j}",
                        "at": f"{dates[i]}T16:00:00+08:00",
                        "feature_known_at": f"{dates[i]}T16:00:00+08:00",
                        "exit_on": dates[i + 2],
                        "label_known_at": f"{dates[i + 2]}T16:00:00+08:00",
                        "regime": "M2",
                        "parameter": parameter,
                        "value": j if parameter == "base" else -j,
                        "gross_return": j / 100,
                        "net_return": j / 100 - 0.005,
                        "benchmark_return": 0.01,
                        "industry": f"industry-{j % 2}",
                        "market_cap": 1_000_000 * (j + 1),
                    }
                )
    packet = {**packet, "events": [], "factors": factors}
    result = client.put(f"{path}/{study['id']}/result", json=packet)
    assert result.status_code == 200, result.json()
    slices = result.json()["report"]["factor"]["slices"]
    raw = next(
        row
        for row in slices
        if row["sample"] == "validation" and row["parameter"] == "base" and row["control"] == "raw"
    )
    assert raw["rank_ic"] == 1 and raw["ic_sections"] == 2
    assert raw["top_complete_sections"] == 2 and raw["top_net_mean"] > 0
    assert any(row["control"] == "industry_size" and row["regime"] == "M2" for row in slices)
