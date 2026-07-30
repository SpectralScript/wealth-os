from __future__ import annotations

import hashlib
import io
from collections.abc import Mapping
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
from botocore.exceptions import ClientError

from app.application.data import (
    AssetExportFormat,
    AssetExportWrite,
    CanonicalDisposition,
    CanonicalManifestStageRequest,
    CanonicalParquetStageRequest,
    RawObjectStageRequest,
    SnapshotManifestStageRequest,
)
from app.domain.data import ContentHash, RawRetentionClass
from app.infrastructure.data import (
    S3AssetExportStore,
    S3CanonicalObjectLocator,
    S3CanonicalObjectStore,
    S3ImmutableObjectBackend,
    S3RawObjectStore,
    S3SnapshotManifestStore,
)


class _Body(io.BytesIO):
    pass


class _MemoryS3:
    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}

    def put_object(self, **kwargs: object) -> Mapping[str, object]:
        key = str(kwargs["Key"])
        if kwargs.get("IfNoneMatch") == "*" and key in self.objects:
            raise ClientError(
                {
                    "Error": {
                        "Code": "PreconditionFailed",
                        "Message": "immutable",
                    },
                    "ResponseMetadata": {"HTTPStatusCode": 412},
                },
                "PutObject",
            )
        body = kwargs["Body"]
        assert isinstance(body, bytes)
        self.objects[key] = body
        return {}

    def get_object(self, **kwargs: object) -> Mapping[str, object]:
        body = self.objects[str(kwargs["Key"])]
        return {"Body": _Body(body), "ContentLength": len(body)}

    def delete_object(self, **kwargs: object) -> Mapping[str, object]:
        self.objects.pop(str(kwargs["Key"]), None)
        return {}


def _backend() -> tuple[S3ImmutableObjectBackend, _MemoryS3]:
    client = _MemoryS3()
    return (
        S3ImmutableObjectBackend(
            client,
            bucket="wealth-quant-data",
            public_uri_prefix="https://data-objects.test",
        ),
        client,
    )


def test_s3_raw_store_is_content_addressed_verified_and_idempotent() -> None:
    backend, client = _backend()
    store = S3RawObjectStore(backend)
    request = RawObjectStageRequest(
        body=(b'{"data":', b"[1,2,3]}"),
        media_type="application/json",
        content_encoding="identity",
        retention_class=RawRetentionClass.STANDARD,
        max_bytes=1024,
    )

    first = store.stage(request)
    committed = store.commit(first)
    second = store.stage(request)
    replay = store.commit(second)

    assert committed.reused is False
    assert replay.reused is True
    assert committed.object_key == replay.object_key
    assert first.object_uri.startswith("https://data-objects.test/raw/sha256/")
    assert first.object_key in client.objects
    assert not any(key.startswith(".staging/") for key in client.objects)


def test_s3_canonical_snapshot_and_export_ports_share_immutable_backend(
    tmp_path: Path,
) -> None:
    backend, client = _backend()
    canonical = S3CanonicalObjectStore(backend)
    batch = pa.RecordBatch.from_pylist(
        [{"instrument_id": "000001.SZ", "value": 12.5}]
    )
    parquet = canonical.stage_parquet(
        CanonicalParquetStageRequest(
            partition_id="partition-1",
            disposition=CanonicalDisposition.CANONICAL,
            batches=(batch,),
            contract_id="contract-1",
            contract_version=1,
            contract_schema_hash=ContentHash(
                f"sha256:{hashlib.sha256(b'schema').hexdigest()}"
            ),
            contract_definition_hash=ContentHash(
                f"sha256:{hashlib.sha256(b'contract').hexdigest()}"
            ),
            partition_key_hash=ContentHash(
                f"sha256:{hashlib.sha256(b'partition').hexdigest()}"
            ),
            max_bytes=1024 * 1024,
        )
    )
    canonical.commit(parquet)
    manifest = canonical.stage_manifest(
        CanonicalManifestStageRequest(
            partition_id="partition-1",
            disposition=CanonicalDisposition.CANONICAL,
            body=b'{"version":1}',
            max_bytes=1024,
        )
    )
    canonical.commit(manifest)

    snapshot_body = b'{"snapshot":"one"}'
    snapshot_hash = ContentHash(
        f"sha256:{hashlib.sha256(snapshot_body).hexdigest()}"
    )
    snapshots = S3SnapshotManifestStore(backend)
    staged_snapshot = snapshots.stage(
        SnapshotManifestStageRequest(
            snapshot_id="76000000-0000-0000-0000-000000000003",
            body=snapshot_body,
            expected_hash=snapshot_hash,
            max_bytes=1024,
        )
    )
    snapshots.commit(staged_snapshot)

    artifact = b"arrow-export"
    export_manifest = b'{"export":"one"}'
    exported = S3AssetExportStore(backend).publish_immutable(
        AssetExportWrite(
            export_id="76000000-0000-0000-0000-000000000001",
            snapshot_id="76000000-0000-0000-0000-000000000002",
            format=AssetExportFormat.ARROW_IPC,
            artifact=artifact,
            artifact_hash=ContentHash(
                f"sha256:{hashlib.sha256(artifact).hexdigest()}"
            ),
            manifest=export_manifest,
            manifest_hash=ContentHash(
                f"sha256:{hashlib.sha256(export_manifest).hexdigest()}"
            ),
        )
    )

    assert parquet.object_key in client.objects
    assert manifest.object_key in client.objects
    assert staged_snapshot.object_key in client.objects
    assert exported.object_uri.startswith(
        "https://data-objects.test/exports/"
    )
    assert exported.manifest_uri.endswith("/manifest.json")
    assert not any(key.startswith(".staging/") for key in client.objects)
    cached = S3CanonicalObjectLocator(
        backend,
        tmp_path / "query-cache",
        max_object_bytes=1024 * 1024,
    ).resolve(parquet.object_uri)
    assert pq.read_table(cached).to_pylist() == batch.to_pylist()
    assert backend.read(
        parquet.object_key,
        max_bytes=1024 * 1024,
        expected_hash=parquet.file_hash,
        expected_size=parquet.byte_size,
    ) == client.objects[parquet.object_key]
    assert backend.read(
        backend.object_key(exported.object_uri),
        max_bytes=1024,
        expected_hash=ContentHash(
            f"sha256:{hashlib.sha256(artifact).hexdigest()}"
        ),
        expected_size=len(artifact),
    ) == artifact
