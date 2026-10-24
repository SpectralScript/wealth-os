"""仅消费服务端固定的候选配置，不接受用户提交凭证、源码路径或环境正文。"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from app.application.program_runs import ExecutionEnvironmentError
from app.domain.risk_execution import canonical, content_hash

CATALOG = Path(__file__).with_name("catalog.json")
API_ROOT = Path(__file__).resolve().parents[3]


class FixedEnvironmentCatalog:
    def entries(self) -> list[dict[str, Any]]:
        try:
            entries = json.loads(CATALOG.read_text())["environments"]
            result = []
            for item in entries:
                profile = dict(item)
                profile_id = profile.pop("profile_id")
                if profile_id != "sha256:" + content_hash(profile):
                    raise ValueError("环境配置摘要不符。")
                for relative, expected in profile["code_sha256"].items():
                    path = (API_ROOT / relative).resolve()
                    if (
                        not path.is_relative_to(API_ROOT / "app")
                        or hashlib.sha256(path.read_bytes()).hexdigest() != expected
                    ):
                        raise ValueError("调用代码与已验收环境配置不一致。")
                result.append(item)
            return result
        except (OSError, ValueError, KeyError, TypeError) as error:
            raise ExecutionEnvironmentError(
                "执行环境目录不可用，请核对候选证据和代码版本。"
            ) from error

    def resolve(self, profile_id: str) -> str:
        for item in self.entries():
            if item["profile_id"] == profile_id:
                return canonical(item)
        raise ExecutionEnvironmentError("执行环境未列入当前允许目录。")
