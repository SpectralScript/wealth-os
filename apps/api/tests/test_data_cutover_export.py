from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest
import sqlalchemy as sa

from scripts.data_cutover import BundleError, CutoverBundle, LegacyBundleExporter

REPO_ROOT = Path(__file__).resolve().parents[3]
INVENTORY = (
    REPO_ROOT
    / "docs/archive/wealthquant/data-platform-transition/data-module-legacy-inventory.json"
)


def _legacy_connection() -> sa.Connection:
    engine = sa.create_engine("sqlite+pysqlite:///:memory:")
    metadata = sa.MetaData()
    sa.Table(
        "data_providers",
        metadata,
        sa.Column("id", sa.String, primary_key=True),
        sa.Column("code", sa.String, nullable=False),
        sa.Column("api_token", sa.String),
        sa.Column("credential_ref", sa.String),
    )
    sa.Table(
        "data_raw_snapshots",
        metadata,
        sa.Column("id", sa.String, primary_key=True),
        sa.Column("payload", sa.JSON, nullable=False),
    )
    metadata.create_all(engine)
    connection = engine.connect()
    connection.execute(
        sa.text(
            "INSERT INTO data_providers "
            "(id, code, api_token, credential_ref) "
            "VALUES ('p1', 'tushare', 'plain-secret', 'vault://data/tushare')"
        )
    )
    connection.execute(
        sa.text("INSERT INTO data_raw_snapshots (id, payload) VALUES ('r1', '{\"rows\":[1,2]}')")
    )
    connection.commit()
    return connection


def test_legacy_export_is_read_only_deterministic_and_secret_free(
    tmp_path: Path,
) -> None:
    connection = _legacy_connection()
    before = connection.execute(
        sa.text("SELECT id, code, api_token, credential_ref FROM data_providers")
    ).all()
    output = tmp_path / "bundle"
    exporter = LegacyBundleExporter(
        connection=connection,
        inventory_path=INVENTORY,
        output_root=output,
    )

    first = exporter.export()
    second = exporter.export()

    assert first.manifest.manifest_hash == second.manifest.manifest_hash
    assert (
        connection.execute(
            sa.text("SELECT id, code, api_token, credential_ref FROM data_providers")
        ).all()
        == before
    )
    provider = next(item for item in first.manifest.tables if item.name == "data_providers")
    record = first.records(provider)[0]
    assert "api_token" not in record.payload
    assert record.payload["credential_ref"] == "vault://data/tushare"
    assert record.secret_dispositions == ({"action": "dropped_secret", "path": "api_token"},)
    exported_text = "\n".join(
        path.read_text(encoding="utf-8") for path in output.rglob("*") if path.is_file()
    )
    assert "plain-secret" not in exported_text
    assert first.manifest.missing_tables


def test_cutover_bundle_rejects_tampered_table(tmp_path: Path) -> None:
    connection = _legacy_connection()
    output = tmp_path / "bundle"
    bundle = LegacyBundleExporter(
        connection=connection,
        inventory_path=INVENTORY,
        output_root=output,
    ).export()
    target = output / bundle.manifest.tables[0].file
    target.write_text(
        target.read_text(encoding="utf-8") + "{}\n",
        encoding="utf-8",
    )

    with pytest.raises(BundleError, match="hash"):
        CutoverBundle(output)


def test_existing_different_bundle_is_not_overwritten(tmp_path: Path) -> None:
    connection = _legacy_connection()
    output = tmp_path / "bundle"
    exporter = LegacyBundleExporter(
        connection=connection,
        inventory_path=INVENTORY,
        output_root=output,
    )
    exporter.export()
    connection.execute(
        sa.text(
            "INSERT INTO data_providers "
            "(id, code, api_token, credential_ref) "
            "VALUES ('p2', 'akshare', NULL, NULL)"
        )
    )
    connection.commit()

    with pytest.raises(BundleError, match="不同"):
        exporter.export()

    digest = hashlib.sha256((output / "manifest.json").read_bytes()).hexdigest()
    raw = json.loads((output / "manifest.json").read_text(encoding="utf-8"))
    assert digest
    assert raw["manifest_hash"]
