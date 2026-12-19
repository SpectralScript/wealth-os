"""日常研究的只读投影、机会约束、身份绑定及处置审计。"""

from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy.orm import Session

from app.api.v1 import research_opportunities
from app.application.opportunity_checks import OpportunityAssessment, OpportunityChecks
from app.domain.research_opportunities import (
    CHECK_CODES,
    PAPER_CHECKS,
    OpportunityCheck,
    OpportunityPaperResult,
)
from app.models import Exchange, Instrument, Market, Role
from app.schemas.market_breadth import BreadthShareRead
from app.schemas.market_environment import MarketEnvironmentRead
from app.schemas.market_regime_v5 import (
    MarketRegimeV5Read,
    RegimeMeasurementsRead,
    RotationRead,
    ScopedRegimeRead,
)
from tests.test_market_environment import _snapshot
from tests.test_research_judgments import (  # noqa: F401
    add_source,
    case,
    evidence,
    hypothesis,
    post,
    research,
)
from tests.test_research_projects import PATH

pytest_plugins = ["tests.test_program_run_execution"]
URL = "/api/v1/research-opportunities"


@pytest.fixture
def desk(research, database, monkeypatch):  # noqa: F811
    client, actor, _, _, project, clock = research
    client.app.include_router(research_opportunities.router, prefix="/api/v1")
    snapshot = MarketEnvironmentRead(status="unavailable")
    monkeypatch.setattr(
        research_opportunities, "read_market_environment", lambda: (snapshot, False)
    )
    monkeypatch.setattr(research_opportunities, "now_china", lambda: clock[0])
    with Session(database) as db, db.begin():
        market = Market(code="CN", name="中国 A 股", currency="CNY", timezone="Asia/Shanghai")
        exchange = Exchange(market=market, code="SSE", name="上海证券交易所")
        db.add(
            Instrument(
                exchange=exchange,
                market=market,
                symbol="600000.SH",
                name="样本证券",
                instrument_type="stock",
                lot_size=100,
                tick_size="0.01",
                listing_status="listed",
                listed_on=date(1999, 1, 1),
            )
        )

    def command(key, **changes):
        saved = post(client, project + "/hypotheses", key, hypothesis(expires_on="2027-01-01"))
        assert saved.status_code == 200, saved.json()
        return {
            "project_id": project.rsplit("/", 1)[-1],
            "hypothesis_id": saved.json()["id"],
            "headline": "行业回踩后残差强度改善",
            "symbol": "600000.SH",
            "primary": "C2",
            "revenue_source": "trend_persistence",
            "auxiliary": ["A2"],
            "confirmation_rule": "收盘后核查短期残差强度改善。",
            "counterargument": "残差强势可能来自短期注意力。",
            "risk_price": "10.10",
            "feedback_sessions": 3,
            "holding_sessions": 10,
            "exit_rule": "突破结构失效后复核退出。",
            **changes,
        }

    return client, actor, clock, command


def advance(client, card, target, key, *, links=None):
    return post(
        client,
        f"{URL}/{card['id']}/transitions",
        key,
        {
            "expected_revision": card["revision"],
            "target": target,
            "reason": "按原始研究假设留存当前处置依据。",
            "links": links if links is not None else card["links"],
        },
    )


def checked(response, status=200):
    assert response.status_code == status, response.json()
    return response.json()


def test_现金结论与自然周期日志冻结且只对本人可见(desk):
    client, actor, clock, _ = desk
    first = checked(client.get(URL + "/desk"))
    assert first["decision"] == "cash" and first["reason"] == "market_data"
    assert len(first["families"]) == 6 and len(first["definitions"]) == 13
    phases = {row["phase"]: row["period_start"] for row in first["routine"]}
    assert phases["weekly"] == "2026-11-23"
    assert phases["monthly"] == "2026-11-01"
    assert phases["quarterly"] == "2026-10-01"
    entry = {"phase": "weekly", "note": "市场证据不足，保留现金观察。"}
    frozen = checked(post(client, URL + "/routine", "week", entry))
    clock[0] += timedelta(days=7)
    assert checked(post(client, URL + "/routine", "week", entry)) == frozen
    checked(post(client, URL + "/routine", "week", {**entry, "note": "其它结论。"}), 409)
    assert checked(client.get(URL + "/routine?phase=weekly"))["items"] == [frozen]
    assert all(row["last_entry"] is None for row in checked(client.get(URL + "/desk"))["routine"])
    actor.id = "bob"
    assert checked(client.get(URL + "/routine?phase=weekly"))["items"] == []


def test_原始主策略固定_缺证据停在审核_旧处置可重读(desk):
    client, actor, clock, command = desk
    clock[0] = clock[0].astimezone(ZoneInfo("Asia/Shanghai"))
    spec = command("first")
    checked(post(client, URL, "mixed", {**spec, "auxiliary": ["C2"]}), 422)
    checked(
        post(client, URL, "wrong-driver", {**spec, "revenue_source": "common_factor_recovery"}), 422
    )
    checked(post(client, URL, "wrong-market", {**spec, "symbol": "600000.SZ"}), 404)
    card = checked(post(client, URL, "create", spec), 201)
    assert datetime.fromisoformat(card["updated_at"]) == clock[0]
    assert checked(post(client, URL, "create", spec), 201)["id"] == card["id"]
    checked(post(client, URL, "duplicate", spec), 409)
    assert len(card["checks"]) == 10 and card["state"] == "observed"
    checked(advance(client, card, "paper", "skip"), 409)
    research_card = checked(advance(client, card, "researching", "start"))
    assert checked(advance(client, card, "researching", "start"))["revision"] == 2
    checked(advance(client, card, "closed", "stale"), 409)
    confirming = checked(advance(client, research_card, "confirming", "confirm"))
    review = checked(advance(client, confirming, "review", "review"))
    assert review["paper_allowed"] is False and review["qualified_for_research"] is False
    checked(advance(client, review, "paper", "missing"), 409)
    checked(
        advance(
            client,
            review,
            "closed",
            "spurious-fill",
            links={"holding": {"study_id": spec["hypothesis_id"], "case_id": "sample"}},
        ),
        409,
    )
    invalidated = checked(advance(client, review, "invalidated", "invalidate"))
    assert datetime.fromisoformat(invalidated["updated_at"]) == clock[0]
    checked(advance(client, invalidated, "reviewed", "invalid-review"), 409)
    older = checked(client.get(f"{URL}/{card['id']}?before=3"))
    assert [event["revision"] for event in older["history"]] == [2, 1]
    assert older["original"] == card["original"]
    revised = checked(
        post(
            client,
            URL,
            "successor",
            command(
                "separate",
                primary="A2",
                auxiliary=[],
                revenue_source="enterprise_value_growth",
            ),
        ),
        201,
    )
    assert revised["original"]["predecessor_id"] == card["id"]
    assert invalidated["primary"] == "C2"
    assert checked(client.get(URL + "?state=invalidated"))["items"][0]["id"] == card["id"]
    actor.roles = [Role(code="viewer")]
    assert not checked(client.get(f"{URL}/{card['id']}"))["can_manage"]
    checked(advance(client, invalidated, "closed", "forbidden"), 403)
    actor.id = "bob"
    checked(client.get(f"{URL}/{card['id']}"), 404)
    checked(client.get(URL + "?project_id=" + spec["project_id"]), 404)
    assert checked(client.get(URL))["items"] == []
    assert checked(client.get(PATH))["items"] == []


def test_市场测量与点时事实回读_撤回及M6阻断而历史保留(desk, monkeypatch):
    client, _, clock, command = desk
    regime = MarketRegimeV5Read.model_construct(
        version="fixture-1",
        market="M2",
        labels=("M2",),
        transition="confirmed",
        measurements=RegimeMeasurementsRead.model_construct(
            breadth={20: BreadthShareRead.model_construct(ratio=0.54, eligible=100)}
        ),
        rotation=RotationRead.model_construct(
            top_k_retention=0.8, dispersion20=0.06, quadrant="wide_persistent"
        ),
        sectors=tuple(
            ScopedRegimeRead.model_construct(symbol=symbol, name=name, relative_log_return20=rs)
            for symbol, name, rs in (("a", "通信", 0.08), ("b", "电子", 0.11), ("c", "机械", None))
        ),
    )
    snapshot = _snapshot().model_copy(update={"regime_v5": regime})
    monkeypatch.setattr(
        research_opportunities, "read_market_environment", lambda: (snapshot, False)
    )
    spec = command("evidence")
    card = checked(post(client, URL, "create", spec), 201)
    workbench = checked(client.get(URL + "/desk"))
    assert workbench["decision"] == "cash"
    assert workbench["market"]["breadth20"] == 0.54
    assert workbench["market"]["retention"] == 0.8
    assert workbench["market"]["dispersion_band"] == "high"
    assert [row["name"] for row in workbench["market"]["leaders"]] == ["电子", "通信"]
    for target in ("researching", "confirming", "review"):
        card = checked(advance(client, card, target, target))
    project = f"{PATH}/{spec['project_id']}"
    stale = add_source(client, project)
    fresh = add_source(
        client,
        project,
        known_at=clock[0].isoformat(),
        title="收盘确认",
        uri="zotero://open-pdf/library/items/SYNTHA002?page=12",
    )
    clock[0] += timedelta(minutes=1)
    stale_fact = checked(post(client, project + "/evidence", "stale", evidence(stale["id"])))
    observed_fact = checked(
        post(
            client,
            project + "/evidence",
            "fresh",
            evidence(
                fresh["id"],
                effective_on="2026-11-25",
            ),
        )
    )
    card = checked(
        advance(
            client,
            card,
            "review",
            "link",
            links={
                "confirmation_id": observed_fact["id"],
                "facts": [stale_fact["id"]],
                "execution_id": stale_fact["id"],
            },
        )
    )
    assert {row["code"]: row["status"] for row in card["checks"]} == {
        "market_fit": "passed",
        "certified_edge": "pending",
        "profit_driver": "passed",
        "right_confirmation": "passed",
        "verified_facts": "passed",
        "historical_risk": "pending",
        "failure_condition": "passed",
        "holding_exit": "passed",
        "execution_feasibility": "blocked",
        "portfolio_human": "pending",
    }
    checked(client.put(f"{project}/references/{fresh['id']}/withdrawal"))
    snapshot.state.risk = "veto"
    current = checked(client.get(f"{URL}/{card['id']}"))
    assert (
        next(row for row in current["proofs"] if row["id"] == observed_fact["id"])["source_state"]
        == "withdrawn"
    )
    assert (
        next(row for row in current["history"][0]["proofs"] if row["id"] == observed_fact["id"])[
            "source_state"
        ]
        == "available"
    )
    for name in ("market_fit", "right_confirmation"):
        assert (
            next(item for item in current["checks"] if item["code"] == name)["status"] == "blocked"
        )
        assert (
            next(item for item in current["history"][0]["checks"] if item["code"] == name)["status"]
            == "passed"
        )
    workbench = checked(client.get(URL + "/desk"))
    assert workbench["decision"] == "cash" and workbench["reason"] == "market_risk"
    assert all(row["status"] == "paused" for row in workbench["families"])


def test_相同证券并发只占用一个纸面名额_原始入场和退出身份固定(desk, monkeypatch):
    client, _, clock, command = desk
    status = {
        "outcome": "entry",
        "filled": clock[0] - timedelta(minutes=1),
        "identity": "sample-fill",
    }

    def verified(self, original, links, market, now, **_kwargs):
        checks = tuple(
            OpportunityCheck(
                code=code, status="passed" if code in PAPER_CHECKS else "pending", reason="验证夹具"
            )
            for code in CHECK_CODES
        )
        result = (
            OpportunityPaperResult(
                status=status["outcome"],
                filled_at=status["filled"],
                entry_identity=status["identity"],
                quantity=100,
                remaining=100 if status["outcome"] == "entry" else 0,
                exited_at=now if status["outcome"] == "closed" else None,
            )
            if links.holding
            else None
        )
        return OpportunityAssessment(checks, result, True, True, None)

    monkeypatch.setattr(OpportunityChecks, "evaluate", verified)
    cards = []
    for key in ("one", "two"):
        card = checked(post(client, URL, "create-" + key, command(key)), 201)
        for target in ("researching", "confirming", "review"):
            card = checked(advance(client, card, target, f"{key}-{target}"))
        cards.append(card)
    with ThreadPoolExecutor(max_workers=2) as pool:
        replies = list(pool.map(lambda card: advance(client, card, "paper", "compete"), cards))
    assert sorted(reply.status_code for reply in replies) == [200, 409]
    paper = next(reply.json() for reply in replies if reply.status_code == 200)
    other = next(card for card in cards if card["id"] != paper["id"])
    assert paper["holds_paper_slot"] and not paper["qualified_for_research"]
    links = {"holding": {"study_id": paper["original"]["hypothesis_id"], "case_id": "sample"}}
    checked(advance(client, paper, "monitoring", "early", links=links), 409)
    status["filled"] = clock[0] + timedelta(minutes=1)
    clock[0] += timedelta(minutes=2)
    monitoring = checked(advance(client, paper, "monitoring", "entered", links=links))
    checked(advance(client, monitoring, "closed", "no-exit"), 409)
    invalidated = checked(advance(client, monitoring, "invalidated", "failed-thesis"))
    assert invalidated["holds_paper_slot"]
    checked(advance(client, other, "paper", "still-exposed"), 409)
    status["outcome"] = "closed"
    status["identity"] = "wrong-fill"
    checked(advance(client, invalidated, "closed", "wrong-exit"), 409)
    status["identity"] = "sample-fill"
    closed = checked(advance(client, invalidated, "closed", "complete-exit"))
    assert not closed["holds_paper_slot"]
    assert checked(advance(client, closed, "reviewed", "attribution"))["transitions"] == []
    assert checked(advance(client, other, "paper", "next-thesis"))["holds_paper_slot"]


def test_决定引用本人的机会版本并保留原处置理由(desk, database):
    from types import SimpleNamespace
    from uuid import uuid4

    from app.application.investment_decisions import InvestmentDecisions
    from app.application.portfolio_opening import OpeningConflict, OpeningNotFound
    from app.application.research_projects import ResearchProjects
    from app.domain.investment_decisions import DecisionSources

    client, actor, _, command = desk
    card = checked(post(client, URL, "add", command("first")), 201)
    sources = DecisionSources(
        portfolio_id="p", account_id="a", proposal_id="r", opportunity_id=card["id"]
    )

    def snapshot(owner, source):
        with Session(database) as db:
            project = ResearchProjects(db, owner, frozenset({"admin"}), None)
            proposals = SimpleNamespace(db=db, owner=owner, risks=SimpleNamespace(opening=None))
            return InvestmentDecisions(proposals, SimpleNamespace(projects=project))._opportunity(
                source, True
            )

    original = snapshot(actor.id, sources)
    with pytest.raises(OpeningNotFound):
        snapshot("other", sources)
    with pytest.raises(OpeningConflict):
        snapshot(actor.id, sources.model_copy(update={"research_project_id": uuid4()}))
    checked(advance(client, card, "researching", "advance"))
    changed = snapshot(actor.id, sources)
    assert original.revision == 1 and changed.revision == 2
    assert original.event_hash != changed.event_hash and original.reason != changed.reason
