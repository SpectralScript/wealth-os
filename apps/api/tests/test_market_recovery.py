"""验证 D1、D2 的私有研究、来源和成本后回放。"""

from datetime import date, timedelta
from math import sin

import pytest
from sqlalchemy import update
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
BROAD = "510300.SH"
SECTOR = "512800.SH"


def recovery_sample(scope="D1", *, core=False):
    start = date(2026, 1, 5) if core else date(2026, 3, 2)
    origin, confirmed, replay_end = (185, 191, 215) if core else (100, 106, 131)
    days = [
        (start + timedelta(days=i)).isoformat()
        for i in range(310 if core else 200)
        if (start + timedelta(days=i)).weekday() < 5
    ][: replay_end + 7]
    shock = [80, 78, 79, 80, 81, 82, 83, 84, 85, 76]
    if core:
        shock[7:11] = [84, 86, 89, 74]
    lows = [90, 80, 70, 60, 50, 18, 14, 12, 10, 30]
    breadth = [15, 15, 18, 20, 23, 24, 30, 33, 35, 16]
    symbol = BROAD if scope == "D1" else SECTOR
    observations = []
    for i, day in enumerate(days):
        j = i - origin
        close = 100 if j < 0 else shock[j] if j < len(shock) else 84
        if core and j < 0:
            close = 112 if scope == "D1" else 100 + i / 15 + 0.1 * sin(i / 3)
        low_count = 30 if j < 0 else lows[j] if j < len(lows) else 10
        above = 30 if j < 0 else breadth[j] if j < len(breadth) else 40
        observations.append(
            {
                "day": day,
                "known_at": f"{day}T16:00:00+08:00",
                "close": close,
                "high": close + 0.2,
                "low": close - 0.2,
                "systemic_veto": False,
                "local_veto": False if scope == "D2" else None,
                "review_passed": True,
                "limit_down_ratio": 0.01,
                "counts": {
                    "members": 100,
                    "breadth_eligible": 100,
                    "above_ma20": above,
                    "low_eligible": 100,
                    "new_low20": low_count,
                    "advance_eligible": 100,
                    "advancing": 65,
                },
            }
        )
        if core:
            observations[-1].update(
                open=close,
                market={
                    "close": 100 + i / 10 + 0.4 * sin(i / 6),
                    "breadth20": 0.3 if j < 5 else 0.4,
                    "coverage": 0.9,
                },
                etfs=[
                    {
                        "symbol": symbol,
                        "close": close / 10,
                        "tradable": True,
                        "quality_passed": True,
                        "amount20": 80_000_000,
                    }
                ],
            )
    observed, cutoff = days[confirmed], days[replay_end]
    snapshot = {
        "scope": scope,
        "index": "SAMPLE",
        "name": "合成修复样本",
        "observed_on": observed,
        "as_of": f"{observed}T18:00:00+08:00",
        "calendar": days,
        "bars": observations[: confirmed + 1],
        "products": [
            {
                "symbol": symbol,
                "name": "合成 ETF 映射",
                "index": "SAMPLE",
                "kind": "broad_equity" if scope == "D1" else "sector_equity",
                "known_at": f"{days[0]}T09:00:00+08:00",
                "listed_on": days[0],
                "tracking_from": days[0],
            }
        ],
    }
    followup = {
        "as_of": f"{cutoff}T18:00:00+08:00",
        "followup_sessions": days[confirmed + 1 : replay_end + 1],
        "bars": observations[confirmed + 1 : replay_end + 1],
        "quotes": [
            {
                "symbol": symbol,
                "at": f"{day}T{hour}:00+08:00",
                "available_at": f"{day}T{hour}:00+08:00",
                "price": 8.32 if core else 10,
                "upper": 9 if core else 11,
                "lower": 7 if core else 9,
                "adv_yuan": 5_000_000 if core else 80_000_000,
                "adv_as_of": days[i - 1],
                "source_version": "sample",
                "paused": False,
            }
            for i, day in enumerate(days[origin : replay_end + 1], origin)
            for hour in ("09:30", "15:00")
        ],
        "rules": [
            {
                "symbol": symbol,
                "subtype": "domestic_equity",
                "effective_from": days[0],
                "effective_to": days[-1],
                "available_on": days[0],
                "sell_sessions": 1,
                "cash_sessions": 1,
                "source_version": "sample",
            },
        ],
        "dividends": [],
        "conversions": [],
    }
    return snapshot, followup


def test_修复阶段冻结后独立回放且来源撤回阻断新回放(research):  # noqa: F811
    client, actor, _, _, project, _ = research
    source = add_source(client, project)
    proof = post(client, f"{project}/evidence", "recovery-source", evidence(source["id"]))
    assert proof.status_code == 200, proof.json()
    fact = proof.json()["id"]
    snapshot, followup = recovery_sample()
    plan = {"evidence_id": fact, "snapshot": snapshot, "policy": {"percentile_sessions": 30}}
    path = f"{project}/hypotheses"
    forged = {**snapshot, "bars": [*snapshot["bars"], followup["bars"][0]]}
    failed = post(
        client, path, "future-close", hypothesis(recovery_plan={**plan, "snapshot": forged})
    )
    assert failed.status_code == 422
    form = hypothesis(recovery_plan=plan)
    response = post(client, path, "recovery-v1", form)
    assert response.status_code == 200, response.json()
    saved = response.json()
    assert "recovery_plan" not in saved and saved["recovery_review"]["state"] == "research"
    assert saved["recovery_review"]["phase"] == "PH2"
    url = f"{path}/{saved['id']}/market-recovery"
    detail = client.get(url).json()
    episode = detail["result"]["episodes"][0]
    target = next(row for row in episode["signals"] if row["variant"] == "full_confirmation")
    assert target["symbol"] == BROAD
    assert target["earliest_open"].startswith(followup["followup_sessions"][0])
    assert all(entry["continued"] is None for entry in episode["feedback"])
    assert post(client, path, "recovery-v1", form).json() == saved

    packet = {**followup, "evidence_id": fact}
    replay = client.post(f"{url}/replay", json=packet)
    assert replay.status_code == 200, replay.json()
    result = replay.json()
    assert result["input_fingerprint"] and result["scope"] == "D1"
    event = result["updated"]["episodes"][0]
    assert event["phase"] == "PH3"
    assert "repair_low_broken" in event["failure_reasons"]
    protected = next(row for row in result["outcomes"] if row["variant"] == "protective_exit")
    assert protected["outcomes"][0]["status"] == "closed"
    assert protected["outcomes"][0]["net_return"] < 0
    assert client.get(url).json()["result"] == detail["result"]

    withdrawn = client.put(f"{project}/references/{source['id']}/withdrawal")
    assert withdrawn.status_code == 200
    assert client.get(url).json()["review"]["state"] == "source_unavailable"
    assert client.post(f"{url}/replay", json=packet).status_code == 422
    actor.id = "bob"
    assert client.get(url).status_code == 404


def test_行业修复独立使用行业处置和产品(research):  # noqa: F811
    client, _, _, _, project, _ = research
    source = add_source(client, project)
    fact = post(
        client, f"{project}/evidence", "industry-recovery-source", evidence(source["id"])
    ).json()["id"]
    snapshot, _ = recovery_sample("D2")
    plan = {"evidence_id": fact, "snapshot": snapshot, "policy": {"percentile_sessions": 30}}
    withheld = {
        **snapshot,
        "bars": [*snapshot["bars"][:-1], {**snapshot["bars"][-1], "local_veto": None}],
    }
    path = f"{project}/hypotheses"
    response = post(
        client,
        path,
        "industry-review-missing",
        hypothesis(recovery_plan={**plan, "snapshot": withheld}),
    )
    assert response.status_code == 200, response.json()
    assert response.json()["recovery_review"]["phase"] == "PH1"
    response = post(client, path, "industry-reviewed", hypothesis(recovery_plan=plan))
    assert response.status_code == 200, response.json()
    summary = response.json()["recovery_review"]
    assert (summary["scope"], summary["phase"], summary["confirmed_count"]) == ("D2", "PH2", 1)


@pytest.mark.parametrize(("scope", "symbol", "window"), [("D1", BROAD, 10), ("D2", SECTOR, 15)])
def test_新版从冻结事实到真实ETF回放(research, database, scope, symbol, window):  # noqa: F811
    client, actor, _, _, project, _ = research
    source = add_source(client, project)
    fact = post(client, f"{project}/evidence", "d-core-fact", evidence(source["id"])).json()["id"]
    snapshot, followup = recovery_sample(scope, core=True)
    plan = {
        "evidence_id": fact,
        "snapshot": snapshot,
        "policy": {"profile": "d_core", "percentile_sessions": 30},
    }
    path = f"{project}/hypotheses"
    response = post(client, path, "d-core", hypothesis(recovery_plan=plan))
    assert response.status_code == 200, response.json()
    item = response.json()
    assert item["recovery_review"]["phase"] == "PH2"
    project_id = project.rsplit("/", 1)[-1]
    with Session(database) as session:
        session.execute(
            update(ResearchProject)
            .where(ResearchProject.id == project_id)
            .values(strategy_code=scope)
        )
        session.commit()
    radar = client.get(f"/api/v1/research-projects/recovery-radar?scope={scope}").json()
    assert radar["items"][0]["version_id"] == item["id"]
    assert radar["items"][0]["review"]["signed_drawdown60"] < 0
    url = f"{path}/{item['id']}/market-recovery"
    study = client.get(url).json()
    assert study["result"]["engine_version"] == "market-recovery-v2"
    episode = study["result"]["episodes"][0]
    signal = next(row for row in episode["signals"] if row["variant"] == "full_confirmation")
    assert signal["symbol"] == symbol
    assert signal["geometry"]["etf_maximum_entry"] > 8.32
    assert episode["continuation_on"] is None
    response = client.post(f"{url}/replay", json={**followup, "evidence_id": fact})
    assert response.status_code == 200, response.json()
    replay = response.json()
    assert sum(len(group) for group in replay["environment_comparisons"].values()) > 0
    assert all(
        row["market_cohort"] in replay["environment_comparisons"] for row in replay["outcomes"]
    )
    assert [row["variant"] for row in replay["comparisons"] if row["horizon"] == window] == [
        "drawdown_only",
        "exhaustion_only",
        "add_breadth",
        "add_breakout",
        "full_confirmation",
        "protective_exit",
    ]
    assert replay["updated"]["episodes"][0]["phase"] == "PH3"
    protected = next(row for row in replay["outcomes"] if row["variant"] == "protective_exit")
    tracked = next(row for row in protected["outcomes"] if row["horizon"] == window)
    assert tracked["index_mfe_r"] > 0 and tracked["index_mae_r"] > 0
    assert tracked["index_net_excess"] is not None
    assert tracked["bought"] > 50_000
    capped = client.post(
        f"{url}/replay",
        json={
            **followup,
            "evidence_id": fact,
            "cost": {"participation": 0.01},
        },
    ).json()
    limited = next(row for row in capped["outcomes"] if row["variant"] == "protective_exit")
    assert 0 < limited["outcomes"][0]["bought"] < tracked["bought"]
    assert capped["input_fingerprint"] != replay["input_fingerprint"]
    assert client.get(url).json()["result"] == study["result"]
    actor.id = "bob"
    assert (
        client.get(f"/api/v1/research-projects/recovery-radar?scope={scope}").json()["items"] == []
    )


def test_市场事件只统计一次并保留宽基自己的判定数据():
    from uuid import uuid4

    from app.domain.market_recovery import RecoveryPlan
    from app.infrastructure.wealth_quant.market_recovery import evaluate_recovery
    from app.infrastructure.wealth_quant.recovery_market_events import (
        project_market_recovery_events,
    )
    from app.schemas.recovery_monitor import RecoveryMonitorRead

    snapshot, _ = recovery_sample(core=True)
    result = evaluate_recovery(
        RecoveryPlan.model_validate(
            {
                "evidence_id": str(uuid4()),
                "snapshot": snapshot,
                "policy": {"profile": "d_state", "percentile_sessions": 30},
            }
        )
    ).result
    (episode,) = result.episodes
    assert episode.confirmation_on is not None
    points = tuple(
        row.model_copy(update={"index_return": sin(i / 3) * 0.01})
        for i, row in enumerate(result.observations)
    )
    monitors = tuple(
        RecoveryMonitorRead(
            status="ok",
            symbol=symbol,
            name=name,
            target_date=result.latest.day,
            coverage="index_snapshots",
            result=result.model_copy(
                update={
                    "index": symbol,
                    "name": name,
                    "observations": points,
                }
            ),
        )
        for symbol, name in (("000300.SH", "沪深 300"), ("000905.SH", "中证 500"))
    )
    missing = RecoveryMonitorRead(
        status="unavailable",
        symbol="000852.SH",
        name="中证 1000",
        coverage="index_members_pending",
    )
    response = project_market_recovery_events((*monitors, missing))
    (event,) = response.events
    assert response.status == "partial" and response.active_events == response.confirmed_events == 1
    assert response.multi_index_events == 1
    assert event.confirmation_on == episode.confirmation_on and len(event.members) == 2
    assert [member.symbol for member in event.members] == ["000300.SH", "000905.SH"]
    assert all(
        member.phase.phase == "PH2"
        and member.prices[0].rebased_close == 100
        and member.basis
        and member.basis.day == result.latest.day
        for member in event.members
    )
    assert event.links[0].known_on == episode.origin and event.links[0].paired_sessions == 60
    assert all(member.phase_measurements[-1].day == member.phase.day for member in event.members)
