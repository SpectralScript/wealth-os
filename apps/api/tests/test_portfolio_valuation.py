"""真实账本日终冻结、固定行情、估值往返与权限。"""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from unittest.mock import Mock

import pyarrow as pa
import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker
from wealth_quant import WorkspaceConfig, open_workspace
from wealth_quant.artifacts import ArtifactKind
from wealth_quant.data import BuildRecipe, DataKind, DataPartitionWrite, DataSpec, SourceSnapshot
from wealth_quant.data.arrow_stream import encode_partition
from wealth_quant.data.definitions.market import market_specs
from wealth_quant.portfolio import (
    PortfolioState,
    PortfolioValuationSnapshot,
    build_portfolio_valuation,
)

from app.api.v1.portfolio_valuations import router
from app.application.fixed_data import FixedDataBrowser
from app.application.source_control_contracts import CatalogPrincipal
from app.infrastructure.wealth_quant.dependencies import get_quant_gateway
from app.infrastructure.wealth_quant.gateway import WealthQuantGateway
from app.models import Account, AuditLog, CashMovement, PortfolioValuationRecord, Role
from app.models.program_run import ProgramRunRecord
from tests.test_external_facts import DECIDE, action, upload
from tests.test_external_facts import context as context

pytest_plugins = ["tests.test_program_run_execution"]
PATH = "/api/v1/portfolio-valuations"
FIXTURE = "os_p07_s06_fixed_close"
PRICES = {
    date(2026, 1, 2): {"SAMPLE-CN-STOCK": 1510.0, "SAMPLE-CN-ETF": 4.08},
    date(2026, 1, 5): {"SAMPLE-CN-STOCK": 1550.0, "SAMPLE-CN-ETF": 4.25},
}


def publish_prices(root: Path, variant: str) -> str:
    """为 S05 的合成账本发布完整或有已知异常的固定价格版本。"""
    spec = replace(market_specs()["daily_prices"], history_mode="complete")
    if variant == "late":
        spec = replace(spec, history_mode="current_restated")
    rows = [
        {
            "symbol": symbol,
            "trade_date": day,
            "known_at": datetime.combine(day, datetime.min.time(), UTC) + timedelta(hours=8),
            "open": close,
            "high": close,
            "low": close,
            "close": close,
            "previous_close": close,
            "volume": 100.0,
            "turnover": 1000.0,
            "exchange": "SYN",
            "currency": "CNY",
        }
        for day, prices in PRICES.items()
        for symbol, close in prices.items()
        if not (variant == "missing" and day.day == 5 and symbol.endswith("ETF"))
    ]
    if variant == "complete":
        rows.append(
            {**rows[-1], "close": 1.0, "known_at": rows[-1]["known_at"] + timedelta(days=1)}
        )
    if variant == "late":
        rows[-1]["known_at"] += timedelta(days=1)
    return publish_fixture_version(root, spec, rows)


def publish_fixture_version(
    root: Path, spec: DataSpec, rows: list[dict], *, partition_by_time: bool = False
) -> str:
    known = datetime(2026, 1, 7, tzinfo=UTC)
    groups: dict[str, list[dict]] = {"2026-01": rows}
    if partition_by_time:
        groups = {}
        for row in rows:
            day = row[spec.partition_time_field]
            key = day.strftime("%Y-%m" if spec.partition_unit.value == "month" else "%Y")
            groups.setdefault(key, []).append(row)
    partitions = []
    for key, group in sorted(groups.items()):
        batch = pa.RecordBatch.from_pylist(group, schema=spec.schema)
        payload, count = encode_partition([batch], schema=spec.schema, batch_rows=16)
        span = [row[spec.partition_time_field] for row in group] if partition_by_time else PRICES
        partitions.append(
            DataPartitionWrite(
                key={spec.partition_fields[0]: key},
                payload=payload,
                row_count=count,
                business_time_start=min(span),
                business_time_end=max(span) + timedelta(days=1),
            )
        )
    count = sum(partition.row_count for partition in partitions)
    with open_workspace(WorkspaceConfig(root=root)) as opened:
        repo = opened.data.repository
        artifact = opened.artifacts.put_json(
            ArtifactKind.DIAGNOSTICS, {"fixture": FIXTURE}, created_at=known
        )
        raw_name = (
            "valuation_synthetic_prices"
            if spec.name == "daily_prices"
            else "performance_fixture_index_prices"
        )
        raw_spec = replace(spec, name=raw_name, kind=DataKind.SOURCE)
        raw = repo.publish(
            spec=raw_spec,
            recipe=BuildRecipe(
                target=raw_spec.name,
                implementation_hash=artifact.artifact_hash,
                acquisition=True,
                parameters={"source_name": FIXTURE, "data_name": raw_name},
            ),
            environment={"fixture": FIXTURE},
            partitions=tuple(partitions),
        )
        source = SourceSnapshot(
            source_name=FIXTURE,
            raw_version_id=raw.version_id,
            data_name=raw.data_name,
            retrieved_at=known,
            content_hash=raw.content_hash,
            row_count=count,
            contract_hash=raw_spec.spec_hash,
        )
        assert repo.snapshots is not None and source.snapshot_id is not None
        repo.snapshots.publish_snapshot(source)
        version = repo.publish(
            spec=spec,
            recipe=BuildRecipe(
                target=spec.name,
                implementation_hash=artifact.artifact_hash,
                upstream_versions={"raw": raw.version_id},
                source_snapshots={FIXTURE: source.snapshot_id},
            ),
            environment={"fixture": FIXTURE},
            partitions=tuple(partitions),
        )
        return str(version.version_id)


def register_prices(browser, root, owner, variant):
    version = publish_prices(root, variant)
    return browser.register(
        CatalogPrincipal(f"user:{owner}", frozenset({"admin"})),
        item_code="cn_a_daily_bars",
        version_id=version,
        label=variant,
    )


@pytest.fixture
def evaluation(context, database, tmp_path):
    client, _, _, _ = context
    root = tmp_path / "prices"
    gateway = WealthQuantGateway(runtime_root=root)
    client.app.include_router(router, prefix="/api/v1")
    client.app.dependency_overrides[get_quant_gateway] = lambda: gateway
    browser = FixedDataBrowser(sessionmaker(database), gateway, "fixture")
    return context, root, gateway, browser


def command(context, reference):
    client, _, selector, _ = context
    listing = client.get(PATH, params=selector)
    assert listing.status_code == 200, listing.text
    return {
        **selector,
        "checkpoint_id": listing.json()["checkpoint"]["id"],
        "price_reference_id": reference,
    }


def test_真实账本两时点直接估值与冲销后回读(evaluation, database):
    context, root, _, browser = evaluation
    client, actor, selector, _ = context
    reference = register_prices(browser, root, "alice", "complete")
    opening = command(context, reference)
    first = client.post(PATH, json=opening)
    assert first.status_code == 201, first.text
    initial = first.json()
    assert initial["valuation"]["total_equity"] == "119180"

    batch = upload(context)["id"]
    confirmed = action(context, batch, "confirmation", DECIDE)
    assert confirmed.status_code == 200, confirmed.text
    posting = confirmed.json()["postings"][0]["id"]
    assert client.post(PATH, json=opening).status_code == 409
    current = command(context, reference)
    assert current["checkpoint_id"] == posting
    response = client.post(PATH, json=current)
    assert response.status_code == 201, response.text
    result = response.json()
    assert client.post(PATH, json=current).json() == result
    assert result["business_input"]["checkpoint"]["external_import_id"] == batch
    assert result["business_input"]["fx"]["rate"] == "1"
    assert result["business_input"]["price"]["history_mode"] == "complete"
    assert {row["close"] for row in result["business_input"]["price"]["prices"]} == {
        "1550.0",
        "4.25",
    }

    state = PortfolioState.from_dict(result["state"])
    direct = build_portfolio_valuation(state, base_currency="CNY")
    native = PortfolioValuationSnapshot.from_dict(result["valuation"])
    assert direct == native
    assert native.total_equity == Decimal("139880")
    assert native.total_market_value == Decimal("22425")
    assert native.cash == Decimal("117455")

    assert action(context, batch, "reversal", {**DECIDE, "expected_version": 1}).status_code == 200
    assert client.post(PATH, json=current).status_code == 409
    assert client.get(f"{PATH}/{result['id']}", params=selector).json() == result
    assert client.get(PATH, params=selector).json()["checkpoint"]["id"] == opening["checkpoint_id"]
    assert client.post(PATH, json=opening).json() == initial

    actor.roles = [Role(code="viewer")]
    assert client.post(PATH, json=opening).status_code == 403
    assert client.get(f"{PATH}/{result['id']}", params=selector).status_code == 200
    actor.id = "bob"
    assert client.get(f"{PATH}/{result['id']}", params=selector).status_code == 404
    with Session(database) as db:
        assert db.scalar(select(func.count()).select_from(PortfolioValuationRecord)) == 2
        assert db.scalar(select(func.count()).select_from(CashMovement)) == 3
        assert db.scalar(select(func.count()).select_from(ProgramRunRecord)) == 0
        assert (
            db.scalar(
                select(func.count())
                .select_from(AuditLog)
                .where(AuditLog.action == "portfolio.valuation_frozen")
            )
            == 2
        )


def test_缺价与未来修订可恢复且未授权引用不可用(evaluation, database):
    context, root, _, browser = evaluation
    client, _, selector, _ = context
    batch = upload(context)["id"]
    assert action(context, batch, "confirmation", DECIDE).status_code == 200

    ref = register_prices(browser, root, "bob", "complete")
    assert client.post(PATH, json=command(context, ref)).status_code == 404
    for variant, code in (("missing", "valuation_price_missing"), ("late", "valuation_price_time")):
        ref = register_prices(browser, root, "alice", variant)
        error = client.post(PATH, json=command(context, ref))
        assert error.status_code == 422, error.text
        assert error.json()["detail"]["code"] == code
    assert client.get(PATH, params=selector).json()["items"] == []
    ref = register_prices(browser, root, "alice", "complete")
    assert client.post(PATH, json=command(context, ref)).status_code == 201
    with Session(database) as db, db.begin():
        db.get(Account, selector["account_id"]).cash_balance += Decimal("1")
    assert client.post(PATH, json=command(context, ref)).status_code == 409


def test_非本币账户阻断估值及量化调用(context, database):
    client, _, selector, _ = context
    client.app.include_router(router, prefix="/api/v1")
    gateway = Mock()
    client.app.dependency_overrides[get_quant_gateway] = lambda: gateway
    with Session(database) as db, db.begin():
        db.get(Account, selector["account_id"]).currency = "USD"
    payload = command(context, "unavailable")
    response = client.post(PATH, json=payload)
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "valuation_fx_required"
    assert not gateway.mock_calls


def test_并发保存冻结输入只保留一份估值回执(evaluation, database):
    context, root, _, browser = evaluation
    client, _, _, _ = context
    reference = register_prices(browser, root, "alice", "complete")
    payload = command(context, reference)
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: client.post(PATH, json=payload), range(2)))
    assert [r.status_code for r in results] == [201, 201], [r.text for r in results]
    assert results[0].json() == results[1].json()
    with Session(database) as db:
        assert db.scalar(select(func.count()).select_from(PortfolioValuationRecord)) == 1
