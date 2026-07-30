from __future__ import annotations

import json
from datetime import UTC, datetime

import httpx
import pytest
from test_client import _query_response

from wealth_quant_data import (
    AgentToolPolicyError,
    DataClient,
    DataScope,
    QueryRequest,
    RestrictedDataTools,
    RunRequest,
    SnapshotSelector,
    WriteConfirmation,
)


def _request(*, limit: int = 100, field_count: int = 2) -> QueryRequest:
    return QueryRequest(
        selector=SnapshotSelector.channel("cn_a_daily_bars", "research"),
        purpose="research",
        scope=DataScope(
            start=datetime(2025, 1, 1, tzinfo=UTC),
            end=datetime(2025, 1, 2, tzinfo=UTC),
        ),
        decision_time=datetime(2025, 1, 2, tzinfo=UTC),
        semantics={"price_adjustment": "raw"},
        selected_fields=tuple(f"field_{index}" for index in range(field_count)),
        limit=limit,
    )


def _run_request() -> RunRequest:
    return RunRequest(
        selection_mode="range",
        run_target="end_to_end",
        scope=DataScope(
            start=datetime(2025, 1, 1, tzinfo=UTC),
            end=datetime(2025, 1, 2, tzinfo=UTC),
        ),
        release_channel="research",
        reason="补齐研究行情",
    )


def test_agent_preview_is_bounded_before_transport() -> None:
    calls = 0

    def handler(_: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(200, json=_query_response())

    client = DataClient(
        base_url="https://data.example.test",
        token="secret",
        transport=httpx.MockTransport(handler),
    )
    tools = RestrictedDataTools(client)
    try:
        with pytest.raises(AgentToolPolicyError, match="最多返回 100 行"):
            tools.query_data_asset_preview(_request(limit=101))
        with pytest.raises(AgentToolPolicyError, match="最多选择 16 个字段"):
            tools.query_data_asset_preview(_request(field_count=17))
    finally:
        client.close()
    assert calls == 0


def test_agent_lineage_never_requests_consumers() -> None:
    seen_url: httpx.URL | None = None

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal seen_url
        seen_url = request.url
        return httpx.Response(
            200,
            json={
                "root_node_id": "snapshot:one",
                "nodes": [],
                "edges": [],
                "truncated": False,
                "include_consumers": False,
                "generated_at": "2025-01-01T00:00:00Z",
            },
        )

    client = DataClient(
        base_url="https://data.example.test",
        token="secret",
        transport=httpx.MockTransport(handler),
    )
    try:
        RestrictedDataTools(client).get_data_lineage(
            "11111111-1111-4111-8111-111111111111"
        )
    finally:
        client.close()

    assert seen_url is not None
    assert seen_url.params["include_consumers"] == "false"
    assert int(seen_url.params["max_nodes"]) <= 200


def test_agent_run_requires_host_confirmation_bound_to_same_reason() -> None:
    calls = 0
    verified_confirmation_ids: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        assert request.headers["idempotency-key"] == "run-key"
        payload = json.loads(request.content)
        assert payload["reason"] == "补齐研究行情"
        return httpx.Response(
            202,
            json={
                "run": {
                    "id": "66666666-6666-4666-8666-666666666666",
                    "status": "planned",
                },
                "reused": False,
                "firing": None,
            },
        )

    client = DataClient(
        base_url="https://data.example.test",
        token="secret",
        transport=httpx.MockTransport(handler),
    )
    tools_without_verifier = RestrictedDataTools(client)

    def verify_confirmation(confirmation: WriteConfirmation) -> bool:
        verified_confirmation_ids.append(confirmation.confirmation_id)
        return confirmation.confirmation_id == "approved-confirmation"

    tools = RestrictedDataTools(client, confirmation_verifier=verify_confirmation)
    request = _run_request()
    try:
        with pytest.raises(AgentToolPolicyError, match="未配置写操作确认器"):
            tools_without_verifier.create_asset_run(
                "cn_a_daily_bars",
                request,
                idempotency_key="run-key",
                confirmation=WriteConfirmation(
                    confirmation_id="approved-confirmation",
                    action="create_asset_run",
                    reason=request.reason,
                ),
            )
        with pytest.raises(AgentToolPolicyError, match="原因必须"):
            tools.create_asset_run(
                "cn_a_daily_bars",
                request,
                idempotency_key="run-key",
                confirmation=WriteConfirmation(
                    confirmation_id="approved-confirmation",
                    action="create_asset_run",
                    reason="另一个原因",
                ),
            )
        with pytest.raises(AgentToolPolicyError, match="宿主未确认"):
            tools.create_asset_run(
                "cn_a_daily_bars",
                request,
                idempotency_key="run-key",
                confirmation=WriteConfirmation(
                    confirmation_id="unapproved-confirmation",
                    action="create_asset_run",
                    reason=request.reason,
                ),
            )
        accepted = tools.create_asset_run(
            "cn_a_daily_bars",
            request,
            idempotency_key="run-key",
            confirmation=WriteConfirmation(
                confirmation_id="approved-confirmation",
                action="create_asset_run",
                reason=request.reason,
            ),
        )
    finally:
        client.close()

    assert accepted.run_id == "66666666-6666-4666-8666-666666666666"
    assert calls == 1
    assert verified_confirmation_ids == [
        "unapproved-confirmation",
        "approved-confirmation",
    ]
