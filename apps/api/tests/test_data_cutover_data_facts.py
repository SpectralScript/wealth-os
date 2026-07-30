from __future__ import annotations

import json
from pathlib import Path

import pyarrow.parquet as pq
import pytest
import sqlalchemy as sa

from scripts.data_cutover import (
    DataFactRebuilder,
    DataFactRebuildError,
    LegacyBundleExporter,
)
from tests.test_data_cutover_export import INVENTORY


def _fact_connection(*, nested: bool = False) -> sa.Connection:
    engine = sa.create_engine("sqlite+pysqlite:///:memory:")
    metadata = sa.MetaData()
    sa.Table(
        "data_raw_snapshots",
        metadata,
        sa.Column("id", sa.String, primary_key=True),
        sa.Column("payload", sa.JSON, nullable=False),
    )
    sa.Table(
        "daily_bars",
        metadata,
        sa.Column("id", sa.String, primary_key=True),
        sa.Column("symbol", sa.String, nullable=False),
        sa.Column("trade_date", sa.String, nullable=False),
        sa.Column("created_at", sa.String, nullable=False),
        sa.Column("open", sa.Float, nullable=False),
        sa.Column("close", sa.Float, nullable=False),
        sa.Column("metadata", sa.JSON),
    )
    metadata.create_all(engine)
    connection = engine.connect()
    connection.execute(
        sa.text(
            "INSERT INTO data_raw_snapshots (id, payload) "
            'VALUES (\'raw-1\', \'{"rows":[{"symbol":"000001.SZ"}]}\')'
        )
    )
    metadata_value = '\'{"vendor":"legacy"}\'' if nested else "NULL"
    connection.execute(
        sa.text(
            "INSERT INTO daily_bars "
            "(id, symbol, trade_date, created_at, open, close, metadata) VALUES "
            "('bar-1', '000001.SZ', '2026-07-29', "
            "'2026-07-30T01:02:03Z', 10.0, 10.5, "
            f"{metadata_value})"
        )
    )
    connection.commit()
    return connection


def test_data_fact_rebuild_is_idempotent_and_preserves_evidence(tmp_path: Path) -> None:
    bundle = LegacyBundleExporter(
        connection=_fact_connection(),
        inventory_path=INVENTORY,
        output_root=tmp_path / "bundle",
    ).export()
    rebuilder = DataFactRebuilder(
        bundle=bundle,
        object_root=tmp_path / "objects",
    )

    first = rebuilder.rebuild()
    second = rebuilder.rebuild()

    assert first.receipt_hash == second.receipt_hash
    assert len(first.raw_facts) == 1
    assert len(first.canonical_facts) == 1
    raw = first.raw_facts[0]
    assert raw.object_hash.startswith("sha256:")
    assert raw.byte_size > 0
    canonical = first.canonical_facts[0]
    assert canonical.asset_key == "cn_a_daily_bars"
    assert canonical.row_count == 1
    assert canonical.schema_hash.startswith("sha256:")
    assert canonical.effective_time_range["start"] == "2026-07-29T00:00:00Z"
    assert canonical.known_time_range["start"] == "2026-07-30T01:02:03Z"
    assert canonical.ingested_time_range["start"] == "2026-07-30T01:02:03Z"
    assert canonical.coverage["identifiers"] == ["000001.SZ"]
    assert first.snapshot_manifest["row_count"] == 1
    assert first.releases[0]["channel"] == "production"
    assert {item["kind"] for item in first.lineage} == {
        "legacy_record_to_raw_object",
        "legacy_table_to_canonical_partition",
        "snapshot_to_release",
    }

    object_path = (
        tmp_path
        / "objects"
        / canonical.object_uri.split(
            "/data-platform-cutover/",
            maxsplit=1,
        )[1]
    )
    table = pq.read_table(object_path)
    assert table.num_rows == canonical.row_count
    assert "payload" not in table.column_names
    assert (
        json.loads((tmp_path / "objects/cutover-data-facts.json").read_text(encoding="utf-8"))[
            "receipt_hash"
        ]
        == first.receipt_hash
    )


def test_nested_generic_json_is_rejected_from_canonical_path(tmp_path: Path) -> None:
    bundle = LegacyBundleExporter(
        connection=_fact_connection(nested=True),
        inventory_path=INVENTORY,
        output_root=tmp_path / "bundle",
    ).export()

    with pytest.raises(DataFactRebuildError, match="资产专用转换器"):
        DataFactRebuilder(
            bundle=bundle,
            object_root=tmp_path / "objects",
        ).rebuild()
