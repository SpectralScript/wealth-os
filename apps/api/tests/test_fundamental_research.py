"""基本面方案的冻结、来源状态与人工复核回归。"""

from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy.orm import Session

from app.models.research_project import ResearchProject
from tests.test_research_judgments import (  # noqa: F401
    add_source,
    evidence,
    hypothesis,
    post,
    research,
)
from tests.test_research_projects import case  # noqa: F401

pytest_plugins = ["tests.test_program_run_execution"]


def record(client, project, key, reference, **overrides):
    response = post(client, project + "/evidence", key, evidence(reference, **overrides))
    assert response.status_code == 200, response.json()
    return response.json()["id"]


def test_A1冻结首次披露及可知时间并在来源撤回时暂停跟踪(research, database):  # noqa: F811
    client, actor, _, _, project, current = research
    source = add_source(client, project)
    disclosure = record(client, project, "disclosure", source["id"])
    before = record(client, project, "prior", source["id"])
    market = record(client, project, "market", source["id"])
    governance = record(client, project, "governance", source["id"])
    liquidity = record(client, project, "liquidity", source["id"])
    end_dates = [(3, 31), (6, 30), (9, 30), (12, 31)]
    quarters = [
        {
            "period": date(2023 + i // 4, *end_dates[i % 4]).isoformat(),
            "value": str(Decimal(i * i) / 10),
            "known_at": "2026-04-01T09:00:00+08:00",
            "basis": "基本单季 EPS",
            "evidence_id": before,
        }
        for i in range(12)
    ]
    first = {
        "disclosure_id": "E1",
        "published_at": "2026-04-20T11:00:00+08:00",
        "known_at": "2026-04-20T11:30:00+08:00",
        "kind": "forecast",
        "evidence_id": disclosure,
        "form": "quarter",
        "basis": "基本单季 EPS",
        "material": True,
        "eps": "22",
    }
    sessions = [
        {"open_at": f"2026-04-{day}T09:30:00+08:00", "close_at": f"2026-04-{day}T15:00:00+08:00"}
        for day in (20, 21, 22, 23)
    ]
    sessions[1].update(
        price_known_at="2026-04-21T15:05:00+08:00", stock_return="0.03", industry_return="0.01"
    )
    plan = {
        "mode": "A1",
        "experiment": "A1-V4",
        "symbol": "600000.SH",
        "period": "2026-03-31",
        "as_of": "2026-04-24T09:00:00+08:00",
        "industry_benchmark": "固定行业对照",
        "market_evidence_id": market,
        "governance_evidence_id": governance,
        "liquidity_evidence_id": liquidity,
        "cohort": {
            "evidence_id": before,
            "known_at": "2026-04-22T10:00:00+08:00",
            "peer_scores": {"000001.SZ": "0", "000002.SZ": "1", "600001.SH": "0", "600002.SH": "2"},
        },
        "quality": {"evidence_id": disclosure, "cash_flow": "12", "net_profit": "10"},
        "disclosures": [
            first,
            {
                **first,
                "disclosure_id": "E2",
                "kind": "statement",
                "published_at": "2026-04-24T08:00:00+08:00",
                "known_at": "2026-04-24T08:00:00+08:00",
                "eps": "30",
            },
        ],
        "quarters": quarters,
        "sessions": sessions,
    }
    path = project + "/hypotheses"
    future = {**plan, "as_of": "2026-04-22T19:00:00+08:00"}
    assert (
        post(client, path, "future-event", hypothesis(fundamental_plan=future)).status_code == 422
    )
    data = hypothesis(fundamental_plan=plan)
    response = post(client, path, "a1-event", data)
    assert response.status_code == 200, response.json()
    row = response.json()
    assert row["fundamental_review"]["state"] == "paper_tracking"
    assert row["earnings_event_key"] == "600000.SH:2026-03-31"
    result = row["earnings_event"]
    assert result["first_disclosure_id"] == "E1" and result["later_material_disclosures"] == 1
    assert result["sue_observations"] == 8 and result["top_sue_quintile"]
    assert result["next_session_open_at"].startswith("2026-04-23T")
    assert result["feedback_car"] == {"3": None, "5": None, "10": None}
    assert row["operating_quality"]["cash_flow_to_profit"] == "1.2"
    assert post(client, path, "a1-event", data).json() == row
    current[0] += timedelta(seconds=1)
    modern = {
        **plan,
        "experiment": "A1-EXP06",
        "confirmation_rule": "post_earnings_v2",
        "expected_quarter": {
            "period": "2026-03-31",
            "value": "20",
            "known_at": "2026-04-01T09:00:00+08:00",
            "basis": "基本单季 EPS",
            "evidence_id": before,
        },
        "sessions": [
            sessions[0],
            {
                **sessions[1],
                "reaction_bar": {
                    "close": "10",
                    "high": "10.2",
                    "low": "9.5",
                    "ma20": "9.8",
                    "volume": "150",
                    "previous_average_volume20": "100",
                },
            },
            *sessions[2:],
        ],
        "market_regime": "M2",
        "market_regime_evidence_id": market,
        "sustainability_evidence_id": governance,
        "valuation_evidence_id": governance,
    }
    updated = post(client, path, "a1-v2-event", hypothesis(fundamental_plan=modern))
    assert updated.status_code == 200, updated.json()
    assert updated.json()["earnings_event"]["confirmation_path"] == "first_session"
    assert updated.json()["earnings_event"]["volume_ratio"] == "1.5"
    assert updated.json()["fundamental_review"]["state"] == "paper_tracking"
    stop = post(
        client, path, "a1-v2-stop", hypothesis(fundamental_plan={**modern, "market_regime": "M6"})
    )
    assert stop.json()["fundamental_review"]["state"] == "collecting"
    with Session(database) as db, db.begin():
        record_project = db.get(ResearchProject, project.rsplit("/", 1)[1])
        assert record_project is not None
        record_project.strategy_code = "A1"
    ranking_path = "/api/v1/research-projects/earnings-ranking"
    ranking = client.get(ranking_path).json()
    assert ranking["events"] == 1 and ranking["es_coverage"] == 1 and ranking["sue_coverage"] == 1
    assert ranking["es"][0]["disclosure_id"] == "E1"
    actor.id = "bob"
    assert client.get(ranking_path).json()["events"] == 0
    actor.id = "alice"
    assert client.put(f"{project}/references/{source['id']}/withdrawal").status_code == 200
    reread = client.get(f"{path}/{row['id']}").json()
    assert reread["fundamental_review"]["state"] == "collecting"
    assert reread["earnings_event"] == result
    unavailable = client.get(ranking_path).json()
    assert (
        unavailable["excluded_unavailable"] == 1
        and not unavailable["es"]
        and not unavailable["sue"]
    )


def test_A2要求各环节独立事实并跟随固定量化证据权限降级(research):  # noqa: F811
    client, actor, run_id, observation, project, _ = research
    source = add_source(client, project)
    links = {}
    for key in (
        "driver",
        "commercialization",
        "supply_demand",
        "profit",
        "expectations",
        "price_trend",
    ):
        links[key] = {
            "measurement": "核对年度同比和最近两季环比。",
            "support_id": record(client, project, key, source["id"]),
        }
    quant = client.post(
        project + "/references", json={"kind": "quant", "title": "固定结果", "run_id": run_id}
    )
    assert quant.status_code == 200, quant.json()
    confirmation = record(client, project, "confirm", quant.json()["id"])
    plan = {
        "mode": "A2",
        "as_of": "2026-11-20T09:00:00+08:00",
        "control": "complete",
        "industry_phase": "commercial_validation",
        "links": links,
        "confirmations": [{"metric": "sector_rs60", "evidence_id": confirmation}],
        "dimensions": dict.fromkeys(
            ("demand", "supply", "pricing", "competition", "realization", "market_pricing"),
            "记录样本和观察周期。",
        ),
        "exit_rules": dict.fromkeys(
            ("industry", "business", "expectations", "valuation", "price"),
            "连续两期偏离基准时复核。",
        ),
    }
    path = project + "/hypotheses"
    duplicate = {**plan, "links": {**links, "profit": links["driver"]}}
    assert (
        post(client, path, "duplicate", hypothesis(fundamental_plan=duplicate)).status_code == 422
    )
    response = post(client, path, "complete", hypothesis(fundamental_plan=plan))
    assert response.status_code == 200, response.json()
    row = response.json()
    assert row["fundamental_review"]["state"] == "research_review"
    counter = record(
        client, project, "counter", source["id"], direction="oppose", category="opinion"
    )
    contested = {**plan, "links": {**links, "profit": {**links["profit"], "oppose_id": counter}}}
    other = post(client, path, "contested", hypothesis(fundamental_plan=contested)).json()
    assert other["fundamental_review"]["state"] == "contested"
    assert other["fundamental_review"]["links"]["profit"] == "contested"
    rating = {"level": 2, "measurement": "核对经营事实及当前预期。"}
    ratings = [{**rating, "evidence_id": link["support_id"]} for link in links.values()]
    assessment = {
        "stage": "S3",
        "driver": "structural",
        "market_regime": "M2",
        "market_regime_evidence_id": confirmation,
        "risk_evidence_id": confirmation,
        "industry": dict(zip(plan["dimensions"], ratings, strict=True)),
        "company": dict(
            zip(
                (
                    "business_exposure",
                    "competitive_position",
                    "earnings_elasticity",
                    "earnings_quality",
                    "forecast_revision",
                    "valuation",
                ),
                ratings,
                strict=True,
            )
        ),
        "trend": {
            name: {"value": "0.7", "evidence_id": confirmation}
            for name in (
                "sector_slope60",
                "sector_rs20",
                "sector_breadth60",
                "weekly_close_vs_ma10",
                "weekly_ma10_change4",
                "stock_sector_rs60",
            )
        },
        "valuation": {
            "reference_price": "100",
            "current_eps": "4",
            "evidence_id": ratings[0]["evidence_id"],
            "scenarios": {
                "bear": {"eps": "3.6", "pe": "25"},
                "base": {"eps": "5", "pe": "25"},
                "bull": {"eps": "6", "pe": "25"},
            },
        },
    }
    modern = {**plan, "assessment": assessment, "confirmations": [], "control": "A2-EXP04"}
    enhanced = post(client, path, "new-assessment", hypothesis(fundamental_plan=modern))
    assert enhanced.status_code == 200, enhanced.json()
    assessed = enhanced.json()
    assert assessed["fundamental_review"]["state"] == "research_review"
    assert assessed["industrial_assessment"]["industry_score"] == "100"
    assert assessed["industrial_assessment"]["valuation"]["base_to_bear"] == "2.5"
    vetoed = post(
        client,
        path,
        "veto-assessment",
        hypothesis(
            fundamental_plan={
                **modern,
                "assessment": {**assessment, "veto_evidence_id": counter},
            }
        ),
    ).json()
    assert vetoed["fundamental_review"]["state"] == "contested"
    retreat = post(
        client,
        path,
        "exit-assessment",
        hypothesis(
            fundamental_plan={
                **modern,
                "assessment": {**assessment, "stage": "S6"},
            }
        ),
    ).json()
    assert retreat["fundamental_review"]["state"] == "exit_review"
    observation["allowed"] = False
    assert client.get(f"{path}/{row['id']}").json()["fundamental_review"]["state"] == "collecting"
    unavailable = client.get(f"{path}/{assessed['id']}").json()
    assert unavailable["fundamental_review"]["state"] == "collecting"
    assert unavailable["industrial_assessment"] == assessed["industrial_assessment"]
    actor.id = "bob"
    assert client.get(f"{path}/{row['id']}").status_code == 404
