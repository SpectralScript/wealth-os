"""宿主执行请求的规范 JSON 和内容身份，供各类任务共同使用。"""

import hashlib
import json


def canonical(value: object) -> str:
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    )


def content_hash(value: object) -> str:
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def execution_request_hash(
    operation: str,
    input_json: str,
    environment_profile_id: str,
    *,
    persist_result: bool | None = None,
) -> str:
    """未声明持久化字段的操作沿用原始请求结构，避免已有任务身份发生变化。"""
    payload = {
        "operation": operation,
        "input": json.loads(input_json),
        "environment_profile_id": environment_profile_id,
    }
    if persist_result is not None:
        payload["persist_result"] = persist_result
    return content_hash(payload)
