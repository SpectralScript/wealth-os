from __future__ import annotations

from dataclasses import dataclass

from app.orders.broker import (
    BrokerAccountSnapshot,
    BrokerAdapter,
    BrokerAdapterError,
    BrokerCancelRequest,
    BrokerCancelResult,
    BrokerOrderRequest,
    BrokerOrderResult,
)


@dataclass(frozen=True)
class BrokerFaultPlan:
    operation: str
    phase: str
    remaining_failures: int = 1

    def __post_init__(self) -> None:
        if self.operation not in {"submit_order", "cancel_order", "get_account_snapshot"}:
            raise ValueError("故障注入操作无效。")
        if self.phase not in {"before", "after"}:
            raise ValueError("故障注入阶段必须是 before 或 after。")
        if self.remaining_failures < 1:
            raise ValueError("故障注入次数必须大于 0。")


class FaultInjectingBrokerAdapter:
    """仅供 test/staging 演练的确定性券商故障包装器。"""

    def __init__(
        self,
        adapter: BrokerAdapter,
        *,
        plan: BrokerFaultPlan,
    ) -> None:
        if adapter.environment == "production":
            raise ValueError("production 禁止启用券商故障注入器。")
        self._adapter = adapter
        self._operation = plan.operation
        self._phase = plan.phase
        self._remaining_failures = plan.remaining_failures
        self.broker_type = adapter.broker_type
        self.environment = adapter.environment

    def submit_order(self, request: BrokerOrderRequest) -> BrokerOrderResult:
        self._raise_if_planned("submit_order", "before")
        result = self._adapter.submit_order(request)
        self._raise_if_planned("submit_order", "after")
        return result

    def cancel_order(self, request: BrokerCancelRequest) -> BrokerCancelResult:
        self._raise_if_planned("cancel_order", "before")
        result = self._adapter.cancel_order(request)
        self._raise_if_planned("cancel_order", "after")
        return result

    def get_account_snapshot(self, account_id: str) -> BrokerAccountSnapshot:
        self._raise_if_planned("get_account_snapshot", "before")
        result = self._adapter.get_account_snapshot(account_id)
        self._raise_if_planned("get_account_snapshot", "after")
        return result

    def _raise_if_planned(self, operation: str, phase: str) -> None:
        if self._operation != operation or self._phase != phase or self._remaining_failures == 0:
            return
        self._remaining_failures -= 1
        raise BrokerAdapterError(f"故障注入：{operation} 在 {phase} 阶段失败。")
