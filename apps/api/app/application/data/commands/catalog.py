"""CompiledCatalog 的 diff、dry-run、登记、激活与历史解析命令。"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from typing import cast
from uuid import uuid4

from app.application.data.definition_compiler import CompiledCatalog
from app.application.data.unit_of_work import (
    DataPlatformUnitOfWork,
    DataPlatformUnitOfWorkFactory,
)
from app.domain.data import (
    AssetCheckCode,
    AssetCheckDefinition,
    AssetKey,
    AssetStatus,
    CatalogAssetRevision,
    CatalogRevision,
    CatalogRevisionStatus,
    ContentHash,
    ContractVersion,
    DataAsset,
    DataContract,
    DataRun,
    DefinitionCode,
    DefinitionStatus,
    FrozenMaterializationDefinition,
    MaterializationDefinition,
    stable_hash,
    to_canonical_value,
)


class CatalogDeployError(RuntimeError):
    """Catalog deploy 应用错误基类。"""


class CatalogDeployConflictError(CatalogDeployError):
    """候选目录与已持久化身份、版本或待激活修订冲突。"""


class CatalogActivationError(CatalogDeployError):
    """CatalogRevision 或其定义不能安全激活。"""


class CatalogHistoryResolutionError(CatalogDeployError):
    """历史 hash 无法解析到完全一致的不可变定义。"""


class CatalogChangeKind(StrEnum):
    ADDED = "added"
    CHANGED = "changed"
    UNCHANGED = "unchanged"
    REMOVED = "removed"


class CatalogDeployBlockerCode(StrEnum):
    PENDING_REVISION = "pending_revision"
    ASSET_IDENTITY_CONFLICT = "asset_identity_conflict"
    DEFINITION_IDENTITY_CONFLICT = "definition_identity_conflict"
    PUBLISHED_VERSION_CONFLICT = "published_version_conflict"


@dataclass(frozen=True, order=True, slots=True)
class CatalogAssetChange:
    asset_key: AssetKey
    kind: CatalogChangeKind
    current_hash: ContentHash | None
    candidate_hash: ContentHash | None


@dataclass(frozen=True, slots=True)
class CatalogDiff:
    base_catalog_hash: ContentHash | None
    candidate_catalog_hash: ContentHash
    changes: tuple[CatalogAssetChange, ...]

    @property
    def has_changes(self) -> bool:
        return any(item.kind is not CatalogChangeKind.UNCHANGED for item in self.changes)

    @property
    def has_removals(self) -> bool:
        return any(item.kind is CatalogChangeKind.REMOVED for item in self.changes)


@dataclass(frozen=True, order=True, slots=True)
class CatalogDeployBlocker:
    code: CatalogDeployBlockerCode
    resource_ref: str
    message: str


@dataclass(frozen=True, slots=True)
class CatalogDeployPlan:
    next_revision: int
    diff: CatalogDiff
    blockers: tuple[CatalogDeployBlocker, ...]
    existing_revision_id: str | None

    @property
    def ready(self) -> bool:
        return not self.blockers

    @property
    def idempotent(self) -> bool:
        return self.existing_revision_id is not None


@dataclass(frozen=True, slots=True)
class CatalogDeployResult:
    plan: CatalogDeployPlan
    revision: CatalogRevision | None
    created: bool
    dry_run: bool


@dataclass(frozen=True, slots=True)
class CatalogActivationResult:
    revision: CatalogRevision
    previous_revision: CatalogRevision | None
    changed: bool


@dataclass(frozen=True, order=True, slots=True)
class _ArtifactDefinitionRef:
    id: str
    code: str
    version: int
    definition_hash: ContentHash


@dataclass(frozen=True, order=True, slots=True)
class _ArtifactAssetRef:
    asset_key: AssetKey
    data_asset_id: str
    aggregate_hash: ContentHash
    contract: _ArtifactDefinitionRef
    materializations: tuple[_ArtifactDefinitionRef, ...]
    checks: tuple[_ArtifactDefinitionRef, ...]


class CatalogDeployer:
    """唯一可把 typed CompiledCatalog 登记到 G1 Repository 的应用服务。"""

    def __init__(
        self,
        unit_of_work_factory: DataPlatformUnitOfWorkFactory,
        *,
        clock: Callable[[], datetime] | None = None,
        id_factory: Callable[[], str] | None = None,
    ) -> None:
        self._unit_of_work_factory = unit_of_work_factory
        self._clock = clock or (lambda: datetime.now(UTC))
        self._id_factory = id_factory or (lambda: str(uuid4()))

    def plan(self, catalog: CompiledCatalog) -> CatalogDeployPlan:
        self._require_compiled_catalog(catalog)
        with self._unit_of_work_factory() as unit_of_work:
            return self._build_plan(unit_of_work, catalog)

    def deploy(
        self,
        catalog: CompiledCatalog,
        *,
        created_by: str,
        dry_run: bool = False,
    ) -> CatalogDeployResult:
        self._require_compiled_catalog(catalog)
        if not isinstance(dry_run, bool):
            raise TypeError("dry_run 必须是 bool。")
        with self._unit_of_work_factory() as unit_of_work:
            plan = self._build_plan(unit_of_work, catalog)
            if plan.idempotent:
                assert plan.existing_revision_id is not None
                existing = unit_of_work.catalog_revisions.get(plan.existing_revision_id)
                if existing is None:
                    raise CatalogDeployConflictError("幂等 CatalogRevision 在事务内消失。")
                return CatalogDeployResult(
                    plan=plan,
                    revision=existing,
                    created=False,
                    dry_run=dry_run,
                )
            if dry_run:
                return CatalogDeployResult(
                    plan=plan,
                    revision=None,
                    created=False,
                    dry_run=True,
                )
            if plan.blockers:
                rendered = "；".join(item.message for item in plan.blockers)
                raise CatalogDeployConflictError(f"Catalog deploy 被阻断：{rendered}")

            self._persist_definitions(unit_of_work, catalog)
            latest = unit_of_work.catalog_revisions.get_latest()
            revision = self._catalog_revision(
                catalog,
                revision=plan.next_revision,
                previous_revision_id=latest.id if latest is not None else None,
                created_by=created_by,
                created_at=self._clock(),
            )
            unit_of_work.catalog_revisions.add(revision)
            unit_of_work.commit()
            return CatalogDeployResult(
                plan=plan,
                revision=revision,
                created=True,
                dry_run=False,
            )

    def activate(
        self,
        catalog_hash: ContentHash,
        *,
        activated_by: str,
        allow_removals: bool = False,
    ) -> CatalogActivationResult:
        if not isinstance(catalog_hash, ContentHash):
            raise TypeError("catalog_hash 必须是 ContentHash。")
        if not isinstance(allow_removals, bool):
            raise TypeError("allow_removals 必须是 bool。")
        with self._unit_of_work_factory() as unit_of_work:
            revision = unit_of_work.catalog_revisions.get_by_hash(catalog_hash)
            if revision is None:
                raise CatalogActivationError("CatalogRevision 不存在，不能激活。")
            active = unit_of_work.catalog_revisions.get_active()
            if revision.status is CatalogRevisionStatus.ACTIVE:
                return CatalogActivationResult(
                    revision=revision,
                    previous_revision=None,
                    changed=False,
                )
            if revision.status is not CatalogRevisionStatus.REGISTERED:
                raise CatalogActivationError("superseded CatalogRevision 不能重新激活。")

            diff = _catalog_diff(active, catalog_hash, revision.artifact)
            if diff.has_removals and not allow_removals:
                removed = ", ".join(
                    item.asset_key.value
                    for item in diff.changes
                    if item.kind is CatalogChangeKind.REMOVED
                )
                raise CatalogActivationError(
                    f"目录激活包含资产移除，必须显式 allow_removals：{removed}。"
                )

            candidate_refs = _artifact_refs(revision.artifact)
            current_refs = _artifact_refs(active.artifact) if active is not None else ()
            self._validate_candidate_definitions(unit_of_work, candidate_refs)
            self._deprecate_replaced_definitions(
                unit_of_work,
                current_refs=current_refs,
                candidate_refs=candidate_refs,
            )
            self._activate_candidate_definitions(unit_of_work, candidate_refs)

            occurred_at = self._clock()
            previous_revision: CatalogRevision | None = None
            if active is not None and active.id != revision.id:
                previous_revision = active.supersede(
                    actor=activated_by,
                    occurred_at=occurred_at,
                )
                if not unit_of_work.catalog_revisions.transition_status(
                    active.id,
                    expected=CatalogRevisionStatus.ACTIVE,
                    target=CatalogRevisionStatus.SUPERSEDED,
                    actor=activated_by,
                    occurred_at=occurred_at,
                ):
                    raise CatalogActivationError("active CatalogRevision 已被并发修改。")
            activated = revision.activate(
                actor=activated_by,
                occurred_at=occurred_at,
            )
            if not unit_of_work.catalog_revisions.transition_status(
                revision.id,
                expected=CatalogRevisionStatus.REGISTERED,
                target=CatalogRevisionStatus.ACTIVE,
                actor=activated_by,
                occurred_at=occurred_at,
            ):
                raise CatalogActivationError("候选 CatalogRevision 已被并发修改。")
            unit_of_work.commit()
            return CatalogActivationResult(
                revision=activated,
                previous_revision=previous_revision,
                changed=True,
            )

    @staticmethod
    def _require_compiled_catalog(catalog: CompiledCatalog) -> None:
        if not isinstance(catalog, CompiledCatalog):
            raise TypeError("catalog deploy 只接受 CompiledCatalog。")

    def _build_plan(
        self,
        unit_of_work: DataPlatformUnitOfWork,
        catalog: CompiledCatalog,
    ) -> CatalogDeployPlan:
        existing = unit_of_work.catalog_revisions.get_by_hash(catalog.catalog_hash)
        latest = unit_of_work.catalog_revisions.get_latest()
        active = unit_of_work.catalog_revisions.get_active()
        next_revision = 1 if latest is None else latest.revision + 1
        diff = _catalog_diff(
            active,
            catalog.catalog_hash,
            _compiled_artifact(catalog),
        )
        if existing is not None:
            return CatalogDeployPlan(
                next_revision=existing.revision,
                diff=diff,
                blockers=(),
                existing_revision_id=existing.id,
            )

        blockers: list[CatalogDeployBlocker] = []
        if latest is not None and latest.status is CatalogRevisionStatus.REGISTERED:
            blockers.append(
                CatalogDeployBlocker(
                    code=CatalogDeployBlockerCode.PENDING_REVISION,
                    resource_ref=latest.catalog_hash.value,
                    message=(
                        f"已有待激活 CatalogRevision {latest.revision}，"
                        "必须先激活后再登记下一修订。"
                    ),
                )
            )
        blockers.extend(self._definition_blockers(unit_of_work, catalog))
        return CatalogDeployPlan(
            next_revision=next_revision,
            diff=diff,
            blockers=tuple(sorted(blockers)),
            existing_revision_id=None,
        )

    @staticmethod
    def _definition_blockers(
        unit_of_work: DataPlatformUnitOfWork,
        catalog: CompiledCatalog,
    ) -> Sequence[CatalogDeployBlocker]:
        blockers: list[CatalogDeployBlocker] = []
        for compiled in catalog.assets:
            definition = compiled.definition
            asset = definition.asset
            existing_asset = unit_of_work.data_assets.get_by_key(asset.asset_key)
            if existing_asset is not None:
                if (
                    existing_asset.id != asset.id
                    or existing_asset.asset_kind is not asset.asset_kind
                    or existing_asset.status is not AssetStatus.ACTIVE
                ):
                    blockers.append(
                        CatalogDeployBlocker(
                            code=CatalogDeployBlockerCode.ASSET_IDENTITY_CONFLICT,
                            resource_ref=asset.asset_key.value,
                            message=(
                                f"DataAsset {asset.asset_key.value} 的永久身份、kind "
                                "或 active 状态与编译产物不一致。"
                            ),
                        )
                    )
            blockers.extend(
                _contract_blockers(
                    unit_of_work,
                    asset.asset_key,
                    definition.contract,
                )
            )
            for materialization in definition.materializations:
                blockers.extend(_materialization_blockers(unit_of_work, materialization))
            for check in definition.checks:
                blockers.extend(_check_blockers(unit_of_work, check))
        return blockers

    @staticmethod
    def _persist_definitions(
        unit_of_work: DataPlatformUnitOfWork,
        catalog: CompiledCatalog,
    ) -> None:
        for compiled in catalog.assets:
            definition = compiled.definition
            asset = definition.asset
            existing_asset = unit_of_work.data_assets.get_by_key(asset.asset_key)
            if existing_asset is None:
                unit_of_work.data_assets.add(asset)
            elif _asset_metadata(existing_asset) != _asset_metadata(asset):
                unit_of_work.data_assets.update_catalog(asset)

            contract = definition.contract
            existing_contract = unit_of_work.data_contracts.get_revision(
                asset.asset_key,
                contract.version,
            )
            if existing_contract is None:
                unit_of_work.data_contracts.add_revision(contract)
            elif existing_contract.definition_hash != contract.definition_hash:
                unit_of_work.data_contracts.update_draft(contract)

            for materialization in definition.materializations:
                existing_materialization = unit_of_work.materialization_definitions.get_revision(
                    materialization.code,
                    materialization.version,
                )
                if existing_materialization is None:
                    unit_of_work.materialization_definitions.add_revision(materialization)
                elif existing_materialization.definition_hash != materialization.definition_hash:
                    unit_of_work.materialization_definitions.update_draft(materialization)

            for check in definition.checks:
                existing_check = unit_of_work.asset_check_definitions.get_revision(
                    check.code,
                    check.version,
                )
                if existing_check is None:
                    unit_of_work.asset_check_definitions.add_revision(check)
                elif existing_check.definition_hash != check.definition_hash:
                    unit_of_work.asset_check_definitions.update_draft(check)

    def _catalog_revision(
        self,
        catalog: CompiledCatalog,
        *,
        revision: int,
        previous_revision_id: str | None,
        created_by: str,
        created_at: datetime,
    ) -> CatalogRevision:
        artifact_value = _compiled_artifact(catalog)
        assets = tuple(
            CatalogAssetRevision(
                asset_key=item.asset_key,
                data_asset_id=item.definition.asset.id,
                data_contract_id=item.definition.contract.id,
                contract_version=int(item.definition.contract.version),
                definition_hash=item.definition_hash,
                materialization_ids=tuple(
                    definition.id for definition in item.definition.materializations
                ),
                check_definition_ids=tuple(definition.id for definition in item.definition.checks),
            )
            for item in catalog.assets
        )
        return CatalogRevision(
            id=self._id_factory(),
            revision=revision,
            catalog_hash=catalog.catalog_hash,
            schema_version=catalog.schema_version,
            artifact=artifact_value,
            assets=assets,
            status=CatalogRevisionStatus.REGISTERED,
            previous_revision_id=previous_revision_id,
            created_by=created_by,
            created_at=created_at,
            activated_by=None,
            activated_at=None,
            superseded_by=None,
            superseded_at=None,
        )

    @staticmethod
    def _validate_candidate_definitions(
        unit_of_work: DataPlatformUnitOfWork,
        refs: tuple[_ArtifactAssetRef, ...],
    ) -> None:
        for asset_ref in refs:
            asset = unit_of_work.data_assets.get_by_key(asset_ref.asset_key)
            if asset is None or asset.id != asset_ref.data_asset_id:
                raise CatalogActivationError(
                    f"CatalogRevision 的 DataAsset 无法解析：{asset_ref.asset_key.value}。"
                )
            contract = unit_of_work.data_contracts.get_revision(
                asset_ref.asset_key,
                ContractVersion(asset_ref.contract.version),
            )
            _require_contract_ref(contract, asset_ref.contract)
            for ref in asset_ref.materializations:
                materialization = unit_of_work.materialization_definitions.get_revision(
                    DefinitionCode(ref.code),
                    ref.version,
                )
                _require_materialization_ref(materialization, ref)
            for ref in asset_ref.checks:
                check = unit_of_work.asset_check_definitions.get_revision(
                    AssetCheckCode(ref.code),
                    ref.version,
                )
                _require_check_ref(check, ref)

    @staticmethod
    def _deprecate_replaced_definitions(
        unit_of_work: DataPlatformUnitOfWork,
        *,
        current_refs: tuple[_ArtifactAssetRef, ...],
        candidate_refs: tuple[_ArtifactAssetRef, ...],
    ) -> None:
        candidate_contract_ids = {item.contract.id for item in candidate_refs}
        candidate_materialization_ids = {
            ref.id for item in candidate_refs for ref in item.materializations
        }
        candidate_check_ids = {ref.id for item in candidate_refs for ref in item.checks}
        for asset_ref in current_refs:
            if asset_ref.contract.id not in candidate_contract_ids:
                contract = unit_of_work.data_contracts.get_revision(
                    asset_ref.asset_key,
                    ContractVersion(asset_ref.contract.version),
                )
                _require_contract_ref(contract, asset_ref.contract)
                assert contract is not None
                if contract.status is DefinitionStatus.ACTIVE and not (
                    unit_of_work.data_contracts.transition_status(
                        asset_ref.asset_key,
                        contract.version,
                        expected=DefinitionStatus.ACTIVE,
                        target=DefinitionStatus.DEPRECATED,
                    )
                ):
                    raise CatalogActivationError("DataContract 已被并发修改。")
            for ref in asset_ref.materializations:
                if ref.id in candidate_materialization_ids:
                    continue
                materialization = unit_of_work.materialization_definitions.get_revision(
                    DefinitionCode(ref.code),
                    ref.version,
                )
                _require_materialization_ref(materialization, ref)
                assert materialization is not None
                if materialization.status is DefinitionStatus.ACTIVE and not (
                    unit_of_work.materialization_definitions.transition_status(
                        materialization.code,
                        materialization.version,
                        expected=DefinitionStatus.ACTIVE,
                        target=DefinitionStatus.DEPRECATED,
                    )
                ):
                    raise CatalogActivationError("MaterializationDefinition 已被并发修改。")
            for ref in asset_ref.checks:
                if ref.id in candidate_check_ids:
                    continue
                check = unit_of_work.asset_check_definitions.get_revision(
                    AssetCheckCode(ref.code),
                    ref.version,
                )
                _require_check_ref(check, ref)
                assert check is not None
                if check.status is DefinitionStatus.ACTIVE and not (
                    unit_of_work.asset_check_definitions.transition_status(
                        check.code,
                        check.version,
                        expected=DefinitionStatus.ACTIVE,
                        target=DefinitionStatus.DEPRECATED,
                    )
                ):
                    raise CatalogActivationError("AssetCheckDefinition 已被并发修改。")

    @staticmethod
    def _activate_candidate_definitions(
        unit_of_work: DataPlatformUnitOfWork,
        refs: tuple[_ArtifactAssetRef, ...],
    ) -> None:
        for asset_ref in refs:
            contract = unit_of_work.data_contracts.get_revision(
                asset_ref.asset_key,
                ContractVersion(asset_ref.contract.version),
            )
            assert contract is not None
            if contract.status is DefinitionStatus.DRAFT:
                _transition_contract(
                    unit_of_work,
                    asset_ref.asset_key,
                    contract.version,
                    expected=DefinitionStatus.DRAFT,
                    target=DefinitionStatus.VALIDATING,
                )
                _transition_contract(
                    unit_of_work,
                    asset_ref.asset_key,
                    contract.version,
                    expected=DefinitionStatus.VALIDATING,
                    target=DefinitionStatus.ACTIVE,
                )
            elif contract.status is DefinitionStatus.VALIDATING:
                _transition_contract(
                    unit_of_work,
                    asset_ref.asset_key,
                    contract.version,
                    expected=DefinitionStatus.VALIDATING,
                    target=DefinitionStatus.ACTIVE,
                )
            elif contract.status is not DefinitionStatus.ACTIVE:
                raise CatalogActivationError("DataContract 不在可激活生命周期。")

            for ref in asset_ref.materializations:
                materialization = unit_of_work.materialization_definitions.get_revision(
                    DefinitionCode(ref.code),
                    ref.version,
                )
                assert materialization is not None
                if materialization.status is DefinitionStatus.DRAFT:
                    _transition_materialization(
                        unit_of_work,
                        materialization,
                        expected=DefinitionStatus.DRAFT,
                        target=DefinitionStatus.TESTING,
                    )
                    _transition_materialization(
                        unit_of_work,
                        materialization,
                        expected=DefinitionStatus.TESTING,
                        target=DefinitionStatus.ACTIVE,
                    )
                elif materialization.status is DefinitionStatus.TESTING:
                    _transition_materialization(
                        unit_of_work,
                        materialization,
                        expected=DefinitionStatus.TESTING,
                        target=DefinitionStatus.ACTIVE,
                    )
                elif materialization.status is not DefinitionStatus.ACTIVE:
                    raise CatalogActivationError("MaterializationDefinition 不在可激活生命周期。")

            for ref in asset_ref.checks:
                check = unit_of_work.asset_check_definitions.get_revision(
                    AssetCheckCode(ref.code),
                    ref.version,
                )
                assert check is not None
                if check.status is DefinitionStatus.DRAFT:
                    _transition_check(
                        unit_of_work,
                        check,
                        expected=DefinitionStatus.DRAFT,
                        target=DefinitionStatus.VALIDATING,
                    )
                    _transition_check(
                        unit_of_work,
                        check,
                        expected=DefinitionStatus.VALIDATING,
                        target=DefinitionStatus.ACTIVE,
                    )
                elif check.status is DefinitionStatus.VALIDATING:
                    _transition_check(
                        unit_of_work,
                        check,
                        expected=DefinitionStatus.VALIDATING,
                        target=DefinitionStatus.ACTIVE,
                    )
                elif check.status is not DefinitionStatus.ACTIVE:
                    raise CatalogActivationError("AssetCheckDefinition 不在可激活生命周期。")


class CatalogHistoryResolver:
    """按目录 hash 或 Run 冻结引用解析已废弃但不可删除的历史定义。"""

    def __init__(self, unit_of_work_factory: DataPlatformUnitOfWorkFactory) -> None:
        self._unit_of_work_factory = unit_of_work_factory

    def resolve_catalog(self, catalog_hash: ContentHash) -> CatalogRevision:
        if not isinstance(catalog_hash, ContentHash):
            raise TypeError("catalog_hash 必须是 ContentHash。")
        with self._unit_of_work_factory() as unit_of_work:
            revision = unit_of_work.catalog_revisions.get_by_hash(catalog_hash)
            if revision is None:
                raise CatalogHistoryResolutionError("历史 CatalogRevision 不存在。")
            return revision

    def resolve_run_materializations(
        self,
        run: DataRun,
    ) -> tuple[MaterializationDefinition, ...]:
        if not isinstance(run, DataRun):
            raise TypeError("run 必须是 DataRun。")
        with self._unit_of_work_factory() as unit_of_work:
            return tuple(
                _resolve_frozen_materialization(unit_of_work, frozen)
                for frozen in run.frozen_materializations
            )


def _catalog_diff(
    active: CatalogRevision | None,
    candidate_hash: ContentHash,
    candidate_artifact: Mapping[str, object],
) -> CatalogDiff:
    current_hashes = {} if active is None else _artifact_asset_hashes(active.artifact)
    candidate_hashes = _artifact_asset_hashes(candidate_artifact)
    changes: list[CatalogAssetChange] = []
    for asset_key in sorted(set(current_hashes) | set(candidate_hashes)):
        current_hash = current_hashes.get(asset_key)
        next_hash = candidate_hashes.get(asset_key)
        if current_hash is None:
            kind = CatalogChangeKind.ADDED
        elif next_hash is None:
            kind = CatalogChangeKind.REMOVED
        elif current_hash == next_hash:
            kind = CatalogChangeKind.UNCHANGED
        else:
            kind = CatalogChangeKind.CHANGED
        changes.append(
            CatalogAssetChange(
                asset_key=asset_key,
                kind=kind,
                current_hash=current_hash,
                candidate_hash=next_hash,
            )
        )
    return CatalogDiff(
        base_catalog_hash=active.catalog_hash if active is not None else None,
        candidate_catalog_hash=candidate_hash,
        changes=tuple(changes),
    )


def _compiled_artifact(catalog: CompiledCatalog) -> Mapping[str, object]:
    artifact = to_canonical_value(catalog.catalog_payload())
    if not isinstance(artifact, dict):
        raise TypeError("CompiledCatalog payload 必须是 object。")
    return cast(Mapping[str, object], artifact)


def _artifact_asset_hashes(
    artifact: Mapping[str, object],
) -> dict[AssetKey, ContentHash]:
    result: dict[AssetKey, ContentHash] = {}
    for value in _sequence(artifact.get("assets"), field_name="artifact.assets"):
        item = _mapping(value, field_name="artifact.assets[]")
        asset_key = AssetKey(_string(item.get("asset_key"), field_name="asset_key"))
        definition_hash = ContentHash(
            _string(item.get("definition_hash"), field_name="definition_hash")
        )
        if asset_key in result:
            raise CatalogHistoryResolutionError("catalog artifact 包含重复 asset_key。")
        result[asset_key] = definition_hash
    return result


def _artifact_refs(
    artifact: Mapping[str, object],
) -> tuple[_ArtifactAssetRef, ...]:
    refs: list[_ArtifactAssetRef] = []
    for raw_asset in _sequence(artifact.get("assets"), field_name="artifact.assets"):
        item = _mapping(raw_asset, field_name="artifact.assets[]")
        definition = _mapping(item.get("definition"), field_name="definition")
        asset_payload = _mapping(definition.get("asset"), field_name="definition.asset")
        contract_payload = _mapping(
            definition.get("contract"),
            field_name="definition.contract",
        )
        contract_definition = _mapping(
            contract_payload.get("definition"),
            field_name="definition.contract.definition",
        )
        materializations = tuple(
            _artifact_definition_ref(
                raw,
                kind="materialization",
            )
            for raw in _sequence(
                definition.get("materializations"),
                field_name="definition.materializations",
            )
        )
        checks = tuple(
            _artifact_definition_ref(raw, kind="check")
            for raw in _sequence(
                definition.get("checks"),
                field_name="definition.checks",
            )
        )
        refs.append(
            _ArtifactAssetRef(
                asset_key=AssetKey(_string(item.get("asset_key"), field_name="asset_key")),
                data_asset_id=_string(asset_payload.get("id"), field_name="data_asset_id"),
                aggregate_hash=ContentHash(
                    _string(item.get("definition_hash"), field_name="definition_hash")
                ),
                contract=_ArtifactDefinitionRef(
                    id=_string(contract_payload.get("id"), field_name="contract.id"),
                    code=_string(
                        item.get("asset_key"),
                        field_name="contract.asset_key",
                    ),
                    version=_integer(
                        contract_definition.get("version"),
                        field_name="contract.version",
                    ),
                    definition_hash=stable_hash(contract_definition),
                ),
                materializations=tuple(sorted(materializations)),
                checks=tuple(sorted(checks)),
            )
        )
    return tuple(sorted(refs))


def _artifact_definition_ref(
    value: object,
    *,
    kind: str,
) -> _ArtifactDefinitionRef:
    item = _mapping(value, field_name=kind)
    definition = _mapping(item.get("definition"), field_name=f"{kind}.definition")
    return _ArtifactDefinitionRef(
        id=_string(item.get("id"), field_name=f"{kind}.id"),
        code=_string(definition.get("code"), field_name=f"{kind}.code"),
        version=_integer(definition.get("version"), field_name=f"{kind}.version"),
        definition_hash=stable_hash(definition),
    )


def _contract_blockers(
    unit_of_work: DataPlatformUnitOfWork,
    asset_key: AssetKey,
    candidate: DataContract,
) -> Sequence[CatalogDeployBlocker]:
    existing = unit_of_work.data_contracts.get_revision(asset_key, candidate.version)
    if existing is None:
        return ()
    if existing.id != candidate.id:
        return (
            CatalogDeployBlocker(
                code=CatalogDeployBlockerCode.DEFINITION_IDENTITY_CONFLICT,
                resource_ref=f"{asset_key.value}@{candidate.version.value}",
                message="DataContract code version 复用了不同 id。",
            ),
        )
    if existing.definition_hash == candidate.definition_hash:
        return ()
    if existing.status is not DefinitionStatus.DRAFT:
        return (
            CatalogDeployBlocker(
                code=CatalogDeployBlockerCode.PUBLISHED_VERSION_CONFLICT,
                resource_ref=f"{asset_key.value}@{candidate.version.value}",
                message="已发布 DataContract 发生变更，必须提升 contract version。",
            ),
        )
    return ()


def _materialization_blockers(
    unit_of_work: DataPlatformUnitOfWork,
    candidate: MaterializationDefinition,
) -> Sequence[CatalogDeployBlocker]:
    existing = unit_of_work.materialization_definitions.get_revision(
        candidate.code,
        candidate.version,
    )
    if existing is None:
        return ()
    resource_ref = f"{candidate.code.value}@{candidate.version}"
    if existing.id != candidate.id:
        return (
            CatalogDeployBlocker(
                code=CatalogDeployBlockerCode.DEFINITION_IDENTITY_CONFLICT,
                resource_ref=resource_ref,
                message="MaterializationDefinition code/version 复用了不同 id。",
            ),
        )
    if existing.definition_hash == candidate.definition_hash:
        return ()
    if existing.status is not DefinitionStatus.DRAFT:
        return (
            CatalogDeployBlocker(
                code=CatalogDeployBlockerCode.PUBLISHED_VERSION_CONFLICT,
                resource_ref=resource_ref,
                message="已发布 MaterializationDefinition 发生变更，必须提升 version。",
            ),
        )
    return ()


def _check_blockers(
    unit_of_work: DataPlatformUnitOfWork,
    candidate: AssetCheckDefinition,
) -> Sequence[CatalogDeployBlocker]:
    existing = unit_of_work.asset_check_definitions.get_revision(
        candidate.code,
        candidate.version,
    )
    if existing is None:
        return ()
    resource_ref = f"{candidate.code.value}@{candidate.version}"
    if existing.id != candidate.id:
        return (
            CatalogDeployBlocker(
                code=CatalogDeployBlockerCode.DEFINITION_IDENTITY_CONFLICT,
                resource_ref=resource_ref,
                message="AssetCheckDefinition code/version 复用了不同 id。",
            ),
        )
    if existing.definition_hash == candidate.definition_hash:
        return ()
    if existing.status is not DefinitionStatus.DRAFT:
        return (
            CatalogDeployBlocker(
                code=CatalogDeployBlockerCode.PUBLISHED_VERSION_CONFLICT,
                resource_ref=resource_ref,
                message="已发布 AssetCheckDefinition 发生变更，必须提升 version。",
            ),
        )
    return ()


def _asset_metadata(asset: DataAsset) -> tuple[object, ...]:
    return (
        asset.name,
        asset.description,
        asset.domain,
        asset.owner,
        asset.classification,
        asset.visibility,
    )


def _require_contract_ref(
    definition: DataContract | None,
    ref: _ArtifactDefinitionRef,
) -> None:
    if (
        definition is None
        or definition.id != ref.id
        or definition.definition_hash != ref.definition_hash
    ):
        raise CatalogActivationError("CatalogRevision 的 DataContract hash 无法解析。")


def _require_materialization_ref(
    definition: MaterializationDefinition | None,
    ref: _ArtifactDefinitionRef,
) -> None:
    if (
        definition is None
        or definition.id != ref.id
        or definition.definition_hash != ref.definition_hash
    ):
        raise CatalogActivationError("CatalogRevision 的 MaterializationDefinition hash 无法解析。")


def _require_check_ref(
    definition: AssetCheckDefinition | None,
    ref: _ArtifactDefinitionRef,
) -> None:
    if (
        definition is None
        or definition.id != ref.id
        or definition.definition_hash != ref.definition_hash
    ):
        raise CatalogActivationError("CatalogRevision 的 AssetCheckDefinition hash 无法解析。")


def _transition_contract(
    unit_of_work: DataPlatformUnitOfWork,
    asset_key: AssetKey,
    version: ContractVersion,
    *,
    expected: DefinitionStatus,
    target: DefinitionStatus,
) -> None:
    if not unit_of_work.data_contracts.transition_status(
        asset_key,
        version,
        expected=expected,
        target=target,
    ):
        raise CatalogActivationError("DataContract 已被并发修改。")


def _transition_materialization(
    unit_of_work: DataPlatformUnitOfWork,
    definition: MaterializationDefinition,
    *,
    expected: DefinitionStatus,
    target: DefinitionStatus,
) -> None:
    if not unit_of_work.materialization_definitions.transition_status(
        definition.code,
        definition.version,
        expected=expected,
        target=target,
    ):
        raise CatalogActivationError("MaterializationDefinition 已被并发修改。")


def _transition_check(
    unit_of_work: DataPlatformUnitOfWork,
    definition: AssetCheckDefinition,
    *,
    expected: DefinitionStatus,
    target: DefinitionStatus,
) -> None:
    if not unit_of_work.asset_check_definitions.transition_status(
        definition.code,
        definition.version,
        expected=expected,
        target=target,
    ):
        raise CatalogActivationError("AssetCheckDefinition 已被并发修改。")


def _resolve_frozen_materialization(
    unit_of_work: DataPlatformUnitOfWork,
    frozen: FrozenMaterializationDefinition,
) -> MaterializationDefinition:
    definition = unit_of_work.materialization_definitions.get_revision(
        frozen.code,
        frozen.version,
    )
    if (
        definition is None
        or definition.id != frozen.id
        or definition.definition_hash != frozen.definition_hash
    ):
        raise CatalogHistoryResolutionError(
            f"历史 MaterializationDefinition 无法按冻结 hash 解析："
            f"{frozen.code.value}@{frozen.version}。"
        )
    return definition


def _mapping(value: object, *, field_name: str) -> Mapping[str, object]:
    if not isinstance(value, Mapping):
        raise CatalogHistoryResolutionError(f"{field_name} 必须是 object。")
    if any(not isinstance(key, str) for key in value):
        raise CatalogHistoryResolutionError(f"{field_name} 的 key 必须是字符串。")
    return cast(Mapping[str, object], value)


def _sequence(value: object, *, field_name: str) -> tuple[object, ...]:
    if not isinstance(value, (list, tuple)):
        raise CatalogHistoryResolutionError(f"{field_name} 必须是数组。")
    return tuple(value)


def _string(value: object, *, field_name: str) -> str:
    if not isinstance(value, str):
        raise CatalogHistoryResolutionError(f"{field_name} 必须是字符串。")
    return value


def _integer(value: object, *, field_name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise CatalogHistoryResolutionError(f"{field_name} 必须是整数。")
    return value
