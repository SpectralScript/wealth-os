from __future__ import annotations

import json
import sqlite3
import sys
from copy import deepcopy
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from audit_wealth_os_legacy_execution_data import (  # noqa: E402
    AuditError,
    audit_sqlite,
)
from verify_wealth_os_legacy_execution_disposition import validate  # noqa: E402

MANIFEST_PATH = (
    REPO_ROOT / "docs/project/wealth-os-legacy-execution-disposition.json"
)


def _manifest() -> dict[str, object]:
    return json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))


def _write_manifest(tmp_path: Path, manifest: dict[str, object]) -> Path:
    path = tmp_path / "disposition.json"
    path.write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
    return path


def test_current_legacy_execution_disposition_is_complete() -> None:
    assert validate(REPO_ROOT, MANIFEST_PATH) == []


def test_missing_table_disposition_is_rejected(tmp_path: Path) -> None:
    manifest = deepcopy(_manifest())
    tables = manifest["tables"]
    assert isinstance(tables, list)
    tables.pop()

    errors = validate(REPO_ROOT, _write_manifest(tmp_path, manifest))

    assert any("LEG-DISP-001..026" in error for error in errors)
    assert any("26 张表" in error for error in errors)


def test_foreign_key_drift_is_rejected(tmp_path: Path) -> None:
    manifest = deepcopy(_manifest())
    tables = manifest["tables"]
    assert isinstance(tables, list)
    order_event = next(
        item
        for item in tables
        if isinstance(item, dict) and item.get("table") == "broker_order_events"
    )
    order_event["foreign_keys"] = []

    errors = validate(REPO_ROOT, _write_manifest(tmp_path, manifest))

    assert "broker_order_events 的外键清单与 ORM 不一致。" in errors


def test_missing_source_disposition_is_rejected(tmp_path: Path) -> None:
    manifest = deepcopy(_manifest())
    sources = manifest["source_dispositions"]
    assert isinstance(sources, list)
    sources.pop()

    errors = validate(REPO_ROOT, _write_manifest(tmp_path, manifest))

    assert any("LEG-SRC-DISP-001..028" in error for error in errors)
    assert any("全部读写路径" in error for error in errors)


def test_sqlite_audit_reports_risk_without_exposing_secrets(tmp_path: Path) -> None:
    database = tmp_path / "legacy.db"
    connection = sqlite3.connect(database)
    connection.executescript(
        """
        CREATE TABLE orders (
            id TEXT PRIMARY KEY,
            broker_type TEXT NOT NULL,
            environment TEXT NOT NULL,
            status TEXT NOT NULL,
            broker_order_id TEXT
        );
        CREATE TABLE broker_credentials (
            id TEXT PRIMARY KEY,
            status TEXT NOT NULL,
            encryption_version INTEGER NOT NULL,
            key_version TEXT NOT NULL,
            encrypted_secret_ref TEXT,
            secret_hint TEXT
        );
        CREATE TABLE fx_conversion_submissions (
            id TEXT PRIMARY KEY,
            status TEXT NOT NULL,
            reservation_status TEXT NOT NULL,
            raw_payload TEXT
        );
        CREATE TABLE reconciliation_runs (
            id TEXT PRIMARY KEY,
            status TEXT NOT NULL
        );
        CREATE TABLE reconciliation_issues (
            id TEXT PRIMARY KEY,
            status TEXT NOT NULL
        );

        INSERT INTO orders VALUES
            ('order-live', 'ibkr', 'live', 'submitted', 'external-1'),
            ('order-sim', 'simulated', 'paper', 'filled', NULL);
        INSERT INTO broker_credentials VALUES
            ('credential-1', 'active', 2, 'key-v3',
             'DO-NOT-LEAK-ENCRYPTED-REF', 'DO-NOT-LEAK-HINT');
        INSERT INTO fx_conversion_submissions VALUES
            ('fx-1', 'submitted', 'reserved', 'DO-NOT-LEAK-PAYLOAD');
        INSERT INTO reconciliation_runs VALUES ('run-1', 'running');
        INSERT INTO reconciliation_issues VALUES ('issue-1', 'open');
        """
    )
    connection.commit()
    connection.close()

    report = audit_sqlite(database, _manifest())
    serialized = json.dumps(report, ensure_ascii=False)

    assert report["mode"] == "sqlite-read-only"
    assert report["order_risk"]["non_simulated_active"] == 1
    assert report["fx_submission_risk"]["dangerous_total"] == 1
    assert report["credential_distribution"] == [
        {
            "status": "active",
            "encryption_version": 2,
            "key_version": "key-v3",
            "row_count": 1,
        }
    ]
    assert "DO-NOT-LEAK" not in serialized
    assert "encrypted_secret_ref" not in serialized
    assert "secret_hint" not in serialized
    assert "raw_payload" not in serialized


def test_sqlite_audit_does_not_create_missing_database(tmp_path: Path) -> None:
    database = tmp_path / "missing.db"

    with pytest.raises(AuditError, match="SQLite 数据库不存在"):
        audit_sqlite(database, _manifest())

    assert not database.exists()
