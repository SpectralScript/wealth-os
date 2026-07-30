"""默认只读、显式有界的 Agent 数据工具。"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

from .client import AcceptedRun, DataClient
from .errors import AgentToolPolicyError
from .models import FitnessRequest, JsonObject, QueryRequest, QueryResult, RunRequest, RunStatus

AGENT_PREVIEW_MAX_ROWS = 100
AGENT_PREVIEW_MAX_FIELDS = 16
AGENT_PREVIEW_MAX_SCAN_BYTES = 64 * 1024 * 1024
AGENT_LINEAGE_MAX_NODES = 200


@dataclass(frozen=True, slots=True)
class WriteConfirmation:
    """宿主交互层签发的 opaque 确认引用；确认事实不由 Agent 自报。"""

    confirmation_id: str = field(repr=False)
    action: str
    reason: str


class RestrictedDataTools:
    """首批 Agent 工具；不提供 export、发布、waive 或任意 SQL 能力。"""

    def __init__(
        self,
        client: DataClient,
        *,
        confirmation_verifier: Callable[[WriteConfirmation], bool] | None = None,
    ) -> None:
        self._client = client
        self._confirmation_verifier = confirmation_verifier

    def list_data_assets(
        self,
        *,
        limit: int = 50,
        cursor: str | None = None,
        search: str | None = None,
    ) -> JsonObject:
        if not 1 <= limit <= 100:
            raise AgentToolPolicyError("Agent 资产列表 limit 必须在 1..100。")
        return self._client.assets.list(limit=limit, cursor=cursor, search=search)

    def describe_data_asset(self, asset_key: str) -> JsonObject:
        return self._client.assets.get(asset_key)

    def evaluate_data_fitness(
        self,
        asset_key: str,
        request: FitnessRequest,
    ) -> JsonObject:
        return self._client.evaluate_fitness(asset_key, request)

    def query_data_asset_preview(self, request: QueryRequest) -> QueryResult:
        if request.limit > AGENT_PREVIEW_MAX_ROWS:
            raise AgentToolPolicyError(
                f"Agent preview 最多返回 {AGENT_PREVIEW_MAX_ROWS} 行。"
            )
        if len(request.selected_fields) > AGENT_PREVIEW_MAX_FIELDS:
            raise AgentToolPolicyError(
                f"Agent preview 最多选择 {AGENT_PREVIEW_MAX_FIELDS} 个字段。"
            )
        if request.max_scan_bytes > AGENT_PREVIEW_MAX_SCAN_BYTES:
            raise AgentToolPolicyError(
                "Agent preview max_scan_bytes 超出 64 MiB 上限。"
            )
        if request.purpose != "research":
            raise AgentToolPolicyError("Agent preview 只允许 research purpose。")
        return self._client.query(request)

    def get_data_lineage(
        self,
        snapshot_id: str,
        *,
        max_nodes: int = AGENT_LINEAGE_MAX_NODES,
    ) -> JsonObject:
        if not 1 <= max_nodes <= AGENT_LINEAGE_MAX_NODES:
            raise AgentToolPolicyError(
                f"Agent lineage max_nodes 必须在 1..{AGENT_LINEAGE_MAX_NODES}。"
            )
        return self._client.lineage(
            snapshot_id,
            include_consumers=False,
            max_nodes=max_nodes,
        )

    def create_asset_run(
        self,
        asset_key: str,
        request: RunRequest,
        *,
        idempotency_key: str,
        confirmation: WriteConfirmation,
    ) -> AcceptedRun:
        if (
            not confirmation.confirmation_id
            or confirmation.action != "create_asset_run"
            or not confirmation.reason.strip()
        ):
            raise AgentToolPolicyError(
                "创建 DataRun 需要宿主签发 action=create_asset_run 的 opaque 确认和原因。"
            )
        if confirmation.reason.strip() != request.reason.strip():
            raise AgentToolPolicyError("确认原因必须与 DataRun 请求原因一致。")
        if self._confirmation_verifier is None:
            raise AgentToolPolicyError("宿主未配置写操作确认器，禁止创建 DataRun。")
        try:
            confirmed = self._confirmation_verifier(confirmation)
        except Exception:
            raise AgentToolPolicyError("宿主写操作确认器拒绝了 DataRun 请求。") from None
        if not confirmed:
            raise AgentToolPolicyError("宿主未确认本次 DataRun 请求。")
        return self._client.create_run(
            asset_key,
            request,
            idempotency_key=idempotency_key,
        )

    def get_data_run_status(self, run_id: str) -> RunStatus:
        return self._client.get_run(run_id)


__all__ = [
    "AGENT_LINEAGE_MAX_NODES",
    "AGENT_PREVIEW_MAX_FIELDS",
    "AGENT_PREVIEW_MAX_ROWS",
    "AGENT_PREVIEW_MAX_SCAN_BYTES",
    "RestrictedDataTools",
    "WriteConfirmation",
]
