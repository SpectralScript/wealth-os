"""有限范围的数据准备规格；只约束宿主调用，不处理量化数据。"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date

from app.domain.factor_observation_scope import ObservationProfile, validate_observation_scope
from app.domain.risk_execution import canonical, content_hash

OPERATION = "data.prepare"
ITEM_CODE = "cn_a_daily_bars"
PREPARATION_PLAN_ASSETS = frozenset(
    {"daily_prices", "trading_calendar", "adjustment_factors", "daily_indicators"}
)
PREPARATION_FIXED_ASSETS = frozenset(
    {
        "fundamental_metrics",
        "securities",
        "industry_memberships",
        "financial_income_amounts",
        "financial_balance_amounts",
        "financial_cashflow_amounts",
    }
)
PREPARATION_ASSETS = PREPARATION_PLAN_ASSETS | PREPARATION_FIXED_ASSETS
MAX_PREPARATION_DAYS = 124
# 124 天最多跨六个自然月，每月最多两只证券。
MAX_PREPARATION_SLICES = 12
MAX_PREPARED_PRICE_ROWS = 2 * MAX_PREPARATION_DAYS
MAX_PREPARED_PARTITIONS = 4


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
    fixed_versions: Mapping[str, str] | None = None,
    observation_profile: ObservationProfile | None = None,
    fixed_dataset_id: str | None = None,
) -> str:
    if not re.fullmatch(r"[a-zA-Z0-9-]{1,36}", source_id):
        raise ValueError("来源身份无效。")
    if type(source_revision) is not int or source_revision < 1:
        raise ValueError("来源配置版本无效。")
    validate_observation_scope(symbols, start, end, observation_profile, allow_beijing=True)
    if observation_profile is not None and plan_ids is None:
        raise ValueError("扩展观测范围须绑定日线、日历和所选指标的固定准备组。")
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
    if observation_profile is not None:
        scope["observation_profile"] = observation_profile
    if fixed_dataset_id is not None:
        if observation_profile is None or not re.fullmatch(
            r"sha256:[0-9a-f]{64}", fixed_dataset_id
        ):
            raise ValueError("固定 Dataset 导入须指定扩展观测范围及精确编号。")
        scope["fixed_dataset_id"] = fixed_dataset_id
    if plan_ids is not None:
        if (
            not {"daily_prices", "trading_calendar"} <= set(plan_ids)
            or set(plan_ids) - PREPARATION_PLAN_ASSETS
            or any(not re.fullmatch(r"sha256:[0-9a-f]{64}", v) for v in plan_ids.values())
        ):
            raise ValueError("输入准备须明确日行情、交易日历及所选依赖的公共原始计划。")
        scope["plan_ids"] = dict(sorted(plan_ids.items()))
    if fixed_versions:
        if (
            plan_ids is None
            or set(fixed_versions) - PREPARATION_FIXED_ASSETS
            or observation_profile is None
            and set(fixed_versions) - {"fundamental_metrics"}
            or any(not re.fullmatch(r"sha256:[0-9a-f]{64}", v) for v in fixed_versions.values())
        ):
            raise ValueError("报告期依赖须随准备组指定经过核验的标准版本编号。")
        scope["fixed_versions"] = dict(sorted(fixed_versions.items()))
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
            fixed_versions=values.get("fixed_versions"),
            observation_profile=values.get("observation_profile"),
            fixed_dataset_id=values.get("fixed_dataset_id"),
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
