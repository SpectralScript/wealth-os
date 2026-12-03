"""S02 独立合成样本入口；只通过公共 writer 创建技术版本，禁止用于真实行情。"""

from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from pathlib import Path


def create_fixed_data_fixture(root: Path) -> dict[str, str]:
    import pyarrow as pa  # type: ignore[import-untyped]
    from wealth_quant import WorkspaceConfig, open_workspace
    from wealth_quant.artifacts import ArtifactKind
    from wealth_quant.data import (
        BuildRecipe,
        DataKind,
        DataPartitionWrite,
        DataSpec,
        RevisionMode,
        SourceArchive,
        SourceContent,
    )
    from wealth_quant.data.arrow_stream import encode_partition

    schema = pa.schema(
        [
            pa.field("symbol", pa.string(), nullable=False),
            pa.field("trade_date", pa.date32(), nullable=False),
            pa.field("known_at", pa.timestamp("us", tz="UTC"), nullable=False),
            pa.field("close", pa.float64(), metadata={b"unit": b"CNY/share"}),
            pa.field("volume", pa.int64()),
        ]
    )
    spec = DataSpec(
        name="os_fixture_daily_prices",
        kind=DataKind.STANDARD,
        schema=schema,
        primary_key=("symbol", "trade_date", "known_at"),
        revision_key=("symbol", "trade_date"),
        business_time_fields=("trade_date",),
        partition_fields=("month",),
        partition_time_field="trade_date",
        partition_unit="month",
        history_mode="complete",
    )
    known = datetime(2026, 10, 20, 8, tzinfo=UTC)
    rows = [
        {
            "symbol": symbol,
            "trade_date": date(2026, 10, 1) + timedelta(days=i),
            "known_at": known,
            "close": None if i == 0 and symbol == "000001.SZ" else 10.0 + i,
            "volume": 0 if i == 0 else 100 + i,
        }
        for symbol in ("000001.SZ", "600000.SH")
        for i in range(12)
    ]
    rows.append({**rows[1], "known_at": known + timedelta(days=1), "close": 42.5})
    batch = pa.RecordBatch.from_pylist(rows, schema=schema)
    with open_workspace(WorkspaceConfig(root=root)) as opened:
        implementation = opened.artifacts.put_bytes(
            ArtifactKind.DIAGNOSTICS,
            b'{"fixture":"os-p02-s02-v1"}',
            media_type="application/json",
            created_at=known,
        ).artifact_hash
        archive = SourceArchive(opened.data.repository)
        snapshot = archive.archive(
            SourceContent(
                "synthetic_local_fixture",
                spec.name,
                schema,
                (batch,),
                known + timedelta(days=2),
                RevisionMode.COMPLETE,
            ),
            environment={"fixture": "os-p02-s02-v1"},
        )
        payload, count = encode_partition(
            archive.read_batches(snapshot.raw_version_id), schema=schema, batch_rows=16
        )
        assert snapshot.snapshot_id is not None
        versions = {}
        for mode in ("complete", "current_restated"):
            target = replace(spec, history_mode=mode)
            version = opened.data.repository.publish(
                spec=target,
                recipe=BuildRecipe(
                    target=target.name,
                    implementation_hash=implementation,
                    upstream_versions={"raw": snapshot.raw_version_id},
                    source_snapshots={"synthetic_local_fixture": snapshot.snapshot_id},
                    parameters={"fixture_version": 1, "history_mode": mode},
                ),
                partitions=(
                    DataPartitionWrite(
                        key={"month": "2026-10"},
                        payload=payload,
                        row_count=count,
                        business_time_start=date(2026, 10, 1),
                        business_time_end=date(2026, 10, 13),
                    ),
                ),
                environment={"fixture": "os-p02-s02-v1"},
            )
            versions[mode] = str(version.version_id)
        return {
            **versions,
            "raw_version": str(snapshot.raw_version_id),
            "snapshot_id": str(snapshot.snapshot_id),
        }
