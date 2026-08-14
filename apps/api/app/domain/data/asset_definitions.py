"""代码侧资产聚合定义及其显式依赖。"""

from __future__ import annotations

from collections.abc import Hashable, Iterable, Mapping
from dataclasses import dataclass, field
from types import MappingProxyType

from app.domain.data.assets import AssetStatus, DataAsset, DataContract
from app.domain.data.canonical import ContentHash, stable_hash
from app.domain.data.identifiers import AssetKey, DefinitionCode
from app.domain.data.materializations import (
    MaterializationDefinition,
    MaterializationInputKind,
    validate_materialization_contract,
)
from app.domain.data.quality import AssetCheckDefinition, AssetCheckTargetKind
from app.domain.data.state_machines import DefinitionStatus


@dataclass(frozen=True, order=True, slots=True)
class AssetDependency:
    """由一个物化输入声明的上游资产契约要求。"""

    upstream_asset_key: AssetKey
    materialization_code: DefinitionCode
    input_name: str
    required_schema_hash: ContentHash

    def to_canonical_value(self) -> Mapping[str, object]:
        return MappingProxyType(
            {
                "upstream_asset_key": self.upstream_asset_key,
                "materialization_code": self.materialization_code,
                "input_name": self.input_name,
                "required_schema_hash": self.required_schema_hash,
            }
        )


@dataclass(frozen=True, slots=True)
class AssetDefinition:
    """编译 DataAsset 及其当前契约、物化和检查的代码侧聚合。"""

    asset: DataAsset
    contract: DataContract
    materializations: tuple[MaterializationDefinition, ...]
    checks: tuple[AssetCheckDefinition, ...]
    definition_hash: ContentHash | None = field(default=None)

    def __post_init__(self) -> None:
        if not isinstance(self.asset, DataAsset):
            raise TypeError("asset_definition.asset 必须是 DataAsset。")
        if not isinstance(self.contract, DataContract):
            raise TypeError("asset_definition.contract 必须是 DataContract。")
        if self.contract.data_asset_id != self.asset.id:
            raise ValueError("AssetDefinition 的 DataContract 不属于目标 DataAsset。")
        if self.asset.status is not AssetStatus.ACTIVE:
            raise ValueError("代码侧 AssetDefinition 只能声明 active DataAsset。")
        if self.contract.status is not DefinitionStatus.DRAFT:
            raise ValueError("代码侧 AssetDefinition 只能声明 draft DataContract。")

        materializations = tuple(self.materializations)
        if not materializations or any(
            not isinstance(item, MaterializationDefinition) for item in materializations
        ):
            raise ValueError("AssetDefinition 必须至少包含一个有效 MaterializationDefinition。")
        _require_unique(
            (item.id for item in materializations),
            field_name="materialization_definition.id",
        )
        _require_unique(
            ((item.code, item.version) for item in materializations),
            field_name="materialization_definition code/version",
        )
        for materialization in materializations:
            if materialization.status is not DefinitionStatus.DRAFT:
                raise ValueError(
                    "代码侧 AssetDefinition 只能声明 draft MaterializationDefinition。"
                )
            validate_materialization_contract(materialization, self.contract)
        object.__setattr__(
            self,
            "materializations",
            tuple(sorted(materializations, key=lambda item: (item.code.value, item.version))),
        )

        checks = tuple(self.checks)
        if any(not isinstance(item, AssetCheckDefinition) for item in checks):
            raise TypeError("asset_definition.checks 只能包含 AssetCheckDefinition。")
        _require_unique((item.id for item in checks), field_name="asset_check_definition.id")
        _require_unique(
            ((item.code, item.version) for item in checks),
            field_name="asset_check_definition code/version",
        )
        _require_unique((item.code for item in checks), field_name="asset_check_definition.code")
        materialization_ids = {item.id for item in materializations}
        for check in checks:
            if check.status is not DefinitionStatus.DRAFT:
                raise ValueError("代码侧 AssetDefinition 只能声明 draft AssetCheckDefinition。")
            _validate_owned_check_target(
                check,
                asset_id=self.asset.id,
                materialization_ids=materialization_ids,
            )
        object.__setattr__(
            self,
            "checks",
            tuple(sorted(checks, key=lambda item: (item.code.value, item.version))),
        )

        available_check_codes = {item.code for item in checks}
        for materialization in materializations:
            missing_codes = set(materialization.asset_check_codes) - available_check_codes
            if missing_codes:
                rendered = ", ".join(sorted(item.value for item in missing_codes))
                raise ValueError(
                    f"MaterializationDefinition 引用了未登记的 AssetCheck：{rendered}。"
                )

        if self.asset.asset_key in {
            dependency.upstream_asset_key for dependency in self.dependencies
        }:
            raise ValueError("AssetDefinition 不能通过物化输入依赖自身。")

        expected_hash = stable_hash(self.definition_payload())
        if self.definition_hash is not None and self.definition_hash != expected_hash:
            raise ValueError("definition_hash 与 canonical AssetDefinition 不一致。")
        object.__setattr__(self, "definition_hash", expected_hash)

    @property
    def dependencies(self) -> tuple[AssetDependency, ...]:
        dependencies = [
            AssetDependency(
                upstream_asset_key=input_definition.upstream_asset_key,
                materialization_code=materialization.code,
                input_name=input_definition.input_name,
                required_schema_hash=input_definition.required_schema_hash,
            )
            for materialization in self.materializations
            for input_definition in materialization.inputs
            if input_definition.input_kind is MaterializationInputKind.ASSET_SNAPSHOT
            and input_definition.upstream_asset_key is not None
        ]
        return tuple(sorted(dependencies))

    @property
    def upstream_asset_keys(self) -> tuple[AssetKey, ...]:
        return tuple(sorted({item.upstream_asset_key for item in self.dependencies}))

    def definition_payload(self) -> Mapping[str, object]:
        """返回不含运行时生命周期时间的可部署语义定义。"""

        return MappingProxyType(
            {
                "asset": {
                    "id": self.asset.id,
                    "asset_key": self.asset.asset_key,
                    "name": self.asset.name,
                    "description": self.asset.description,
                    "domain": self.asset.domain,
                    "owner": self.asset.owner,
                    "asset_kind": self.asset.asset_kind,
                    "data_layer": self.asset.data_layer,
                    "asset_subtype": self.asset.asset_subtype,
                    "classification": self.asset.classification,
                    "visibility": self.asset.visibility,
                },
                "contract": {
                    "id": self.contract.id,
                    "definition": self.contract.definition_payload(),
                },
                "materializations": tuple(
                    {
                        "id": item.id,
                        "definition": item.definition_payload(),
                    }
                    for item in self.materializations
                ),
                "checks": tuple(
                    {
                        "id": item.id,
                        "definition": item.definition_payload(),
                    }
                    for item in self.checks
                ),
                "dependencies": self.dependencies,
            }
        )

    def to_canonical_value(self) -> Mapping[str, object]:
        return self.definition_payload()


def _require_unique(values: Iterable[Hashable], *, field_name: str) -> None:
    items = tuple(values)
    if len(items) != len(set(items)):
        raise ValueError(f"AssetDefinition 中的 {field_name} 不能重复。")


def _validate_owned_check_target(
    check: AssetCheckDefinition,
    *,
    asset_id: str,
    materialization_ids: set[str],
) -> None:
    if check.target_kind in {
        AssetCheckTargetKind.ASSET,
        AssetCheckTargetKind.SERVING,
    }:
        if check.target_ref["data_asset_id"] != asset_id:
            raise ValueError("AssetCheckDefinition 引用了其他 DataAsset。")
        return
    if check.target_kind is AssetCheckTargetKind.MATERIALIZATION:
        if check.target_ref["materialization_definition_id"] not in materialization_ids:
            raise ValueError("AssetCheckDefinition 引用了未登记的 MaterializationDefinition。")
        return
    raise ValueError("AssetDefinition 只能聚合 asset、serving 或 materialization 检查。")
