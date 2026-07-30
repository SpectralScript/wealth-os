"""SDK 稳定错误边界。"""

from __future__ import annotations


class DataClientError(RuntimeError):
    """所有 SDK 错误的基类。"""


class DataTransportError(DataClientError):
    """请求未得到可解释的数据平台响应。"""


class DataAPIError(DataClientError):
    """数据平台返回的结构化 HTTP 错误。"""

    def __init__(self, *, status_code: int, code: str, message: str) -> None:
        super().__init__(f"{code}: {message}")
        self.status_code = status_code
        self.code = code
        self.message = message


class DataContractError(DataClientError):
    """响应不符合 SDK 所依赖的目标 OpenAPI 契约。"""


class DataIntegrityError(DataClientError):
    """Arrow 内容或消费凭据校验失败。"""


class DataRunTimeoutError(DataClientError):
    """异步运行未在调用方给定的期限内进入终态。"""


class AgentToolPolicyError(DataClientError):
    """Agent 工具请求超出只读、有界或确认政策。"""
