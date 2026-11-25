"""P02-S02：真实固定版本、授权、有界分页和资源生命周期。"""

import json
from dataclasses import replace
from datetime import UTC, date, datetime
from pathlib import Path
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.dependencies.data_platform import get_data_platform_principal, get_fixed_data_browser
from app.application.fixed_data import FixedDataBrowser, FixedDataCorruptionError
from app.application.quant_gateway import (
    QuantFixedDataQuery,
    QuantGatewayArtifactError,
    QuantGatewayDependencyError,
    QuantGatewayInputError,
)
from app.application.source_control_contracts import (
    CatalogCursorError,
    CatalogNotFoundError,
    CatalogPermissionDeniedError,
    CatalogPrincipal,
    CatalogValidationError,
)
from app.infrastructure.wealth_quant.fixed_data_fixture import create_fixed_data_fixture
from app.infrastructure.wealth_quant.gateway import WealthQuantGateway
from app.main import create_app
from app.models.fixed_data import FixedDataAccessReference

ADMIN = CatalogPrincipal("user:admin", frozenset({"admin"}))
VIEWER = CatalogPrincipal("user:viewer", frozenset({"viewer"}))
ITEM = "cn_a_daily_bars"


@pytest.fixture
def sample(tmp_path):
    root = tmp_path / "quant"
    ids = create_fixed_data_fixture(root)
    gateway = WealthQuantGateway(runtime_root=root)
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    FixedDataAccessReference.__table__.create(engine)
    sessions = sessionmaker(engine, expire_on_commit=False)
    browser = FixedDataBrowser(sessions, gateway, "test-fixed-data-cursor-secret")
    ref = browser.register(
        ADMIN, item_code=ITEM, version_id=ids["complete"], label="合成日行情", shared=True
    )
    yield root, ids, gateway, browser, ref, sessions
    engine.dispose()


def request(version_id, **values):
    return replace(
        QuantFixedDataQuery(
            version_id=version_id,
            range_field="trade_date",
            range_start=date(2026, 10, 1),
            range_end=date(2026, 10, 13),
            columns=("symbol", "trade_date", "known_at", "close", "volume"),
        ),
        **values,
    )


def test_public_writer_is_deterministic_and_direct_query_matches_gateway(sample, tmp_path):
    import pyarrow as pa
    from wealth_quant import WorkspaceConfig, open_workspace
    from wealth_quant.data import DataVersionId, Query

    root, ids, gateway, browser, ref, _ = sample
    expected = json.loads(
        (Path(__file__).parent / "fixtures/wealth_os/fixed_data_browser/expected.json").read_text()
    )
    assert create_fixed_data_fixture(tmp_path / "second") == ids == expected["versions"]
    before = {str(p.relative_to(root)): p.read_bytes() for p in root.rglob("*") if p.is_file()}
    detail = browser.describe(VIEWER, ref)
    assert detail["version_id"] == ids["complete"]
    assert detail["physical_rows"] == 25
    assert detail["source_names"] == ("synthetic_local_fixture",)
    assert detail["fields"][3]["unit"] == "CNY/share"
    assert detail["fields"][4]["unit"] is None
    result = gateway.query_data_version(request(ids["complete"]))
    with open_workspace(WorkspaceConfig(root=root)) as opened:
        direct = opened.data.query(
            Query(
                data_version_id=DataVersionId(ids["complete"]),
                revision_view="latest_within_version",
                range_field="trade_date",
                range_start=date(2026, 10, 1),
                range_end=date(2026, 10, 13),
                columns=result.columns,
                streaming=True,
                batch_rows=256,
                maximum_rows=2000,
            ),
            maximum_scan_bytes=8 * 1024 * 1024,
        )
        with direct.batches as reader:
            values = pa.Table.from_batches(list(reader), schema=direct.schema).to_pylist()
        assert result.version_id == str(direct.version_id)
        assert result.query_hash == str(direct.query_hash)
        for actual, raw in zip(result.rows, values, strict=True):
            assert actual["symbol"] == raw["symbol"]
            assert actual["trade_date"] == raw["trade_date"].isoformat()
            assert actual["known_at"] == raw["known_at"].isoformat()
            assert actual["close"] == raw["close"]
            assert actual["volume"] == raw["volume"]
    assert result.query_hash == expected["latest_query_hash"]
    assert len(result.rows) == 24
    assert result.rows[0]["close"] is None and result.rows[0]["volume"] == 0
    assert result.rows[1]["close"] == 42.5
    assert before == {
        str(p.relative_to(root)): p.read_bytes() for p in root.rglob("*") if p.is_file()
    }


def test_revision_views_pit_securities_and_exclusive_end(sample):
    _, ids, gateway, _, _, _ = sample
    physical = gateway.query_data_version(
        request(ids["complete"], revision_view="physical_history")
    )
    assert len(physical.rows) == 25
    pit = gateway.query_data_version(
        request(
            ids["complete"],
            revision_view="point_in_time",
            as_of=datetime(2026, 10, 20, 9, tzinfo=UTC),
            symbol_field="symbol",
            symbols=("000001.SZ",),
            range_end=date(2026, 10, 3),
        )
    )
    assert len(pit.rows) == 2 and pit.rows[1]["close"] == 11
    empty = gateway.query_data_version(
        request(
            ids["complete"], revision_view="point_in_time", as_of=datetime(2026, 10, 19, tzinfo=UTC)
        )
    )
    assert not empty.rows
    with pytest.raises(QuantGatewayInputError):
        gateway.query_data_version(
            request(
                ids["current_restated"],
                revision_view="point_in_time",
                as_of=datetime(2026, 10, 20, tzinfo=UTC),
            )
        )


@pytest.mark.parametrize(
    "values",
    [
        {"range_end": date(2028, 1, 1)},
        {"range_start": date(2026, 10, 13)},
        {"range_field": "known_at"},
        {"columns": ("close", "close")},
        {"columns": ("absent",)},
        {"columns": ()},
        {"symbols": ("000001.SZ",)},
        {"symbol_field": "close", "symbols": ("a",)},
        {"revision_view": "point_in_time"},
        {"revision_view": "point_in_time", "as_of": datetime(2026, 10, 20)},
    ],
)
def test_invalid_or_unbounded_query_is_rejected(sample, values):
    _, ids, gateway, _, _, _ = sample
    with pytest.raises(QuantGatewayInputError):
        gateway.query_data_version(request(ids["complete"], **values))


def test_permission_pagination_and_cursor_binding(sample):
    _, ids, gateway, browser, ref, sessions = sample
    private = browser.register(
        ADMIN, item_code=ITEM, version_id=ids["current_restated"], label="本人版本"
    )
    assert len(browser.list_versions(VIEWER, ITEM)["items"]) == 1
    with pytest.raises(CatalogNotFoundError):
        browser.describe(VIEWER, private)
    denied = Mock(side_effect=AssertionError("越权不得触达量化库"))
    original = gateway.query_data_version
    gateway.query_data_version = denied
    with pytest.raises(CatalogNotFoundError):
        browser.preview(VIEWER, private, request(ids["current_restated"]))
    denied.assert_not_called()
    gateway.query_data_version = original
    with pytest.raises(CatalogPermissionDeniedError):
        browser.list_versions(CatalogPrincipal("user:x", frozenset({"unknown"})), ITEM)
    with pytest.raises(CatalogPermissionDeniedError):
        browser.register(VIEWER, item_code=ITEM, version_id=ids["complete"], label="越权")
    listing = browser.list_versions(ADMIN, ITEM, limit=1)
    assert listing["next_cursor"]
    assert (
        len(browser.list_versions(ADMIN, ITEM, limit=1, cursor=listing["next_cursor"])["items"])
        == 1
    )
    first = browser.preview(VIEWER, ref, request(ids["complete"]), limit=20)
    second = browser.preview(
        VIEWER, ref, request(ids["complete"]), limit=20, cursor=first["next_cursor"]
    )
    assert len(first["rows"]) == 20 and len(second["rows"]) == 4
    assert first["query_hash"] == second["query_hash"]
    for principal, query, limit, cursor in (
        (ADMIN, request(ids["complete"]), 20, first["next_cursor"]),
        (VIEWER, request(ids["complete"], columns=("close",)), 20, first["next_cursor"]),
        (VIEWER, request(ids["complete"]), 10, first["next_cursor"]),
        (VIEWER, request(ids["complete"]), 20, first["next_cursor"][:-5] + "abcde"),
        (VIEWER, request(ids["complete"]), 20, listing["next_cursor"]),
    ):
        with pytest.raises(CatalogCursorError):
            browser.preview(principal, ref, query, limit=limit, cursor=cursor)
    with sessions() as session, session.begin():
        stored = session.get(FixedDataAccessReference, ref)
        stored.shared = False
    with pytest.raises(CatalogNotFoundError):
        browser.preview(VIEWER, ref, request(ids["complete"]), cursor=first["next_cursor"])
    with pytest.raises(CatalogValidationError):
        browser.preview(ADMIN, ref, request(ids["raw_version"]))


@pytest.mark.parametrize("target", ["manifest", "blob", "upstream"])
def test_missing_or_corrupt_technical_references_fail_without_path_leak(sample, target):
    from wealth_quant import WorkspaceConfig, open_workspace
    from wealth_quant.data import DataVersionId
    from wealth_quant.data.storage import blob_storage_key, version_manifest_key

    root, ids, _, browser, ref, _ = sample
    if target == "blob":
        with open_workspace(WorkspaceConfig(root=root)) as opened:
            version = opened.data.repository.get(DataVersionId(ids["complete"]))
            path = root / "data" / blob_storage_key(version.partitions[0].blob_id)
        path.write_bytes(b"corrupt")
    else:
        path = (
            root
            / "data"
            / version_manifest_key(
                DataVersionId(ids["complete" if target == "manifest" else "raw_version"])
            )
        )
        path.unlink()
    with pytest.raises(FixedDataCorruptionError) as caught:
        browser.preview(VIEWER, ref, request(ids["complete"]))
    assert str(root) not in str(caught.value)


def test_reader_and_workspace_close_after_success_and_serialization_error(sample, monkeypatch):
    from wealth_quant.data import QueryResult
    from wealth_quant.workspace import Workspace

    import app.infrastructure.wealth_quant.fixed_data as adapter

    _, ids, gateway, _, _, _ = sample
    closed = []
    original_close = Workspace.close

    def close(opened):
        original_close(opened)
        closed.append(opened.closed)

    monkeypatch.setattr(Workspace, "close", close)
    reader_closed = []
    original_batches = QueryResult.batches.fget

    class Reader:
        def __init__(self, reader):
            self.reader = reader

        def __iter__(self):
            return iter(self.reader)

        def close(self):
            self.reader.close()
            reader_closed.append(True)

    monkeypatch.setattr(
        QueryResult, "batches", property(lambda result: Reader(original_batches(result)))
    )
    gateway.query_data_version(request(ids["complete"]))
    monkeypatch.setattr(adapter, "_scalar", Mock(side_effect=QuantGatewayArtifactError("投影失败")))
    with pytest.raises(QuantGatewayArtifactError):
        gateway.query_data_version(request(ids["complete"]))
    assert closed == [True, True] and reader_closed == [True, True]


def test_row_response_and_scan_budgets_are_failure_gates(sample, monkeypatch):
    import app.infrastructure.wealth_quant.fixed_data as adapter

    _, ids, gateway, _, _, _ = sample
    for name, value in (("MAX_ROWS", 1), ("MAX_SCAN_BYTES", 1), ("MAX_RESPONSE_BYTES", 1)):
        with monkeypatch.context() as patch:
            patch.setattr(adapter, name, value)
            with pytest.raises(QuantGatewayInputError):
                gateway.query_data_version(request(ids["complete"]))


def test_http_contract_preview_and_negative_paths(sample, monkeypatch):
    _, _, gateway, browser, ref, _ = sample
    app = create_app()
    app.dependency_overrides[get_data_platform_principal] = lambda: VIEWER
    app.dependency_overrides[get_fixed_data_browser] = lambda: browser
    body = {
        "range_field": "trade_date",
        "range_start": "2026-10-01",
        "range_end": "2026-10-13",
        "columns": ["symbol", "close", "volume"],
        "limit": 20,
    }
    with TestClient(app) as client:
        listing = client.get(f"/api/v1/data/versions?item_code={ITEM}")
        assert listing.status_code == 200 and listing.json()["items"][0]["id"] == ref
        assert client.get(f"/api/v1/data/versions/{ref}").status_code == 200

        def duplicate_describe(*args, **kwargs):
            pytest.fail("预览应直接从本人授权绑定查询，由公共查询校验版本。")

        monkeypatch.setattr(gateway, "describe_data_version", duplicate_describe)
        response = client.post(f"/api/v1/data/versions/{ref}/preview", json=body)
        assert response.status_code == 200
        assert response.json()["rows"][0] == {"symbol": "000001.SZ", "close": None, "volume": 0}
        assert (
            client.post(
                f"/api/v1/data/versions/{ref}/preview", json={**body, "cursor": "invalid"}
            ).status_code
            == 422
        )
        assert (
            client.post(
                f"/api/v1/data/versions/{ref}/preview", json={**body, "limit": 51}
            ).status_code
            == 422
        )
        assert (
            client.post(
                f"/api/v1/data/versions/{ref}/preview", json={**body, "path": "/tmp"}
            ).status_code
            == 422
        )
        response = client.post("/api/v1/data/versions/not-visible/preview", json=body)
        assert response.status_code == 404
        assert client.get("/api/v1/data/versions/not-visible").status_code == 404


def test_missing_root_is_not_created(tmp_path):
    root = tmp_path / "absent"
    with pytest.raises(QuantGatewayDependencyError):
        WealthQuantGateway(runtime_root=root).describe_data_version("sha256:" + "a" * 64)
    assert not root.exists()
