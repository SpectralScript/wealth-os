"""按已验证的精确对象清单清除旧对象；禁止前缀扫描和递归删除。"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Protocol

from app.domain.data import stable_hash

_GLOB_TOKENS = frozenset("*?[]{}")


class ObjectCleanupError(RuntimeError):
    """对象清单不可信、仍被引用或清理结果不闭合。"""


@dataclass(frozen=True, slots=True)
class ObjectCleanupEntry:
    object_key: str
    object_hash: str
    byte_size: int
    reference_count: int
    verification_evidence: str

    @classmethod
    def from_json(cls, value: Mapping[str, object]) -> ObjectCleanupEntry:
        entry = cls(
            object_key=str(value.get("object_key", "")),
            object_hash=str(value.get("object_hash", "")),
            byte_size=int(value.get("byte_size", -1)),
            reference_count=int(value.get("reference_count", -1)),
            verification_evidence=str(value.get("verification_evidence", "")),
        )
        entry.validate()
        return entry

    def validate(self) -> None:
        if (
            not self.object_key
            or self.object_key.startswith("/")
            or self.object_key.endswith("/")
            or ".." in self.object_key.split("/")
            or any(token in self.object_key for token in _GLOB_TOKENS)
        ):
            raise ObjectCleanupError(
                f"对象 key 必须是无通配符、非目录的相对精确 key：{self.object_key!r}。"
            )
        if not self.object_hash.startswith("sha256:") or len(self.object_hash) != 71:
            raise ObjectCleanupError(f"对象 hash 非法：{self.object_key}。")
        if self.byte_size < 0 or self.reference_count != 0:
            raise ObjectCleanupError(f"对象仍被引用或大小非法：{self.object_key}。")
        if not self.verification_evidence:
            raise ObjectCleanupError(f"对象缺少未引用核验证据：{self.object_key}。")

    def to_json(self) -> Mapping[str, object]:
        return {
            "object_key": self.object_key,
            "object_hash": self.object_hash,
            "byte_size": self.byte_size,
            "reference_count": self.reference_count,
            "verification_evidence": self.verification_evidence,
        }


@dataclass(frozen=True, slots=True)
class ObjectCleanupManifest:
    environment: str
    source_manifest_hash: str
    objects: tuple[ObjectCleanupEntry, ...]
    manifest_hash: str

    @classmethod
    def build(
        cls,
        *,
        environment: str,
        source_manifest_hash: str,
        objects: Sequence[ObjectCleanupEntry],
    ) -> ObjectCleanupManifest:
        entries = tuple(objects)
        if not environment or not source_manifest_hash.startswith("sha256:"):
            raise ObjectCleanupError("清理清单缺少环境或冻结导出 manifest hash。")
        keys = [entry.object_key for entry in entries]
        if len(keys) != len(set(keys)):
            raise ObjectCleanupError("清理清单包含重复对象 key。")
        for entry in entries:
            entry.validate()
        payload = {
            "schema_version": 1,
            "environment": environment,
            "source_manifest_hash": source_manifest_hash,
            "objects": [entry.to_json() for entry in entries],
        }
        return cls(
            environment=environment,
            source_manifest_hash=source_manifest_hash,
            objects=entries,
            manifest_hash=str(stable_hash(payload)),
        )

    @classmethod
    def from_json(cls, value: Mapping[str, object]) -> ObjectCleanupManifest:
        raw_objects = value.get("objects")
        if value.get("schema_version") != 1 or not isinstance(raw_objects, list):
            raise ObjectCleanupError("对象清理 manifest schema 非法。")
        manifest = cls.build(
            environment=str(value.get("environment", "")),
            source_manifest_hash=str(value.get("source_manifest_hash", "")),
            objects=tuple(
                ObjectCleanupEntry.from_json(item)
                for item in raw_objects
                if isinstance(item, Mapping)
            ),
        )
        if len(manifest.objects) != len(raw_objects):
            raise ObjectCleanupError("对象清理 manifest 包含非法条目。")
        if value.get("manifest_hash") != manifest.manifest_hash:
            raise ObjectCleanupError("对象清理 manifest hash 不一致。")
        return manifest

    def to_json(self) -> Mapping[str, object]:
        return {
            "schema_version": 1,
            "environment": self.environment,
            "source_manifest_hash": self.source_manifest_hash,
            "objects": [entry.to_json() for entry in self.objects],
            "manifest_hash": self.manifest_hash,
        }


@dataclass(frozen=True, slots=True)
class StoredObjectState:
    object_key: str
    object_hash: str
    byte_size: int
    reference_count: int


class ObjectCleanupPort(Protocol):
    def inspect(self, object_key: str) -> StoredObjectState: ...

    def delete(self, object_key: str) -> None: ...


class ExplicitObjectCleaner:
    def __init__(
        self,
        *,
        manifest: ObjectCleanupManifest,
        port: ObjectCleanupPort,
    ) -> None:
        self._manifest = manifest
        self._port = port

    def cleanup(self) -> Mapping[str, object]:
        # 先完整预检，避免发现晚期引用时已经部分删除。
        states: list[StoredObjectState] = []
        for expected in self._manifest.objects:
            actual = self._port.inspect(expected.object_key)
            if (
                actual.object_key != expected.object_key
                or actual.object_hash != expected.object_hash
                or actual.byte_size != expected.byte_size
                or actual.reference_count != 0
            ):
                raise ObjectCleanupError(
                    f"对象状态与未引用清单不一致：{expected.object_key}。"
                )
            states.append(actual)
        for state in states:
            self._port.delete(state.object_key)
        payload = {
            "schema_version": 1,
            "manifest_hash": self._manifest.manifest_hash,
            "deleted_object_keys": [state.object_key for state in states],
            "deleted_count": len(states),
        }
        return {**payload, "receipt_hash": str(stable_hash(payload))}
