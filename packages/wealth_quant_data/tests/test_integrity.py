from __future__ import annotations

import pyarrow as pa
import pytest

from wealth_quant_data import (
    DataIntegrityError,
    QueryReceipt,
    arrow_table_hash,
    read_verified_arrow_ipc,
    verify_artifact_bytes,
)


def _receipt(table: pa.Table) -> QueryReceipt:
    return QueryReceipt.from_payload(
        {
            "id": "11111111-1111-4111-8111-111111111111",
            "snapshot_id": "22222222-2222-4222-8222-222222222222",
            "release_id": "33333333-3333-4333-8333-333333333333",
            "release_channel": "research",
            "release_generation": 1,
            "manifest_hash": "sha256:manifest",
            "result_row_count": table.num_rows,
            "result_truncated": False,
            "result_hash": arrow_table_hash(table),
            "query_hash": "sha256:query",
            "receipt_hash": "sha256:receipt",
            "persistence": "persisted",
        }
    )


def _stream_bytes(table: pa.Table) -> bytes:
    sink = pa.BufferOutputStream()
    with pa.ipc.new_stream(sink, table.schema) as writer:
        writer.write_table(table)
    return sink.getvalue().to_pybytes()


def test_arrow_ipc_is_verified_with_server_canonical_hash() -> None:
    table = pa.table({"instrument_id": ["i-1", "i-2"], "close": [10.25, 10.5]})
    receipt = _receipt(table)

    restored = read_verified_arrow_ipc(_stream_bytes(table), receipt)

    assert restored.equals(table)
    assert arrow_table_hash(restored) == receipt.result_hash


def test_arrow_tampering_and_artifact_tampering_fail_closed() -> None:
    original = pa.table({"value": [1, 2]})
    changed = pa.table({"value": [1, 3]})
    receipt = _receipt(original)

    with pytest.raises(DataIntegrityError, match="hash 不匹配"):
        read_verified_arrow_ipc(_stream_bytes(changed), receipt)
    with pytest.raises(DataIntegrityError, match="制品 hash 不匹配"):
        verify_artifact_bytes(b"changed", "sha256:not-the-hash")
