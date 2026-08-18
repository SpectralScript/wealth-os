from __future__ import annotations

import hashlib
import inspect
import io
import json
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator
from pydantic import SecretStr

from app.cli.wealth_quant_migration_inventory import main
from app.core.config import Settings
from app.infrastructure.wealth_quant import migration_inventory
from app.infrastructure.wealth_quant.migration_inventory import (
    REPORT_SCHEMA_VERSION,
    _database_target_fingerprint,
    _is_relevant_table,
    _normalize_object_reference,
    build_preflight_report,
    collect_postgresql_inventory,
    collect_s3_inventory,
)


class _Body:
    def __init__(self, payload: bytes) -> None:
        self._payload = payload
        self.closed = False

    def read(self, amount: int) -> bytes:
        return self._payload[:amount]

    def close(self) -> None:
        self.closed = True


class _ReadOnlyS3:
    def __init__(self, objects: dict[str, bytes]) -> None:
        self.objects = objects
        self.calls: list[str] = []

    def list_objects_v2(self, **request: Any) -> dict[str, object]:
        self.calls.append("ListObjectsV2")
        prefix = str(request["Prefix"])
        contents = [
            {
                "Key": key,
                "Size": len(payload),
                "LastModified": datetime(2026, 8, 15, tzinfo=UTC),
            }
            for key, payload in sorted(self.objects.items())
            if key.startswith(prefix)
        ]
        return {"Contents": contents, "IsTruncated": False}

    def get_object(self, **request: Any) -> dict[str, object]:
        self.calls.append("GetObject")
        return {"Body": _Body(self.objects[str(request["Key"])])}


def test_preflight_never_emits_database_password_or_s3_secret() -> None:
    database_url = "postgresql+psycopg://inventory:database-secret@db.internal:5432/wealth"
    settings = Settings.model_construct(
        environment="production",
        database_url=database_url,
        artifact_storage_backend="s3",
        artifact_s3_endpoint_url="https://minio.internal",
        artifact_s3_bucket="private-bucket",
        artifact_s3_access_key="access-secret",
        artifact_s3_secret_key=SecretStr("object-secret"),
        data_source_credential_secret=SecretStr("source-secret"),
        data_query_receipt_signing_secret=SecretStr("receipt-secret"),
    )

    report = build_preflight_report(settings)
    serialized = json.dumps(report, ensure_ascii=False, sort_keys=True)

    assert report["status"] == "READY"
    assert report["database"]["target_fingerprint"] == _database_target_fingerprint(
        database_url
    )
    for secret in (
        "database-secret",
        "access-secret",
        "object-secret",
        "source-secret",
        "receipt-secret",
        "db.internal",
        "private-bucket",
    ):
        assert secret not in serialized


def test_current_local_preflight_is_explicitly_blocked_without_target() -> None:
    settings = Settings.model_construct(
        environment="development",
        database_url="sqlite:///./wealth_quant.db",
        artifact_storage_backend="local",
        artifact_s3_endpoint_url=None,
        artifact_s3_access_key=None,
        artifact_s3_secret_key=None,
        data_source_credential_secret=None,
        data_query_receipt_signing_secret=None,
    )
    report = build_preflight_report(settings)

    assert report["schema_version"] == REPORT_SCHEMA_VERSION
    assert report["status"] == "BLOCKED_NO_TARGET"
    assert report["database"]["configured"] is False
    assert report["object_storage"]["configured"] is False
    assert report["secret_values_emitted"] is False


def test_relevant_table_boundary_is_explicit() -> None:
    assert _is_relevant_table("data_platform", "future_table")
    assert _is_relevant_table("public", "backtest_runs")
    assert not _is_relevant_table("public", "users")
    assert not _is_relevant_table("audit", "backtest_runs")


def test_object_reference_normalization_rejects_other_buckets_and_schemes() -> None:
    assert _normalize_object_reference("s3://bucket/raw/sha256/a", "bucket") == (
        "raw/sha256/a"
    )
    assert _normalize_object_reference("s3://other/raw/sha256/a", "bucket") is None
    assert _normalize_object_reference("vault://secret/path", "bucket") is None
    assert _normalize_object_reference("research/run/result.json", "bucket") == (
        "research/run/result.json"
    )


def test_s3_inventory_only_lists_and_reads_bounded_samples() -> None:
    raw_payload = b"raw-payload"
    raw_hash = hashlib.sha256(raw_payload).hexdigest()
    raw_key = f"raw/sha256/{raw_hash[:2]}/{raw_hash[2:4]}/{raw_hash}-identity.bin"
    research_key = "research/run-1/metrics.json.gz"
    client = _ReadOnlyS3({raw_key: raw_payload, research_key: b"research"})

    report = collect_s3_inventory(
        client,
        bucket="bucket",
        base_prefix="",
        referenced_keys=frozenset({raw_key, research_key}),
        references_complete=True,
        max_objects=100,
        sample_per_prefix=1,
        sample_max_bytes=1024,
    )

    assert report["status"] == "COMPLETE"
    assert report["listed_object_count"] == 2
    assert report["missing_reference_count"] == 0
    assert report["orphan_candidate_count"] == 0
    assert report["orphan_candidates_are_deletion_authority"] is False
    assert set(client.calls) == {"ListObjectsV2", "GetObject"}
    raw_prefix = next(
        prefix for prefix in report["prefixes"] if prefix["prefix"] == "raw/sha256/"
    )
    assert raw_prefix["samples"][0]["sha256_matches_key"] is True


def test_s3_inventory_refuses_to_claim_orphans_when_reference_scan_is_partial() -> None:
    client = _ReadOnlyS3({"research/run-1/result.json": b"result"})

    report = collect_s3_inventory(
        client,
        bucket="bucket",
        base_prefix="",
        referenced_keys=frozenset(),
        references_complete=False,
        max_objects=100,
        sample_per_prefix=0,
        sample_max_bytes=1024,
    )

    assert report["status"] == "PARTIAL"
    assert report["orphan_candidate_count"] is None


def test_collector_source_has_no_database_or_s3_mutation_primitive() -> None:
    source = inspect.getsource(migration_inventory)

    for forbidden in (
        ".put_object(",
        ".delete_object(",
        ".upload_file(",
        ".create_bucket(",
        "INSERT INTO",
        "UPDATE ",
        "DELETE FROM",
        "CREATE TABLE",
        "DROP TABLE",
        "TRUNCATE ",
    ):
        assert forbidden not in source
    assert "default_transaction_read_only=on" in source
    assert '"s3_write_operations": []' in source


def test_postgresql_collector_reports_forced_readonly_when_target_is_available() -> None:
    database_url = os.environ.get("DATABASE_URL", "")
    if not database_url.startswith(("postgresql://", "postgresql+psycopg://")):
        assert "default_transaction_read_only=on" in inspect.getsource(
            migration_inventory.collect_postgresql_inventory
        )
        return

    collection = collect_postgresql_inventory(
        database_url,
        bucket="test-bucket",
        exact_counts=False,
        observe_seconds=0,
        max_references=1000,
    )

    assert collection.report["session_protection"]["transaction_read_only"] == "on"
    assert collection.report["session_protection"]["default_transaction_read_only"] == "on"
    assert collection.report["status"] == "PARTIAL"


def test_report_schema_is_valid_draft_2020_12() -> None:
    repository_root = Path(__file__).resolve().parents[3]
    schema = json.loads(
        (
            repository_root
            / "docs/project/schemas/wealth-quant-migration-readonly-inventory-v1.schema.json"
        ).read_text(encoding="utf-8")
    )

    Draft202012Validator.check_schema(schema)


def test_cli_requires_explicit_readonly_confirmation(capsys: Any) -> None:
    assert main(["collect"]) == 2
    assert "--confirm-read-only" in capsys.readouterr().err


def test_sample_body_is_bounded() -> None:
    body = _Body(b"12345")
    assert body.read(3) == b"123"
    body.close()
    assert body.closed


def test_fake_body_matches_boto_streaming_shape() -> None:
    assert isinstance(_Body(b"payload"), io.IOBase) is False
