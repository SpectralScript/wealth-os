from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import timedelta
from pathlib import Path
from typing import cast

import sqlalchemy as sa
from fastapi.testclient import TestClient
from test_data_platform_quality_models import failed_result, open_issue
from test_data_platform_snapshot_releases import dataset_snapshot
from test_data_platform_source_selection_models import data_asset, data_contract

from app.api.dependencies.data_platform import (
    get_data_platform_principal,
    get_data_platform_publication_service,
)
from app.application.data import (
    CatalogPrincipal,
    DataPlatformUnitOfWorkFactory,
    DataPublicationService,
)
from app.domain.data import (
    AssetCheckResult,
    AssetKey,
    AssetRelease,
    AssetReleaseHead,
    ContractVersion,
    DatasetSnapshot,
    QualityIssue,
    ReleaseChannel,
)
from app.infrastructure.data import (
    DATA_PLATFORM_SCHEMA,
    DataPlatformBase,
    SqlAlchemyAssetCheckResultRepository,
    SqlAlchemyQualityIssueRepository,
)
from app.main import create_app


class _AssetRepository:
    def __init__(self, asset) -> None:  # type: ignore[no-untyped-def]
        self.asset = asset

    def get(self, asset_id: str):  # type: ignore[no-untyped-def]
        return self.asset if self.asset.id == asset_id else None

    def get_by_key(self, asset_key: AssetKey):  # type: ignore[no-untyped-def]
        return self.asset if self.asset.asset_key == asset_key else None


class _ContractRepository:
    def __init__(self, contract) -> None:  # type: ignore[no-untyped-def]
        self.contract = contract

    def get_revision(
        self,
        asset_key: AssetKey,
        version: ContractVersion,
    ):  # type: ignore[no-untyped-def]
        if asset_key == data_asset().asset_key and version == self.contract.version:
            return self.contract
        return None


class _CheckResultRepository:
    def __init__(self, rows: list[AssetCheckResult]) -> None:
        self.rows = rows

    def list_page(self, **values):  # type: ignore[no-untyped-def]
        rows = [
            row
            for row in self.rows
            if row.data_asset_id == values["data_asset_id"]
            and (values["status"] is None or row.status.value == values["status"])
            and (values["severity"] is None or row.severity.value == values["severity"])
            and (values["run_id"] is None or row.run_id == values["run_id"])
        ]
        if values.get("before_completed_at") is not None:
            rows = [
                row
                for row in rows
                if (row.completed_at, row.id)
                < (values["before_completed_at"], values["before_id"])
            ]
        return tuple(
            sorted(rows, key=lambda row: (row.completed_at, row.id), reverse=True)[
                : values["limit"]
            ]
        )

    def count_filtered(self, **values) -> int:  # type: ignore[no-untyped-def]
        return len(self.list_page(**values, limit=10_000))


class _QualityIssueRepository:
    def __init__(self, issue: QualityIssue) -> None:
        self.issue = issue

    def get(self, issue_id: str) -> QualityIssue | None:
        return self.issue if self.issue.id == issue_id else None

    def list_page(self, **values):  # type: ignore[no-untyped-def]
        if values["status"] is not None and self.issue.status.value != values["status"]:
            return ()
        if values["owner"] is not None and self.issue.owner != values["owner"]:
            return ()
        return (self.issue,)

    def count_filtered(self, **values) -> int:  # type: ignore[no-untyped-def]
        return len(self.list_page(**values))

    def update(self, issue: QualityIssue, *, expected_lock_version: int) -> bool:
        if self.issue.lock_version != expected_lock_version:
            return False
        self.issue = issue
        return True


class _SnapshotRepository:
    def __init__(self, snapshot: DatasetSnapshot) -> None:
        self.snapshot = snapshot

    def get(self, snapshot_id: str) -> DatasetSnapshot | None:
        return self.snapshot if self.snapshot.id == snapshot_id else None

    def list_page(self, **values):  # type: ignore[no-untyped-def]
        if (
            values["data_asset_id"] is not None
            and self.snapshot.data_asset_id != values["data_asset_id"]
        ):
            return ()
        if values["degraded"] is not None and self.snapshot.degraded != values["degraded"]:
            return ()
        return (self.snapshot,)

    def count_filtered(self, **values) -> int:  # type: ignore[no-untyped-def]
        return len(self.list_page(**values))


class _ReleaseRepository:
    def __init__(self) -> None:
        self.rows: dict[str, AssetRelease] = {}

    def get(self, release_id: str) -> AssetRelease | None:
        return self.rows.get(release_id)

    def append(self, release: AssetRelease) -> None:
        self.rows[release.id] = release

    def list_page(self, **values):  # type: ignore[no-untyped-def]
        rows = tuple(self.rows.values())
        return tuple(
            row
            for row in rows
            if (
                values["data_asset_id"] is None
                or row.data_asset_id == values["data_asset_id"]
            )
            and (values["channel"] is None or row.channel is values["channel"])
        )

    def count_filtered(self, **values) -> int:  # type: ignore[no-untyped-def]
        return len(self.list_page(**values))


class _ReleaseHeadRepository:
    def __init__(self) -> None:
        self.rows: dict[tuple[str, ReleaseChannel], AssetReleaseHead] = {}

    def get(
        self,
        data_asset_id: str,
        channel: ReleaseChannel,
    ) -> AssetReleaseHead | None:
        return self.rows.get((data_asset_id, channel))

    def initialize(self, head: AssetReleaseHead) -> None:
        self.rows[(head.data_asset_id, head.channel)] = head

    def compare_and_swap(
        self,
        head: AssetReleaseHead,
        *,
        expected_generation: int,
        expected_lock_version: int,
    ) -> bool:
        current = self.get(head.data_asset_id, head.channel)
        if current is None or (
            current.generation,
            current.lock_version,
        ) != (expected_generation, expected_lock_version):
            return False
        self.rows[(head.data_asset_id, head.channel)] = head
        return True


@dataclass
class _State:
    data_assets: _AssetRepository
    data_contracts: _ContractRepository
    asset_check_results: _CheckResultRepository
    quality_issues: _QualityIssueRepository
    dataset_snapshots: _SnapshotRepository
    asset_releases: _ReleaseRepository
    asset_release_heads: _ReleaseHeadRepository


class _UnitOfWork:
    def __init__(self, state: _State) -> None:
        self.__dict__.update(state.__dict__)

    def __enter__(self) -> _UnitOfWork:
        return self

    def __exit__(self, *_args: object) -> None:
        return None

    def flush(self) -> None:
        return None

    def commit(self) -> None:
        return None

    def rollback(self) -> None:
        return None


def _context() -> tuple[DataPublicationService, _State]:
    asset = data_asset()
    contract = replace(
        data_contract(),
        access_policy={
            "purposes": ["research", "backtest", "risk", "performance", "trading"]
        },
        normalization_semantics={"price_basis": "raw"},
        definition_hash=None,
    )
    snapshot = replace(
        dataset_snapshot(),
        data_asset_id=asset.id,
        data_contract_id=contract.id,
        data_contract_version=contract.version.value,
        quality_summary={"status": "passed", "blocked": False},
        manifest_hash=None,
    )
    result = replace(
        failed_result(),
        data_asset_id=asset.id,
        data_contract_id=contract.id,
        result_hash=None,
    )
    newer_result = replace(
        result,
        id="fd000000-0000-0000-0000-000000000002",
        completed_at=result.completed_at + timedelta(seconds=1),
        result_hash=None,
    )
    issue = replace(
        open_issue(),
        data_asset_id=asset.id,
        data_contract_id=contract.id,
        result_ids=(result.id,),
    )
    state = _State(
        data_assets=_AssetRepository(asset),
        data_contracts=_ContractRepository(contract),
        asset_check_results=_CheckResultRepository([result, newer_result]),
        quality_issues=_QualityIssueRepository(issue),
        dataset_snapshots=_SnapshotRepository(snapshot),
        asset_releases=_ReleaseRepository(),
        asset_release_heads=_ReleaseHeadRepository(),
    )
    factory = cast(
        DataPlatformUnitOfWorkFactory,
        lambda: _UnitOfWork(state),
    )
    return (
        DataPublicationService(
            factory,
            clock=lambda: snapshot.created_at + timedelta(minutes=10),
        ),
        state,
    )


def _client(
    service: DataPublicationService,
) -> tuple[TestClient, dict[str, CatalogPrincipal]]:
    app = create_app()
    principal = {
        "value": CatalogPrincipal(
            subject="user:quality-admin",
            roles=frozenset({"admin"}),
        )
    }
    app.dependency_overrides[get_data_platform_publication_service] = lambda: service
    app.dependency_overrides[get_data_platform_principal] = lambda: principal["value"]
    return TestClient(app), principal


def _fitness_payload(snapshot: DatasetSnapshot) -> dict[str, object]:
    return {
        "snapshot_id": snapshot.id,
        "purpose": "trading",
        "scope": {
            "start": snapshot.coverage.time_range.start.isoformat(),
            "end": snapshot.coverage.time_range.end.isoformat(),
            "partitions": [
                partition.to_canonical_value()
                for partition in snapshot.coverage.partitions
            ],
            "entity_ids": list(snapshot.coverage.entity_ids),
        },
        "decision_time": snapshot.as_of.isoformat(),
        "requested_semantics": {"price_basis": "raw"},
    }


def test_quality_disposition_does_not_rewrite_check_result_and_conflict_is_structured() -> None:
    service, state = _context()
    client, _ = _client(service)
    result_hash = state.asset_check_results.rows[0].result_hash
    issue_id = state.quality_issues.issue.id

    acknowledged = client.post(
        f"/api/v1/data/quality-issues/{issue_id}/dispositions",
        json={"action": "acknowledge", "expected_lock_version": 1},
    )
    assert acknowledged.status_code == 200
    assert acknowledged.json()["status"] == "acknowledged"
    assert state.asset_check_results.rows[0].result_hash == result_hash

    stale = client.post(
        f"/api/v1/data/quality-issues/{issue_id}/dispositions",
        json={
            "action": "resolve",
            "expected_lock_version": 1,
            "resolution": "已重跑并确认唯一键恢复。",
        },
    )
    assert stale.status_code == 409
    assert stale.json()["detail"]["code"] == "release_conflict"


def test_production_release_requires_admin_confirmation_and_server_revalidated_fitness() -> None:
    service, state = _context()
    client, principal = _client(service)
    snapshot = state.dataset_snapshots.snapshot
    fitness_payload = _fitness_payload(snapshot)

    evaluation_response = client.post(
        f"/api/v1/data/assets/{data_asset().asset_key.value}/fitness-evaluations",
        json=fitness_payload,
    )
    assert evaluation_response.status_code == 200
    evaluation = evaluation_response.json()
    assert evaluation["decision"] == "allowed"
    assert evaluation["release_id"] is None

    principal["value"] = CatalogPrincipal(
        subject="user:quality-viewer",
        roles=frozenset({"viewer"}),
    )
    denied = client.post(
        f"/api/v1/data/snapshots/{snapshot.id}/releases",
        json={
            "channel": "production",
            "expected_generation": 0,
            "expected_lock_version": 0,
            "publication_reason": "initial_production_publish",
        },
    )
    assert denied.status_code == 403

    principal["value"] = CatalogPrincipal(
        subject="user:quality-admin",
        roles=frozenset({"admin"}),
    )
    unconfirmed = client.post(
        f"/api/v1/data/snapshots/{snapshot.id}/releases",
        json={
            "channel": "production",
            "expected_generation": 0,
            "expected_lock_version": 0,
            "publication_reason": "initial_production_publish",
            "fitness": fitness_payload,
            "expected_fitness_evaluation_hash": evaluation["evaluation_hash"],
            "fitness_evaluated_at": evaluation["evaluated_at"],
        },
    )
    assert unconfirmed.status_code == 422

    published = client.post(
        f"/api/v1/data/snapshots/{snapshot.id}/releases",
        json={
            "release_id": "fa000000-0000-0000-0000-000000000001",
            "channel": "production",
            "expected_generation": 0,
            "expected_lock_version": 0,
            "publication_reason": "initial_production_publish",
            "confirmation": "publish_production",
            "fitness": fitness_payload,
            "expected_fitness_evaluation_hash": evaluation["evaluation_hash"],
            "fitness_evaluated_at": evaluation["evaluated_at"],
        },
    )
    assert published.status_code == 201
    assert published.json()["release"]["generation"] == 1
    assert (
        published.json()["release"]["fitness_evidence"]["fitness_evaluation_hash"]
        == evaluation["evaluation_hash"]
    )

    stale = client.post(
        f"/api/v1/data/snapshots/{snapshot.id}/releases",
        json={
            "release_id": "fa000000-0000-0000-0000-000000000002",
            "channel": "production",
            "expected_generation": 0,
            "expected_lock_version": 0,
            "publication_reason": "stale_concurrent_publish",
            "confirmation": "publish_production",
            "fitness": fitness_payload,
            "expected_fitness_evaluation_hash": evaluation["evaluation_hash"],
            "fitness_evaluated_at": evaluation["evaluated_at"],
        },
    )
    assert stale.status_code == 409
    assert stale.json()["detail"]["code"] == "release_conflict"


def test_target_routes_use_target_dtos_and_do_not_expose_manifest_uri(tmp_path: Path) -> None:
    del tmp_path
    service, state = _context()
    client, _ = _client(service)

    results = client.get(
        f"/api/v1/data/assets/{data_asset().asset_key.value}/check-results"
    )
    issues = client.get("/api/v1/data/quality-issues")
    snapshots = client.get("/api/v1/data/snapshots")
    assert results.status_code == issues.status_code == snapshots.status_code == 200
    assert results.json()["total"] == 2
    assert issues.json()["items"][0]["allowed_actions"]
    assert "manifest_uri" not in snapshots.json()["items"][0]

    schema = client.app.openapi()  # type: ignore[union-attr]
    expected_paths = {
        "/api/v1/data/assets/{asset_key}/check-results",
        "/api/v1/data/assets/{asset_key}/fitness-evaluations",
        "/api/v1/data/quality-issues",
        "/api/v1/data/quality-issues/{issue_id}/dispositions",
        "/api/v1/data/snapshots",
        "/api/v1/data/snapshots/{snapshot_id}/releases",
        "/api/v1/data/releases",
    }
    assert expected_paths <= set(schema["paths"])
    assert state.asset_releases.rows == {}


def test_check_result_pagination_cursor_is_stable_and_filter_bound() -> None:
    service, _ = _context()
    client, _ = _client(service)
    path = f"/api/v1/data/assets/{data_asset().asset_key.value}/check-results"

    first = client.get(path, params={"limit": 1})
    assert first.status_code == 200
    cursor = first.json()["next_cursor"]
    assert cursor is not None
    second = client.get(path, params={"limit": 1, "cursor": cursor})
    assert second.status_code == 200
    assert (
        second.json()["items"][0]["id"]
        != first.json()["items"][0]["id"]
    )

    rebound = client.get(
        path,
        params={"limit": 1, "cursor": cursor, "severity": "warning"},
    )
    assert rebound.status_code == 422
    assert rebound.json()["detail"]["code"] == "invalid_request"


def test_route_module_keeps_application_only_boundary() -> None:
    route_source = (
        Path(__file__).resolve().parents[1] / "app/api/v1/data_platform.py"
    ).read_text()
    assert "app.infrastructure" not in route_source
    assert "app.domain" not in route_source
    assert "legacy" not in route_source.lower()


def test_quality_repository_batch_load_has_no_n_plus_one() -> None:
    engine = sa.create_engine("sqlite://")
    mapped = engine.execution_options(schema_translate_map={DATA_PLATFORM_SCHEMA: None})
    DataPlatformBase.metadata.create_all(mapped)
    with sa.orm.Session(bind=mapped) as session:
        results = [
            replace(
                failed_result(),
                id=f"fb000000-0000-0000-0000-{index:012d}",
                result_hash=None,
            )
            for index in range(1, 4)
        ]
        issues = [
            replace(
                open_issue(),
                id=f"fc000000-0000-0000-0000-{index:012d}",
                result_ids=(result.id,),
            )
            for index, result in enumerate(results, start=1)
        ]
        result_repository = SqlAlchemyAssetCheckResultRepository(session)
        issue_repository = SqlAlchemyQualityIssueRepository(session)
        for result in results:
            result_repository.append(result)
        session.flush()
        for issue in issues:
            issue_repository.add(issue)
        session.commit()

        query_count = 0

        def count_query(
            _connection: object,
            _cursor: object,
            _statement: str,
            _parameters: object,
            _context: object,
            _executemany: bool,
        ) -> None:
            nonlocal query_count
            query_count += 1

        sa.event.listen(engine, "before_cursor_execute", count_query)
        try:
            loaded = issue_repository.list_page(
                data_asset_id=None,
                status=None,
                owner=None,
                before_updated_at=None,
                before_id=None,
                limit=50,
            )
        finally:
            sa.event.remove(engine, "before_cursor_execute", count_query)

    assert len(loaded) == 3
    assert query_count == 2
