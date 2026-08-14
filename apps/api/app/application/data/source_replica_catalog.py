"""被 L2 引用的来源 API 的正式 L1 行身份契约。"""

from __future__ import annotations

from dataclasses import dataclass
from types import MappingProxyType

from app.application.data.standard_data_catalog import StandardDataCatalog


@dataclass(frozen=True, slots=True)
class SourceReplicaApiContract:
    connector_code: str
    api_name: str
    primary_key: tuple[str, ...]
    description: str

    @property
    def asset_key(self) -> str:
        return f"l1_{self.connector_code}_{self.api_name}"


def _contract(
    connector_code: str,
    api_name: str,
    *primary_key: str,
) -> SourceReplicaApiContract:
    return SourceReplicaApiContract(
        connector_code=connector_code,
        api_name=api_name,
        primary_key=tuple(primary_key),
        description="来源 API 解析后 L1 来源副本行的业务唯一键。",
    )


_CONTRACTS = (
    _contract("tushare", "stock_basic", "ts_code"),
    _contract("tushare", "trade_cal", "exchange", "cal_date"),
    _contract("tushare", "daily", "ts_code", "trade_date"),
    _contract("tushare", "daily_basic", "ts_code", "trade_date"),
    _contract("tushare", "namechange", "ts_code", "start_date", "name"),
    _contract("tushare", "suspend_d", "ts_code", "trade_date", "suspend_type"),
    _contract("tushare", "stk_limit", "ts_code", "trade_date"),
    _contract("tushare", "moneyflow", "ts_code", "trade_date"),
    _contract("tushare", "margin_detail", "trade_date", "ts_code"),
    _contract("tushare", "share_float", "ts_code", "float_date", "ann_date"),
    _contract("tushare", "forecast", "ts_code", "end_date", "ann_date", "type"),
    _contract("tushare", "express", "ts_code", "end_date", "ann_date"),
    _contract("tushare", "anns_d", "ann_date", "ts_code", "title", "url"),
    _contract("tushare", "adj_factor", "ts_code", "trade_date"),
    _contract("tushare", "fina_indicator", "ts_code", "end_date", "ann_date"),
    _contract("tushare", "income", "ts_code", "end_date", "ann_date"),
    _contract("tushare", "balancesheet", "ts_code", "end_date", "ann_date", "report_type"),
    _contract("tushare", "cashflow", "ts_code", "end_date", "ann_date", "report_type"),
    _contract("tushare", "dividend", "ts_code", "end_date", "ann_date", "div_proc"),
    _contract("tushare", "index_basic", "ts_code"),
    _contract("tushare", "index_daily", "ts_code", "trade_date"),
    _contract("tushare", "index_weight", "index_code", "trade_date", "con_code"),
    _contract("tushare", "index_classify", "index_code"),
    _contract("tushare", "index_member_all", "l3_code", "ts_code", "in_date"),
    _contract("tushare", "fund_basic", "ts_code"),
    _contract("tushare", "fund_daily", "ts_code", "trade_date"),
    _contract("tushare", "fund_nav", "ts_code", "nav_date", "ann_date"),
    _contract("tushare", "fund_adj", "ts_code", "trade_date"),
    _contract("tushare", "cn_gdp", "quarter"),
    _contract("tushare", "cn_cpi", "month"),
    _contract("tushare", "cn_pmi", "month"),
    _contract("tushare", "shibor", "date"),
    _contract("tushare", "shibor_lpr", "date"),
    _contract(
        "tushare",
        "rate_interbank",
        "报告日",
        "__request_market",
        "__request_symbol",
        "__request_indicator",
    ),
    _contract("akshare", "stock_zh_a_hist", "__request_symbol", "日期"),
    _contract("akshare", "macro_china_gdp", "季度"),
    _contract("akshare", "macro_china_cpi", "月份"),
    _contract("akshare", "macro_china_pmi", "月份"),
)

SOURCE_REPLICA_API_CONTRACTS = MappingProxyType(
    {(item.connector_code, item.api_name): item for item in _CONTRACTS}
)


def source_replica_api_contract(
    connector_code: str,
    api_name: str,
) -> SourceReplicaApiContract:
    try:
        return SOURCE_REPLICA_API_CONTRACTS[(connector_code, api_name)]
    except KeyError:
        raise KeyError(f"未注册 L1 来源行身份：{connector_code}.{api_name}。") from None


def validate_referenced_source_replica_contracts() -> None:
    referenced = {
        (source.connector_code, source.api_name)
        for item in StandardDataCatalog().list_items()
        if item.update_policy.storage_mode == "persisted"
        for source in item.sources
    }
    missing = sorted(referenced - set(SOURCE_REPLICA_API_CONTRACTS))
    if missing:
        rendered = "、".join(f"{connector}.{api}" for connector, api in missing)
        raise ValueError(f"以下被 L2 引用的来源 API 缺少 L1 行身份契约：{rendered}。")


validate_referenced_source_replica_contracts()


__all__ = (
    "SOURCE_REPLICA_API_CONTRACTS",
    "SourceReplicaApiContract",
    "source_replica_api_contract",
    "validate_referenced_source_replica_contracts",
)
