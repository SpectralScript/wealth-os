from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path

import pytest

from scripts.data_cutover import (
    ExplicitObjectCleaner,
    ObjectCleanupEntry,
    ObjectCleanupError,
    ObjectCleanupManifest,
    StoredObjectState,
)

_HASH_A = "sha256:" + "a" * 64
_HASH_B = "sha256:" + "b" * 64
_SOURCE_HASH = "sha256:" + "c" * 64
_REHEARSAL_MANIFEST = (
    Path(__file__).parent
    / "fixtures/data_cutover/production-copy-rehearsal-002-object-cleanup.json"
)


class MemoryObjectPort:
    def __init__(self, states: Mapping[str, StoredObjectState]) -> None:
        self.states = dict(states)
        self.deleted: list[str] = []

    def inspect(self, object_key: str) -> StoredObjectState:
        return self.states[object_key]

    def delete(self, object_key: str) -> None:
        self.deleted.append(object_key)


def _entry(key: str, object_hash: str, byte_size: int) -> ObjectCleanupEntry:
    return ObjectCleanupEntry(
        object_key=key,
        object_hash=object_hash,
        byte_size=byte_size,
        reference_count=0,
        verification_evidence=f"rehearsal-query://unreferenced/{key}",
    )


def test_cleanup_only_deletes_preflighted_exact_keys() -> None:
    entries = (
        _entry("legacy/raw/object-a.json", _HASH_A, 11),
        _entry("legacy/canonical/object-b.parquet", _HASH_B, 22),
    )
    manifest = ObjectCleanupManifest.build(
        environment="production-copy-rehearsal-002",
        source_manifest_hash=_SOURCE_HASH,
        objects=entries,
    )
    port = MemoryObjectPort(
        {
            entry.object_key: StoredObjectState(
                object_key=entry.object_key,
                object_hash=entry.object_hash,
                byte_size=entry.byte_size,
                reference_count=0,
            )
            for entry in entries
        }
    )

    receipt = ExplicitObjectCleaner(manifest=manifest, port=port).cleanup()

    assert port.deleted == [entry.object_key for entry in entries]
    assert receipt["deleted_count"] == 2
    assert str(receipt["receipt_hash"]).startswith("sha256:")


def test_second_rehearsal_cleanup_manifest_is_frozen_and_verifiable() -> None:
    manifest = ObjectCleanupManifest.from_json(
        json.loads(_REHEARSAL_MANIFEST.read_text(encoding="utf-8"))
    )

    assert manifest.environment == "production-copy-rehearsal-002"
    assert tuple(item.object_key for item in manifest.objects) == (
        "legacy/raw/object-a.json",
        "legacy/canonical/object-b.parquet",
    )
    assert all(item.reference_count == 0 for item in manifest.objects)


@pytest.mark.parametrize(
    "object_key",
    (
        "legacy/raw/*",
        "legacy/raw/",
        "/legacy/raw/object.json",
        "legacy/../object.json",
        "legacy/raw/object-?.json",
    ),
)
def test_manifest_rejects_glob_prefix_and_unsafe_key(object_key: str) -> None:
    with pytest.raises(ObjectCleanupError, match="精确 key"):
        _entry(object_key, _HASH_A, 1).validate()


def test_reference_or_hash_change_blocks_all_deletes() -> None:
    entries = (
        _entry("legacy/raw/object-a.json", _HASH_A, 11),
        _entry("legacy/raw/object-b.json", _HASH_B, 22),
    )
    manifest = ObjectCleanupManifest.build(
        environment="production-copy-rehearsal-002",
        source_manifest_hash=_SOURCE_HASH,
        objects=entries,
    )
    port = MemoryObjectPort(
        {
            entries[0].object_key: StoredObjectState(
                object_key=entries[0].object_key,
                object_hash=entries[0].object_hash,
                byte_size=entries[0].byte_size,
                reference_count=0,
            ),
            entries[1].object_key: StoredObjectState(
                object_key=entries[1].object_key,
                object_hash=entries[1].object_hash,
                byte_size=entries[1].byte_size,
                reference_count=1,
            ),
        }
    )

    with pytest.raises(ObjectCleanupError, match="状态"):
        ExplicitObjectCleaner(manifest=manifest, port=port).cleanup()

    assert port.deleted == []


def test_manifest_hash_detects_tampering() -> None:
    manifest = ObjectCleanupManifest.build(
        environment="production-copy-rehearsal-002",
        source_manifest_hash=_SOURCE_HASH,
        objects=(_entry("legacy/raw/object-a.json", _HASH_A, 11),),
    )
    payload = dict(manifest.to_json())
    payload["environment"] = "production"

    with pytest.raises(ObjectCleanupError, match="hash"):
        ObjectCleanupManifest.from_json(payload)
