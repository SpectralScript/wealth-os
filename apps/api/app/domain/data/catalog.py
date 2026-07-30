"""受控编译目录的不可变部署修订与生命周期。"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import datetime
from enum import StrEnum
from types import MappingProxyType
from uuid import UUID

from app.domain.data.canonical import ContentHash, stable_hash
from app.domain.data.configuration import freeze_non_secret_json
from app.domain.data.identifiers import AssetKey

_ACTOR_REF_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:@/-]*")


class CatalogRevisionStatus(StrEnum):
    REGISTERED = "registered"
    ACTIVE = "active"
    SUPERSEDED = "superseded"


@dataclass(frozen=True, order=True, slots=True)
class CatalogAssetRevision:
    """CatalogRevision manifest 中可直接索引的资产定义引用。"""

    asset_key: AssetKey
    data_asset_id: str
    data_contract_id: str
    contract_version: int
    definition_hash: ContentHash
    materialization_ids: tuple[str, ...]
    check_definition_ids: tuple[str, ...]

    def __post_init__(self) -> None:
        _validate_uuid(self.data_asset_id, field_name="data_asset_id")
        _validate_uuid(self.data_contract_id, field_name="data_contract_id")
        _validate_positive_int(self.contract_version, field_name="contract_version")
        if not isinstance(self.definition_hash, ContentHash):
            raise TypeError("definition_hash 必须是 ContentHash。")
        for field_name in ("materialization_ids", "check_definition_ids"):
            values = tuple(getattr(self, field_name))
            if len(values) != len(set(values)):
                raise ValueError(f"{field_name} 不能重复。")
            for value in values:
                _validate_uuid(value, field_name=field_name)
            object.__setattr__(self, field_name, tuple(sorted(values)))

    def to_canonical_value(self) -> Mapping[str, object]:
        return MappingProxyType(
            {
                "asset_key": self.asset_key,
                "data_asset_id": self.data_asset_id,
                "data_contract_id": self.data_contract_id,
                "contract_version": self.contract_version,
                "definition_hash": self.definition_hash,
                "materialization_ids": self.materialization_ids,
                "check_definition_ids": self.check_definition_ids,
            }
        )


@dataclass(frozen=True, slots=True)
class CatalogRevision:
    """一次只追加的 compiled catalog 登记；artifact 永不在数据库中执行。"""

    id: str
    revision: int
    catalog_hash: ContentHash
    schema_version: int
    artifact: Mapping[str, object]
    assets: tuple[CatalogAssetRevision, ...]
    status: CatalogRevisionStatus
    previous_revision_id: str | None
    created_by: str
    created_at: datetime
    activated_by: str | None
    activated_at: datetime | None
    superseded_by: str | None
    superseded_at: datetime | None

    def __post_init__(self) -> None:
        _validate_uuid(self.id, field_name="catalog_revision.id")
        _validate_positive_int(self.revision, field_name="catalog_revision.revision")
        if not isinstance(self.catalog_hash, ContentHash):
            raise TypeError("catalog_revision.catalog_hash 必须是 ContentHash。")
        _validate_positive_int(self.schema_version, field_name="catalog_revision.schema_version")
        if not isinstance(self.status, CatalogRevisionStatus):
            raise TypeError("catalog_revision.status 必须是 CatalogRevisionStatus。")
        if self.previous_revision_id is not None:
            _validate_uuid(
                self.previous_revision_id,
                field_name="catalog_revision.previous_revision_id",
            )
            if self.previous_revision_id == self.id:
                raise ValueError("CatalogRevision 不能把自身作为 previous revision。")
        _validate_actor_ref(self.created_by, field_name="catalog_revision.created_by")
        if self.activated_by is not None:
            _validate_actor_ref(
                self.activated_by,
                field_name="catalog_revision.activated_by",
            )
        if self.superseded_by is not None:
            _validate_actor_ref(
                self.superseded_by,
                field_name="catalog_revision.superseded_by",
            )
        _validate_aware_datetime(self.created_at, field_name="catalog_revision.created_at")
        _validate_aware_datetime(self.activated_at, field_name="catalog_revision.activated_at")
        _validate_aware_datetime(self.superseded_at, field_name="catalog_revision.superseded_at")

        artifact = freeze_non_secret_json(
            self.artifact,
            field="catalog_revision.artifact",
        )
        if set(artifact) != {"schema_version", "assets"}:
            raise ValueError("catalog artifact 只能包含 schema_version 和 assets。")
        if artifact["schema_version"] != self.schema_version:
            raise ValueError("catalog artifact 的 schema_version 与修订不一致。")
        artifact_assets = artifact["assets"]
        if not isinstance(artifact_assets, tuple) or not artifact_assets:
            raise ValueError("catalog artifact 必须包含至少一个编译资产。")
        if stable_hash(artifact) != self.catalog_hash:
            raise ValueError("catalog_hash 与 canonical compiled artifact 不一致。")
        object.__setattr__(self, "artifact", artifact)

        assets = tuple(sorted(self.assets))
        if not assets or len({item.asset_key for item in assets}) != len(assets):
            raise ValueError("catalog_revision.assets 必须非空且 asset_key 唯一。")
        expected_assets = _artifact_asset_revisions(artifact_assets)
        if assets != expected_assets:
            raise ValueError("catalog_revision.assets 与 compiled artifact 不一致。")
        object.__setattr__(self, "assets", assets)

        if self.status is CatalogRevisionStatus.REGISTERED:
            if (
                self.activated_by is not None
                or self.activated_at is not None
                or self.superseded_by is not None
                or self.superseded_at is not None
            ):
                raise ValueError("registered CatalogRevision 不能预填激活或替代时间。")
        elif self.status is CatalogRevisionStatus.ACTIVE:
            if (
                self.activated_by is None
                or self.activated_at is None
                or self.superseded_by is not None
                or self.superseded_at is not None
            ):
                raise ValueError("active CatalogRevision 必须只有激活主体和时间。")
        elif (
            self.activated_by is None
            or self.activated_at is None
            or self.superseded_by is None
            or self.superseded_at is None
        ):
            raise ValueError("superseded CatalogRevision 必须保存激活和替代主体及时间。")
        if self.activated_at is not None and self.activated_at < self.created_at:
            raise ValueError("activated_at 不能早于 created_at。")
        if (
            self.superseded_at is not None
            and self.activated_at is not None
            and self.superseded_at < self.activated_at
        ):
            raise ValueError("superseded_at 不能早于 activated_at。")

    def activate(self, *, actor: str, occurred_at: datetime) -> CatalogRevision:
        if self.status is not CatalogRevisionStatus.REGISTERED:
            raise ValueError("只有 registered CatalogRevision 可以激活。")
        _validate_actor_ref(actor, field_name="actor")
        _validate_aware_datetime(occurred_at, field_name="occurred_at")
        return replace(
            self,
            status=CatalogRevisionStatus.ACTIVE,
            activated_by=actor,
            activated_at=occurred_at,
        )

    def supersede(self, *, actor: str, occurred_at: datetime) -> CatalogRevision:
        if self.status is not CatalogRevisionStatus.ACTIVE:
            raise ValueError("只有 active CatalogRevision 可以进入 superseded。")
        _validate_actor_ref(actor, field_name="actor")
        _validate_aware_datetime(occurred_at, field_name="occurred_at")
        return replace(
            self,
            status=CatalogRevisionStatus.SUPERSEDED,
            superseded_by=actor,
            superseded_at=occurred_at,
        )


def _artifact_asset_revisions(
    values: tuple[object, ...],
) -> tuple[CatalogAssetRevision, ...]:
    assets: list[CatalogAssetRevision] = []
    for index, value in enumerate(values):
        item = _artifact_mapping(value, field_name=f"assets[{index}]")
        definition = _artifact_mapping(
            item.get("definition"),
            field_name=f"assets[{index}].definition",
        )
        asset_payload = _artifact_mapping(
            definition.get("asset"),
            field_name=f"assets[{index}].definition.asset",
        )
        contract_payload = _artifact_mapping(
            definition.get("contract"),
            field_name=f"assets[{index}].definition.contract",
        )
        contract_definition = _artifact_mapping(
            contract_payload.get("definition"),
            field_name=f"assets[{index}].definition.contract.definition",
        )
        materializations = _artifact_sequence(
            definition.get("materializations"),
            field_name=f"assets[{index}].definition.materializations",
        )
        checks = _artifact_sequence(
            definition.get("checks"),
            field_name=f"assets[{index}].definition.checks",
        )
        assets.append(
            CatalogAssetRevision(
                asset_key=AssetKey(
                    _artifact_string(
                        item.get("asset_key"),
                        field_name=f"assets[{index}].asset_key",
                    )
                ),
                data_asset_id=_artifact_string(
                    asset_payload.get("id"),
                    field_name=f"assets[{index}].definition.asset.id",
                ),
                data_contract_id=_artifact_string(
                    contract_payload.get("id"),
                    field_name=f"assets[{index}].definition.contract.id",
                ),
                contract_version=_artifact_integer(
                    contract_definition.get("version"),
                    field_name=f"assets[{index}].definition.contract.version",
                ),
                definition_hash=ContentHash(
                    _artifact_string(
                        item.get("definition_hash"),
                        field_name=f"assets[{index}].definition_hash",
                    )
                ),
                materialization_ids=tuple(
                    _artifact_string(
                        _artifact_mapping(
                            materialization,
                            field_name="materialization",
                        ).get("id"),
                        field_name="materialization.id",
                    )
                    for materialization in materializations
                ),
                check_definition_ids=tuple(
                    _artifact_string(
                        _artifact_mapping(check, field_name="check").get("id"),
                        field_name="check.id",
                    )
                    for check in checks
                ),
            )
        )
    if len({item.asset_key for item in assets}) != len(assets):
        raise ValueError("catalog artifact 不能包含重复 asset_key。")
    return tuple(sorted(assets))


def _artifact_mapping(value: object, *, field_name: str) -> Mapping[str, object]:
    if not isinstance(value, Mapping):
        raise TypeError(f"catalog artifact {field_name} 必须是 object。")
    return value


def _artifact_sequence(value: object, *, field_name: str) -> tuple[object, ...]:
    if not isinstance(value, tuple):
        raise TypeError(f"catalog artifact {field_name} 必须是数组。")
    return value


def _artifact_string(value: object, *, field_name: str) -> str:
    if not isinstance(value, str):
        raise TypeError(f"catalog artifact {field_name} 必须是字符串。")
    return value


def _artifact_integer(value: object, *, field_name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"catalog artifact {field_name} 必须是整数。")
    return value


def _validate_uuid(value: str, *, field_name: str) -> None:
    if not isinstance(value, str):
        raise TypeError(f"{field_name} 必须是字符串。")
    try:
        parsed = UUID(value)
    except (ValueError, AttributeError):
        raise ValueError(f"{field_name} 必须是规范 UUID。") from None
    if str(parsed) != value.lower():
        raise ValueError(f"{field_name} 必须是规范 UUID。")


def _validate_positive_int(value: int, *, field_name: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{field_name} 必须是整数。")
    if not 1 <= value <= 2_147_483_647:
        raise ValueError(f"{field_name} 必须在 1 到 2147483647 之间。")


def _validate_actor_ref(value: str, *, field_name: str) -> None:
    if (
        not isinstance(value, str)
        or not 1 <= len(value) <= 160
        or _ACTOR_REF_PATTERN.fullmatch(value) is None
    ):
        raise ValueError(f"{field_name} 必须是长度不超过 160 的稳定主体引用。")


def _validate_aware_datetime(value: datetime | None, *, field_name: str) -> None:
    if value is None:
        return
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{field_name} 必须为空或带明确时区。")
