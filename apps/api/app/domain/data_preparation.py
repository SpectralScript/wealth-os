"""有限范围的数据准备规格；只约束宿主调用，不处理量化数据。"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, timedelta

from app.domain.risk_execution import canonical, content_hash

OPERATION = "data.prepare"
ITEM_CODE = "cn_a_daily_bars"


def freeze_preparation_input(
    *,
    source_id: str,
    source_revision: int,
    symbols: tuple[str, ...],
    start: date,
    end: date,
    shared: bool,
    execution_environment_id: str,
    plan_ids: Mapping[str, str] | None = None,
) -> str:
    if not re.fullmatch(r"[a-zA-Z0-9-]{1,36}", source_id):
        raise ValueError("来源身份无效。")
    if type(source_revision) is not int or source_revision < 1:
        raise ValueError("来源配置版本无效。")
    if (
        not 1 <= len(symbols) <= 2
        or len(set(symbols)) != len(symbols)
        or any(not re.fullmatch(r"\d{6}\.(SZ|SH|BJ)", s) for s in symbols)
    ):
        raise ValueError("请选择 1 至 2 个不同的 A 股证券代码，例如 000001.SZ。")
    if (
        type(start) is not date
        or type(end) is not date
        or not 0 < (end - start).days <= 31
        or (start.year, start.month)
        != ((end - timedelta(days=1)).year, (end - timedelta(days=1)).month)
        or end > date.today()
    ):
        raise ValueError("日期须为已结束、左闭右开的单月区间，且不超过 31 天。")
    if type(shared) is not bool:
        raise ValueError("共享选项必须为布尔值。")
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", execution_environment_id):
        raise ValueError("量化源码环境身份无效。")
    scope = {
        "source_id": source_id,
        "source_revision": source_revision,
        "connector_code": "tushare",
        "data_name": "daily_prices",
        "item_code": ITEM_CODE,
        "symbols": sorted(symbols),
        "start": start.isoformat(),
        "end": end.isoformat(),
        "mode": "cache_only",
        "history_mode": "current_restated",
        "execution_environment_id": execution_environment_id,
    }
    if plan_ids is not None:
        if (
            not {"daily_prices", "trading_calendar"} <= set(plan_ids)
            or set(plan_ids)
            - {"daily_prices", "trading_calendar", "adjustment_factors", "daily_indicators"}
            or any(not re.fullmatch(r"sha256:[0-9a-f]{64}", v) for v in plan_ids.values())
        ):
            raise ValueError("输入准备须明确日行情、交易日历及所选依赖的公共原始计划。")
        scope["plan_ids"] = dict(sorted(plan_ids.items()))
    return canonical({**scope, "workspace_key": content_hash(scope), "shared": shared})


@dataclass(frozen=True)
class DataPreparationSubmission:
    input_json: str
    environment_profile_id: str
    idempotency_key: str
    persist_result: bool = False

    def __post_init__(self) -> None:
        values = json.loads(self.input_json)
        expected = freeze_preparation_input(
            source_id=values["source_id"],
            source_revision=values["source_revision"],
            symbols=tuple(values["symbols"]),
            start=date.fromisoformat(values["start"]),
            end=date.fromisoformat(values["end"]),
            shared=values["shared"],
            execution_environment_id=values["execution_environment_id"],
            plan_ids=values.get("plan_ids"),
        )
        if expected != self.input_json or self.persist_result:
            raise ValueError("数据准备输入未按公共准备契约冻结。")
        if not re.fullmatch(r"sha256:[0-9a-f]{64}", self.environment_profile_id):
            raise ValueError("执行环境配置身份无效。")
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}", self.idempotency_key):
            raise ValueError("幂等键无效。")

    @property
    def operation(self) -> str:
        return OPERATION

    @property
    def request_hash(self) -> str:
        return content_hash(
            {
                "operation": OPERATION,
                "input": json.loads(self.input_json),
                "environment_profile_id": self.environment_profile_id,
            }
        )
