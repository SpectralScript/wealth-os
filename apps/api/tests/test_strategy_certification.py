"""验证策略方案、研究计算、归档核对与权限边界。"""

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest

from app.application.strategy_certification import StrategyCertifications
from app.application.strategy_certification_examples import synthetic_packet
from app.application.strategy_versions import StrategyVersionConflict
from app.domain.research_validation import ResearchBacktestTrace
from app.domain.strategy_certification import (
    CertificationDay,
    CertificationReceipt,
    CertificationRegistration,
)
from app.infrastructure.wealth_quant.gateway import WealthQuantGateway
from app.models import Role
from tests.test_research_judgments import evidence, post
from tests.test_research_projects import case  # noqa: F401
from tests.test_research_synthesis import synthesis  # noqa: F401
from tests.test_strategy_evidence import assessment  # noqa: F401
from tests.test_strategy_versions import installed  # noqa: F401

pytest_plugins = ["tests.test_program_run_execution"]


def make_plan(command):
    plan, packet = synthetic_packet(WealthQuantGateway())
    trials = tuple(
        row.model_copy(
            update={
                "parameter_overrides": {
                    "lookback_sessions": {"neighbor_a": 19, "neighbor_b": 21}.get(
                        row.code, index + 23
                    )
                }
            }
        )
        if row.role not in {"primary", "cost_stress"}
        else row
        for index, row in enumerate(plan.trials)
    )
    return plan.model_copy(
        update={
            "project_id": UUID(command["project_id"]),
            "sub_strategy": "B2",
            "trials": trials,
        }
    ), packet


def test_历史方案只计算研究结果_同一版本不能事后换阈值或覆盖回执(assessment):  # noqa: F811
    client, actor, url, project, _, _, command = assessment
    endpoint = url.replace("/evidence-review", "/certification")
    assert client.get(endpoint + "/export").status_code == 404
    demo = client.get(endpoint + "/example").json()
    assert demo["origin"] == "synthetic"
    assert len(demo["report"]["checks"]) == 8
    assert not next(
        item["passed"] for item in demo["report"]["checks"] if item["code"] == "stability"
    )
    source = client.post(
        project + "/references",
        json={
            "kind": "obsidian",
            "title": "公开行业轮动研究",
            "known_at": "2024-01-01T00:00:00Z",
            "uri": "obsidian://open?vault=Study&file=sector",
        },
    ).json()
    assert (
        client.put(
            f"{project}/references/{source['id']}/availability",
            json={
                "available": True,
            },
        ).status_code
        == 200
    )
    fact = post(client, project + "/evidence", "cert-external", evidence(source["id"])).json()
    plan, packet = make_plan(command)
    payload = plan.model_dump(mode="json")
    payload["external_evidence_id"] = fact["id"]
    saved = client.put(endpoint + "/plan", json=payload)
    assert saved.status_code == 200, saved.text
    registration = saved.json()
    assert "etf_listing" in registration["study"]["required_data"]
    assert "sector_membership" in registration["study"]["required_data"]
    assert client.put(endpoint + "/plan", json=payload).json() == registration
    after_result = {**payload, "policy": {**payload["policy"], "alpha": 0.04}}
    assert client.put(endpoint + "/plan", json=after_result).status_code == 409
    submitted = packet.model_dump(mode="json")
    result = client.post(endpoint + "/result", json=submitted)
    assert result.status_code == 200, result.text
    finding = result.json()
    assert len(finding["report"]["checks"]) == 8
    assert finding["report"]["point_in_time_issues"]
    assert client.post(endpoint + "/result", json=submitted).json() == finding
    assert client.post(endpoint + "/result", json={**submitted, "trades": []}).status_code == 409
    exported = client.get(endpoint + "/export").json()
    assert exported["registration"] == registration
    assert exported["finding"] == finding
    assert exported["submission"] == submitted
    view = client.get(url).json()["certification"]
    assert view["level"] == "L1" and not view["l6_ready"]
    assert client.put(url, json=command).status_code == 409

    actor.roles = [Role(code="viewer")]
    assert client.get(endpoint + "/export").status_code == 200
    assert client.put(endpoint + "/plan", json=payload).status_code == 403
    actor.id = "bob"
    assert client.get(endpoint + "/export").status_code == 404
    assert client.get(endpoint + "/example").status_code == 404


def test_正式方案阻止既有留出与未结束前向_源校验不能用导入声明代替(assessment, monkeypatch):  # noqa: F811
    client, _, url, _, _, _, command = assessment
    endpoint = url.replace("/evidence-review", "/certification")
    plan, packet = make_plan(command)
    plan = plan.model_copy(update={"validation_type": "prospective"})
    payload = plan.model_dump(mode="json")
    assert client.put(endpoint + "/plan", json=payload).status_code == 409

    now = [datetime(2023, 1, 2, tzinfo=UTC)]
    monkeypatch.setattr("app.application.strategy_certification.certification_now", lambda: now[0])
    assert client.put(endpoint + "/plan", json=payload).status_code == 200
    packet_json = packet.model_dump(mode="json")
    premature = client.post(endpoint + "/result", json=packet_json)
    assert premature.status_code == 409 and "尚未结束" in premature.text
    now[0] = datetime(2025, 1, 1, tzinfo=UTC)
    manual = client.post(endpoint + "/result", json=packet_json)
    assert manual.status_code == 409 and "原生归档" in manual.text
    unverified = client.post(endpoint + "/result", json={**packet_json, "origin": "managed"})
    assert unverified.status_code == 409 and "交易日历版本" in unverified.text


def test_原生归档核对同参数同日成本成交及前向信号时间():
    gateway = WealthQuantGateway()
    study, _ = synthetic_packet(gateway)
    version, proof = uuid4(), uuid4()
    artifact = "sha256:" + "1" * 64
    parameters = "sha256:" + "2" * 64
    start = datetime(2024, 1, 1, tzinfo=UTC)
    open_at = start + timedelta(days=2)
    day = date(2024, 1, 3)
    registration = CertificationRegistration(
        strategy_version_id=version,
        artifact_id=artifact,
        plan_hash=artifact,
        registered_at=start,
        study=study,
        parameter_hashes={"main": parameters},
        artifact_ids={"main": artifact},
        version_ids={"main": version},
    )
    receipt = CertificationReceipt(trial="main", segment="forward", evidence_id=proof)
    trace = ResearchBacktestTrace(
        strategy_version_id=version,
        strategy_artifact_id=artifact,
        parameters_hash=parameters,
        market_policy="archived_sse_main_v1",
        start=day,
        end=day + timedelta(days=1),
        strategy_run_created_at=start,
        strategy_run_finished_at=open_at - timedelta(hours=1),
        signal_generated_at=start + timedelta(days=1),
        first_session_open_at=open_at,
        daily_certification={
            day: (Decimal(".01"), Decimal(".20"), Decimal(".001"), Decimal(".60"), 1000, 800)
        },
    )
    point = CertificationDay(
        day=day,
        net=0.01,
        turnover=0.20,
        cost_rate=0.001,
        cash_weight=0.60,
        requested=1000,
        filled=800,
    )
    verify = StrategyCertifications._receipt_matches
    expected = [day.isoformat()]
    assert verify(receipt, trace, (point,), expected, registration)
    assert not verify(
        receipt, trace, (point.model_copy(update={"cost_rate": 0.0001}),), expected, registration
    )
    assert not verify(
        receipt,
        trace.model_copy(update={"strategy_run_finished_at": open_at}),
        (point,),
        expected,
        registration,
    )
    assert not verify(receipt, trace, (point,), [], registration)


def test_正式日历必须连续覆盖自然日且开市日精确对应预注册(monkeypatch):
    plan, _ = synthetic_packet(WealthQuantGateway())
    cutoff = datetime(2025, 1, 1, tzinfo=UTC)
    reference = SimpleNamespace(
        item_code="cn_a_trade_calendar", version_id="calendar-v", workspace_key="ws"
    )
    monkeypatch.setattr(
        "app.application.strategy_certification.visible_fixed_data_reference", lambda *_: reference
    )
    service = SimpleNamespace(db=None, versions=SimpleNamespace(owner="alice"))
    lost = set()
    trading_days = set(plan.calendar)

    def query(command):
        assert command.revision_view == "point_in_time" and command.as_of == cutoff
        assert command.symbols == ("SSE",)
        rows = []
        for offset in range((command.range_end - command.range_start).days):
            day = command.range_start + timedelta(days=offset)
            if day not in lost:
                rows.append(
                    {
                        "calendar_date": day,
                        "calendar_id": "sse",
                        "exchange": "SSE",
                        "security_type": "stock",
                        "known_at": "2023-01-01T00:00:00Z",
                        "is_open": day in trading_days,
                    }
                )
        return SimpleNamespace(
            version_id="calendar-v", source_identity="source", rows=rows, query_hash="query"
        )

    gateway = SimpleNamespace(
        describe_data_version=lambda *_, **__: SimpleNamespace(
            data_name="trading_calendar",
            history_mode="complete",
            source_identity="source",
        ),
        query_data_version=query,
    )
    identifier = uuid4()
    confirmed = StrategyCertifications._confirm_calendar(
        service, plan, identifier, gateway, cutoff=cutoff
    )
    assert confirmed.reference_id == identifier and confirmed.query_hashes == ("query",)
    lost.add(plan.calendar[10])
    with pytest.raises(StrategyVersionConflict, match="连续覆盖"):
        StrategyCertifications._confirm_calendar(service, plan, identifier, gateway, cutoff=cutoff)
