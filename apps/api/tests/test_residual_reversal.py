"""检验反转来源、冻结时点、模拟资金账本与后续证据。"""

from datetime import date, timedelta
from math import cos, exp, sin
from uuid import uuid4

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
SYMBOL = "600000.SH"


def _at(day, hour="16:00"):
    return f"{day}T{hour}:00+08:00"


def reversal_sample(*, core=False):
    first = date(2026, 1, 5) if core else date(2026, 2, 2)
    days = [
        day.isoformat()
        for i in range(302 if core else 230)
        if (day := first + timedelta(days=i)).weekday() < 5
    ][: 211 if core else 159]
    origin = 185 if core else 141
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
            if core:
                bounce = (
                    {1: 0.019, 2: 0.036, 3: 0.051, 4: 0.073}.get(i - origin, 0) if j == 0 else 0
                )
            else:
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
            if core:
                stocks[key][-1].update(
                    raw_close=close,
                    amount_yuan=80_000_000,
                    float_market_value=4_000_000_000,
                    sell_pressure_locked=False,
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
            {
                "symbol": key,
                "name": key,
                "sector": "I",
                **meta,
                "bars": rows[: origin + 1],
                **({"listed_on": days[0]} if core else {}),
            }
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
                "symbol": key,
                "exchange": "SSE",
                "board": "main",
                "risk_warning": False,
                "known_at": _at(days[0], "09:00"),
            }
            for key in (symbols[:2] if core else [SYMBOL])
        ],
        "execution": [
            {
                "symbol": key,
                "day": day,
                "open_known_at": _at(day, "09:30"),
                "close_known_at": _at(day),
                "volume_known_at": _at(days[i - 1]),
                "source_version": "synthetic-source",
                "opening": f"{stocks[key][i - 1]['close']:.2f}" if core else "10",
                "close": f"{stocks[key][i]['close']:.2f}" if core else "10",
                "upper": f"{stocks[key][i - 1]['close'] * 1.1:.2f}" if core else "11",
                "lower": f"{stocks[key][i - 1]['close'] * 0.9:.2f}" if core else "9",
                "volume_basis": 1000000,
                "suspended": False,
                "corporate_action": False,
            }
            for key in (symbols[:2] if core else [SYMBOL])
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


def test_新版E1冻结归因阶段及跳空保护可从雷达下钻(research, database):  # noqa: F811
    client, actor, _, _, project, _ = research
    with Session(database) as session:
        session.execute(
            update(ResearchProject)
            .where(
                ResearchProject.id == project.rsplit("/", 1)[-1],
            )
            .values(strategy_code="E1")
        )
        session.commit()
    fact, _ = _fact(client, project, "core-history")
    event_fact, _ = _fact(client, project, "core-event")
    snapshot, followup = reversal_sample(core=True)
    event = _event(snapshot, event_fact)
    event.update(event_id="fund-rebalance", kind="non_information_selloff")
    plan = {
        "evidence_id": fact,
        "scope": "E1",
        "snapshot": snapshot,
        "policy": {"profile": "e_core"},
        "events": [event],
    }
    response = post(client, f"{project}/hypotheses", "core-e1", hypothesis(reversal_plan=plan))
    assert response.status_code == 200, response.json()
    item = response.json()
    url = f"{project}/hypotheses/{item['id']}/residual-reversal"
    detail = client.get(url).json()
    assert detail["result"]["engine_version"] == "residual-reversal-v2"
    row = next(stock for stock in detail["result"]["stocks"] if stock["symbol"] == SYMBOL)
    assert row["trace"]["phase"] == "PH1"
    assert row["trace"]["event_tag"] == "E3"
    assert row["trace"]["idiosyncratic_ratio"] >= 0.6
    assert row["model"]["industry_market_beta"] is not None
    radar_path = "/api/v1/research-projects/reversal-radar"
    radar = client.get(radar_path).json()
    assert radar["items"][0]["version_id"] == item["id"]
    assert radar["items"][0]["symbol"] == SYMBOL

    response = client.post(f"{url}/replay", json={**followup, "evidence_id": fact})
    assert response.status_code == 200, response.json()
    report = response.json()
    updated = next(stock for stock in report["updated"]["stocks"] if stock["symbol"] == SYMBOL)
    assert [point["phase"] for point in updated["trace"]["timeline"]] == [
        "PH1",
        "PH2",
        "PH3",
        "PH4",
        "PH5",
    ], updated
    protected = next(
        row
        for row in report["outcomes"]
        if row["symbol"] == SYMBOL and row["variant"] == "protective_exit"
    )
    fill = next(row for row in protected["executions"] if row["horizon"] == 5)
    assert fill["bought"] and fill["exit_rule"] == "converged"
    assert fill["exit_trigger_on"] < fill["sell_on"]
    assert report["portfolio"][1]["filled_entries"] == 1
    matched = next(
        row for row in report["outcomes"] if row["variant"] == "matched" and row["symbol"] == SYMBOL
    )
    assert matched["matched_symbol"] == "600001.SH"
    assert matched["executions"][0]["status"] == "closed"
    assert client.get(url).json()["result"] == detail["result"]
    before = fill["buy_on"]
    tape = [
        {**row, "opening": f"{float(row['upper']) - 0.02:.2f}"} if row["day"] == before else row
        for row in followup["execution"]
    ]
    blocked = client.post(
        f"{url}/replay", json={**followup, "execution": tape, "evidence_id": fact}
    ).json()
    denied = next(
        row for row in blocked["outcomes"] if row["symbol"] == SYMBOL and row["variant"] == "full"
    )
    assert denied["executions"][0]["execution_reason"] == "repair_space_exhausted"
    assert denied["executions"][0]["bought"] == 0
    adverse = {
        **event,
        "event_id": "unexpected-fundamental-damage",
        "kind": "structural_deterioration",
        "occurred_at": _at(before, "08:00"),
        "known_at": _at(before, "08:30"),
        "rationale": "开盘前可知的持续性经营恶化。",
    }
    veto = client.post(f"{url}/replay", json={**followup, "events": [adverse], "evidence_id": fact})
    assert veto.status_code == 200, veto.json()
    veto_fill = next(
        row
        for row in veto.json()["outcomes"]
        if row["symbol"] == SYMBOL and row["variant"] == "full"
    )["executions"][0]
    assert veto_fill["bought"] == 0 and veto_fill["execution_reason"] == "value_invalidated"
    actor.id = "bob"
    assert client.get(radar_path).json()["items"] == []
