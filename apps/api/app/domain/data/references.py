"""跨层传递的不可变数据平台引用。"""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.domain.data.canonical import ContentHash
from app.domain.data.identifiers import (
    AssetKey,
    ContractVersion,
    DefinitionCode,
    SourceKey,
    StreamKey,
)

_REFERENCE_ID_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]*")


def _validate_reference_id(value: str, *, field: str) -> None:
    if not isinstance(value, str):
        raise TypeError(f"{field} 必须是字符串。")
    if not 1 <= len(value) <= 128 or _REFERENCE_ID_PATTERN.fullmatch(value) is None:
        raise ValueError(f"{field} 格式无效或超过 128 个字符。")


def _validate_revision(value: int, *, field: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{field} 必须是整数。")
    if not 1 <= value <= 2_147_483_647:
        raise ValueError(f"{field} 必须在 1 到 2147483647 之间。")


@dataclass(frozen=True, order=True, slots=True)
class SnapshotRef:
    asset_key: AssetKey
    contract_version: ContractVersion
    snapshot_id: str
    manifest_hash: ContentHash

    def __post_init__(self) -> None:
        if not isinstance(self.asset_key, AssetKey):
            raise TypeError("snapshot_ref.asset_key 必须是 AssetKey。")
        if not isinstance(self.contract_version, ContractVersion):
            raise TypeError("snapshot_ref.contract_version 必须是 ContractVersion。")
        _validate_reference_id(self.snapshot_id, field="snapshot_id")
        if not isinstance(self.manifest_hash, ContentHash):
            raise TypeError("snapshot_ref.manifest_hash 必须是 ContentHash。")

    def to_canonical_value(self) -> dict[str, object]:
        return {
            "asset_key": self.asset_key,
            "contract_version": self.contract_version,
            "snapshot_id": self.snapshot_id,
            "manifest_hash": self.manifest_hash,
        }


@dataclass(frozen=True, order=True, slots=True)
class SourceRef:
    source_key: SourceKey
    stream_key: StreamKey
    source_revision: int
    stream_revision: int

    def __post_init__(self) -> None:
        if not isinstance(self.source_key, SourceKey):
            raise TypeError("source_ref.source_key 必须是 SourceKey。")
        if not isinstance(self.stream_key, StreamKey):
            raise TypeError("source_ref.stream_key 必须是 StreamKey。")
        _validate_revision(self.source_revision, field="source_revision")
        _validate_revision(self.stream_revision, field="stream_revision")

    def to_canonical_value(self) -> dict[str, object]:
        return {
            "source_key": self.source_key,
            "stream_key": self.stream_key,
            "source_revision": self.source_revision,
            "stream_revision": self.stream_revision,
        }


@dataclass(frozen=True, order=True, slots=True)
class MaterializationRef:
    asset_key: AssetKey
    definition_code: DefinitionCode
    version: int
    definition_hash: ContentHash

    def __post_init__(self) -> None:
        if not isinstance(self.asset_key, AssetKey):
            raise TypeError("materialization_ref.asset_key 必须是 AssetKey。")
        if not isinstance(self.definition_code, DefinitionCode):
            raise TypeError("materialization_ref.definition_code 必须是 DefinitionCode。")
        _validate_revision(self.version, field="materialization_version")
        if not isinstance(self.definition_hash, ContentHash):
            raise TypeError("materialization_ref.definition_hash 必须是 ContentHash。")

    def to_canonical_value(self) -> dict[str, object]:
        return {
            "asset_key": self.asset_key,
            "definition_code": self.definition_code,
            "version": self.version,
            "definition_hash": self.definition_hash,
        }
