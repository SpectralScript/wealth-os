from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from typing import cast

import httpx

from wealth_quant_data import (
    AsyncDataClient,
    DataAPIError,
    DataClient,
    DataScope,
    QueryRequest,
    SnapshotSelector,
)

SNAPSHOT_ID = "11111111-1111-4111-8111-111111111111"
RELEASE_ID = "22222222-2222-4222-8222-222222222222"


def _receipt(*, row_count: int = 1, result_hash: str = "sha256:result") -> dict[str, object]:
    return {
        "id": "33333333-3333-4333-8333-333333333333",
        "consumer_type": "data_preview",
        "consumer_id": "user:test",
        "purpose": "research",
        "data_asset_id": "44444444-4444-4444-8444-444444444444",
        "data_contract_id": "55555555-5555-4555-8555-555555555555",
        "data_contract_version": 3,
        "snapshot_id": SNAPSHOT_ID,
        "release_id": RELEASE_ID,
        "release_channel": "research",
        "release_generation": 7,
        "release_hash": "sha256:release",
        "scope": {"start": "2025-01-01T00:00:00Z", "end": "2025-01-02T00:00:00Z"},
        "decision_time": "2025-01-02T00:00:00Z",
        "semantics": {"price_adjustment": "raw"},
        "selected_fields": ["instrument_id", "close"],
        "manifest_hash": "sha256:manifest",
        "result_row_count": row_count,
        "result_truncated": False,
        "result_hash": result_hash,
        "quality_findings": [],
        "degraded": False,
        "fallback_details": {},
        "query_hash": "sha256:query",
        "receipt_hash": "sha256:receipt",
        "created_at": "2025-01-02T00:00:00Z",
        "persistence": "ephemeral_preview",
        "signature": {
            "algorithm": "ed25519",
            "key_id": "test-key",
            "signed_payload_hash": "sha256:signed",
            "signed_at": "2025-01-02T00:00:00Z",
            "signature": "signed-value",
        },
        "future_evidence": {"must": "survive"},
    }


def _query_response() -> dict[str, object]:
    return {
        "delivery_format": "json_records",
        "columns": ["instrument_id", "close"],
        "rows": [{"instrument_id": "i-1", "close": "10.2500"}],
        "row_count": 1,
        "truncated": False,
        "scanned_bytes": 128,
        "partition_count": 1,
        "data_asset_id": "44444444-4444-4444-8444-444444444444",
        "data_contract_id": "55555555-5555-4555-8555-555555555555",
        "data_contract_version": 3,
        "snapshot_id": SNAPSHOT_ID,
        "release_id": RELEASE_ID,
        "release_channel": "research",
        "release_generation": 7,
        "manifest_hash": "sha256:manifest",
        "receipt": _receipt(),
    }


def _query_request(*, limit: int = 100) -> QueryRequest:
    return QueryRequest(
        selector=SnapshotSelector.channel("cn_a_daily_bars", "research"),
        purpose="research",
        scope=DataScope(
            start=datetime(2025, 1, 1, tzinfo=UTC),
            end=datetime(2025, 1, 2, tzinfo=UTC),
            entity_ids=("i-1",),
        ),
        decision_time=datetime(2025, 1, 2, tzinfo=UTC),
        semantics={"price_adjustment": "raw"},
        selected_fields=("instrument_id", "close"),
        limit=limit,
    )


def test_query_preserves_full_receipt_and_uses_target_contract() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=_query_response())

    client = DataClient(
        base_url="https://data.example.test",
        token="top-secret",
        transport=httpx.MockTransport(handler),
    )
    try:
        result = client.query(_query_request())
    finally:
        client.close()

    assert seen[0].url.path == "/api/v1/data/query"
    assert seen[0].headers["authorization"] == "Bearer top-secret"
    assert "top-secret" not in repr(client)
    assert result.snapshot_id == SNAPSHOT_ID
    assert result.receipt.snapshot_id == SNAPSHOT_ID
    assert result.receipt.to_dict()["future_evidence"] == {"must": "survive"}
    assert result.to_dict()["receipt"] == _receipt()
    assert result.to_arrow().column_names == ["instrument_id", "close"]


def test_structured_api_error_does_not_leak_transport_details() -> None:
    transport = httpx.MockTransport(
        lambda _: httpx.Response(
            403,
            json={"detail": {"code": "permission_denied", "message": "无权访问。"}},
        )
    )
    client = DataClient(
        base_url="https://data.example.test",
        token="secret",
        transport=transport,
    )
    try:
        try:
            client.assets.get("cn_a_daily_bars")
        except DataAPIError as error:
            assert error.status_code == 403
            assert error.code == "permission_denied"
            assert error.message == "无权访问。"
        else:
            raise AssertionError("预期 DataAPIError。")
    finally:
        client.close()


def test_async_client_polls_run_until_terminal_without_blocking() -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        status = "running" if calls == 1 else "succeeded"
        return httpx.Response(
            200,
            json={
                "run": {
                    "id": "66666666-6666-4666-8666-666666666666",
                    "status": status,
                    "error_code": None,
                    "error_message": None,
                    "allowed_actions": [],
                },
                "tasks": [],
                "partitions": [],
                "recent_audits": [],
            },
        )

    async def scenario() -> None:
        async with AsyncDataClient(
            base_url="https://data.example.test",
            token=lambda: "rotated-token",
            transport=cast(httpx.AsyncBaseTransport, httpx.MockTransport(handler)),
        ) as client:
            result = await client.wait_for_run(
                "66666666-6666-4666-8666-666666666666",
                timeout=1,
                poll_interval=0.001,
            )
            assert result.status == "succeeded"

    asyncio.run(scenario())
    assert calls == 2
