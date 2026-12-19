"""保护固定观测翻页位置，读取已在 Dataset 发布时核验的覆盖汇总。"""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import json
import os
from dataclasses import asdict
from datetime import date
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import TYPE_CHECKING, Any

from app.application.quant_gateway import QuantGatewayArtifactError, QuantGatewayInputError
from app.core.config import get_settings
from app.domain.execution_identity import canonical, content_hash

if TYPE_CHECKING:
    from wealth_quant.datasets import Dataset, DatasetCursor

_MAX_COVERAGE_BYTES = 64 * 1024


def _signature(purpose: str, data: bytes) -> str:
    key = get_settings().jwt_secret_key.encode()
    return hmac.digest(key, purpose.encode() + b"\x00" + data, "sha256").hex()


def encode_cursor(cursor: DatasetCursor | None, binding: dict[str, str]) -> str | None:
    """签名绑定固定 Dataset、因子与覆盖策略，日期和筛选由库继续核验。"""
    if cursor is None:
        return None
    value = {
        **binding,
        "query": cursor.query_hash,
        "day": cursor.sample_date.isoformat(),
        "entity": cursor.entity_id,
        "resume": cursor.resume_from.isoformat() if cursor.resume_from else None,
    }
    payload = canonical(value).encode()
    return (
        base64.urlsafe_b64encode(payload).decode().rstrip("=")
        + "."
        + _signature("factor-cursor/v1", payload)
    )


def decode_cursor(token: str | None, binding: dict[str, str]) -> DatasetCursor | None:
    if token is None:
        return None
    from wealth_quant.datasets import DatasetCursor

    try:
        encoded, signature = token.split(".")
        payload = base64.b64decode(
            encoded + "=" * (-len(encoded) % 4), altchars=b"-_", validate=True
        )
        if not hmac.compare_digest(signature, _signature("factor-cursor/v1", payload)):
            raise ValueError("签名不同")
        value = json.loads(payload)
        if any(value.get(k) != expected for k, expected in binding.items()):
            raise ValueError("固定读取范围不同")
        return DatasetCursor(
            value["query"],
            date.fromisoformat(value["day"]),
            value["entity"],
            date.fromisoformat(value["resume"]) if value["resume"] else None,
        )
    except (ValueError, TypeError, KeyError, AttributeError, binascii.Error) as error:
        raise QuantGatewayInputError("续页位置已失效，请返回固定配置的第一页。") from error


def _receipt_path(root: Path, dataset_id: str, policy_hash: str) -> Path:
    key = content_hash({"dataset_id": dataset_id, "policy_hash": policy_hash})
    return root / f"factor-coverage-{key}.json"


def publish_coverage(root: Path, dataset: Dataset, policy: dict[str, Any]) -> None:
    """在成功登记前从完整固定视图计算一次原分母，并原子保存。"""
    from wealth_quant.datasets import ReadinessPolicy

    readiness = dataset.readiness(ReadinessPolicy(**policy["policy"]))
    body = {
        "dataset_id": str(dataset.dataset_id),
        "policy_hash": policy["policy_hash"],
        "ready": readiness.ready,
        "blockers": list(readiness.blockers),
        "warnings": list(readiness.warnings),
        "coverage": [{**asdict(item), "coverage": item.coverage} for item in readiness.checks],
    }
    data = canonical(body).encode()
    envelope = canonical(
        {
            "body": body,
            "digest": hashlib.sha256(data).hexdigest(),
            "signature": _signature("factor-coverage/v1", data),
        }
    ).encode()
    if len(envelope) > _MAX_COVERAGE_BYTES:
        raise QuantGatewayArtifactError("固定覆盖汇总超过 64 KiB，请缩小配置中的特征范围。")
    path = _receipt_path(root, body["dataset_id"], body["policy_hash"])
    if path.exists():
        try:
            if read_coverage(root, body["dataset_id"], body["policy_hash"]) == body:
                return
        except QuantGatewayArtifactError:
            # 汇总可由刚完成全量核验的原快照恢复；现有正文和版本索引继续按原编号保留。
            pass
    with NamedTemporaryFile(dir=root, prefix=".factor-coverage-", delete=False) as stream:
        pending = Path(stream.name)
        try:
            stream.write(envelope)
            stream.flush()
            os.fsync(stream.fileno())
            pending.replace(path)
        finally:
            pending.unlink(missing_ok=True)


def read_coverage(root: Path, dataset_id: str, policy_hash: str) -> dict[str, Any]:
    """分页只读取汇总。正文分区仍由公共库按实际页面验证。"""
    path = _receipt_path(root, dataset_id, policy_hash)
    try:
        with path.open("rb") as stream:
            payload = stream.read(_MAX_COVERAGE_BYTES + 1)
        if len(payload) > _MAX_COVERAGE_BYTES:
            raise ValueError("覆盖汇总过大")
        envelope = json.loads(payload)
        body: dict[str, Any] = envelope["body"]
        data = canonical(body).encode()
        if (
            body["dataset_id"] != dataset_id
            or body["policy_hash"] != policy_hash
            or envelope["digest"] != hashlib.sha256(data).hexdigest()
            or not hmac.compare_digest(
                envelope["signature"], _signature("factor-coverage/v1", data)
            )
        ):
            raise ValueError("覆盖身份不同")
        return body
    except (OSError, ValueError, TypeError, KeyError) as error:
        raise QuantGatewayArtifactError(
            "无法读取已登记的固定覆盖汇总，请由原固定 Dataset 重新生成。"
        ) from error
