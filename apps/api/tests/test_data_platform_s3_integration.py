from __future__ import annotations

import hashlib
import os
from pathlib import Path
from typing import cast
from uuid import uuid4

import boto3
import duckdb
import pyarrow as pa
import pytest
from botocore.client import Config

from app.application.data import (
    AssetExportFormat,
    AssetExportWrite,
    CanonicalDisposition,
    CanonicalParquetStageRequest,
    RawObjectStageRequest,
)
from app.domain.data import ContentHash, RawRetentionClass
from app.infrastructure.data import (
    S3AssetExportStore,
    S3CanonicalObjectLocator,
    S3CanonicalObjectStore,
    S3Client,
    S3ImmutableObjectBackend,
    S3RawObjectStore,
)


def _required_environment(name: str) -> str:
    value = os.getenv(name)
    if not value:
        pytest.skip(f"缺少 {name}，跳过外部 S3 兼容验收。")
    return value


def test_isolated_s3_write_hash_query_and_audited_export(
    tmp_path: Path,
) -> None:
    endpoint = _required_environment("DM64_S3_ENDPOINT")
    bucket = _required_environment("DM64_S3_BUCKET")
    access_key = _required_environment("DM64_S3_ACCESS_KEY")
    secret_key = _required_environment("DM64_S3_SECRET_KEY")
    client = boto3.client(
        "s3",
        endpoint_url=endpoint,
        region_name="us-east-1",
        aws_access_key_id=access_key,
        aws_secret_access_key=secret_key,
        config=Config(
            signature_version="s3v4",
            s3={"addressing_style": "path"},
        ),
    )
    try:
        client.create_bucket(Bucket=bucket)
    except client.exceptions.BucketAlreadyOwnedByYou:
        pass
    backend = S3ImmutableObjectBackend(
        cast(S3Client, client),
        bucket=bucket,
        public_uri_prefix="https://dm64-data.test",
    )
    execution_id = str(uuid4())

    raw_store = S3RawObjectStore(backend)
    raw_request = RawObjectStageRequest(
        body=(
            (
                f'{{"execution_id":"{execution_id}",'
                '"rows":[{"value":7}]}'
            ).encode(),
        ),
        media_type="application/json",
        content_encoding="identity",
        retention_class=RawRetentionClass.STANDARD,
        max_bytes=1024,
    )
    raw_first = raw_store.commit(raw_store.stage(raw_request))
    raw_replay = raw_store.commit(raw_store.stage(raw_request))

    batch = pa.RecordBatch.from_pylist(
        [
            {"instrument_id": "fixture-1", "value": 7},
            {"instrument_id": "fixture-2", "value": 11},
        ]
    )
    canonical_store = S3CanonicalObjectStore(backend)
    staged = canonical_store.stage_parquet(
            CanonicalParquetStageRequest(
                partition_id=f"dm64-partition-{execution_id}",
            disposition=CanonicalDisposition.CANONICAL,
            batches=(batch,),
            contract_id="dm64-contract",
            contract_version=1,
            contract_schema_hash=ContentHash(
                f"sha256:{hashlib.sha256(b'dm64-schema').hexdigest()}"
            ),
            contract_definition_hash=ContentHash(
                f"sha256:{hashlib.sha256(b'dm64-contract').hexdigest()}"
            ),
                partition_key_hash=ContentHash(
                    "sha256:"
                    + hashlib.sha256(
                        f"dm64-partition-{execution_id}".encode()
                    ).hexdigest()
                ),
            max_bytes=1024 * 1024,
        )
    )
    canonical_store.commit(staged)
    local = S3CanonicalObjectLocator(
        backend,
        tmp_path / "query-cache",
        max_object_bytes=1024 * 1024,
    ).resolve(staged.object_uri)
    connection = duckdb.connect(":memory:")
    try:
        result = connection.execute(
            "SELECT count(*) AS rows, sum(value) AS total FROM read_parquet(?)",
            [str(local)],
        ).fetchone()
    finally:
        connection.close()

    artifact = local.read_bytes()
    manifest = b'{"version":1,"reason":"dm64_audited_export"}'
    exported = S3AssetExportStore(backend).publish_immutable(
            AssetExportWrite(
                export_id=str(uuid4()),
                snapshot_id=str(uuid4()),
            format=AssetExportFormat.PARQUET,
            artifact=artifact,
            artifact_hash=ContentHash(
                f"sha256:{hashlib.sha256(artifact).hexdigest()}"
            ),
            manifest=manifest,
            manifest_hash=ContentHash(
                f"sha256:{hashlib.sha256(manifest).hexdigest()}"
            ),
        )
    )

    assert raw_first.reused is False
    assert raw_replay.reused is True
    assert result == (2, 18)
    assert backend.read(
        backend.object_key(exported.object_uri),
        max_bytes=1024 * 1024,
        expected_hash=ContentHash(
            f"sha256:{hashlib.sha256(artifact).hexdigest()}"
        ),
        expected_size=len(artifact),
    ) == artifact
    assert backend.read(
        backend.object_key(exported.manifest_uri),
        max_bytes=1024,
        expected_hash=ContentHash(
            f"sha256:{hashlib.sha256(manifest).hexdigest()}"
        ),
        expected_size=len(manifest),
    ) == manifest
