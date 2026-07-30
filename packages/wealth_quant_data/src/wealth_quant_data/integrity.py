"""与服务端一致的 Arrow 内容校验。"""

from __future__ import annotations

import hashlib

import pyarrow as pa

from .errors import DataIntegrityError
from .models import QueryReceipt


def arrow_table_hash(table: pa.Table) -> str:
    """按无 schema metadata、合并 chunk 的 Arrow IPC 计算确定性摘要。"""

    canonical = table.combine_chunks().replace_schema_metadata(None)
    sink = pa.BufferOutputStream()
    with pa.ipc.new_stream(sink, canonical.schema) as writer:
        writer.write_table(canonical)
    return f"sha256:{hashlib.sha256(sink.getvalue().to_pybytes()).hexdigest()}"


def verify_arrow_table(table: pa.Table, receipt: QueryReceipt) -> None:
    if table.num_rows != receipt.result_row_count:
        raise DataIntegrityError(
            f"Arrow 行数不匹配：expected={receipt.result_row_count}, actual={table.num_rows}。"
        )
    actual_hash = arrow_table_hash(table)
    if actual_hash != receipt.result_hash:
        raise DataIntegrityError(
            f"Arrow 结果 hash 不匹配：expected={receipt.result_hash}, actual={actual_hash}。"
        )


def read_verified_arrow_ipc(content: bytes, receipt: QueryReceipt) -> pa.Table:
    """读取 Arrow stream/file，并依据 QueryReceipt 校验 canonical table。"""

    buffer = pa.py_buffer(content)
    try:
        table = pa.ipc.open_stream(buffer).read_all()
    except pa.ArrowInvalid:
        try:
            table = pa.ipc.open_file(buffer).read_all()
        except pa.ArrowInvalid as error:
            raise DataIntegrityError("内容不是有效的 Arrow IPC stream 或 file。") from error
    verify_arrow_table(table, receipt)
    return table


def verify_artifact_bytes(content: bytes, expected_hash: str) -> None:
    actual_hash = f"sha256:{hashlib.sha256(content).hexdigest()}"
    if actual_hash != expected_hash:
        raise DataIntegrityError(
            f"导出制品 hash 不匹配：expected={expected_hash}, actual={actual_hash}。"
        )
