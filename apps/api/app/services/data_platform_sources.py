"""WealthQuant 外部数据来源的只读平台投影。

来源选择策略属于 WealthQuant。WealthOS 只暴露当前量化权威的兼容性投影，
不再从旧 SourceSelectionPolicy ORM 复制一份来源优先级。
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.application.quant_gateway import QuantGatewayError
from app.infrastructure.wealth_quant.dependencies import get_quant_gateway


@dataclass(frozen=True)
class SelectedDataSource:
    source_id: str
    source_key: str
    name: str
    priority: int
    role: str
    config: dict[str, object]


def list_selected_sources(
    db: Session,
    *,
    asset_key: str,
) -> list[SelectedDataSource]:
    del db
    try:
        report = get_quant_gateway().compatibility()
    except QuantGatewayError:
        raise
    if not report.compatible:
        raise QuantGatewayError("WealthQuant 与 WealthOS 不兼容，无法解析数据来源。")
    return [
        SelectedDataSource(
            source_id="wealth_quant",
            source_key="wealth_quant",
            name="WealthQuant",
            priority=1,
            role="authority",
            config={
                "asset_key": asset_key,
                "package_version": report.package_version,
                "public_api_version": report.public_api_version,
            },
        )
    ]
