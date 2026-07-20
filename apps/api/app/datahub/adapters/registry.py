from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from app.datahub.adapters.ashare_core import (
    normalize_akshare_adj_factors,
    normalize_akshare_daily_bars,
    normalize_akshare_instruments,
    normalize_akshare_trade_calendar,
    normalize_tushare_adj_factors,
    normalize_tushare_daily_bars,
    normalize_tushare_instruments,
    normalize_tushare_trade_calendar,
)
from app.datahub.adapters.stock_research_batch1 import (
    normalize_akshare_fundamental_indicators,
    normalize_akshare_index_daily_bars,
    normalize_tushare_daily_indicators,
    normalize_tushare_etf_tracking_index,
    normalize_tushare_financial_statement,
    normalize_tushare_fundamental_indicators,
    normalize_tushare_index_daily_bars,
    normalize_tushare_index_weights,
    normalize_tushare_sw_industry_membership,
)
from app.datahub.adapters.stock_research_generic import (
    normalize_akshare_block_trades,
    normalize_akshare_dragon_tiger,
    normalize_akshare_macro_indicators,
    normalize_akshare_market_sentiment,
    normalize_akshare_money_flow,
    normalize_akshare_stock_announcements,
    normalize_akshare_stock_news,
    normalize_tushare_block_trades,
    normalize_tushare_dragon_tiger,
    normalize_tushare_macro_indicators,
    normalize_tushare_money_flow,
    normalize_tushare_stock_announcements,
    normalize_tushare_stock_news,
)

AdapterNormalizer = Callable[..., Sequence[object]]


@dataclass(frozen=True)
class DataItemAdapterSpec:
    data_item_code: str
    target_table: str
    provider_apis: dict[str, str]
    transform_version: str
    normalized_record: str
    primary_key: tuple[str, ...]
    notes: str
    normalizers: dict[str, AdapterNormalizer]

    def normalize(
        self,
        *,
        provider_code: str,
        rows: list[dict[str, object]],
        provider_api: str | None = None,
    ) -> Sequence[object]:
        normalizer = self.normalizers.get(provider_code)
        if normalizer is None:
            raise ValueError(f"数据项 {self.data_item_code} 不支持数据源 {provider_code}。")
        if provider_api is not None:
            return normalizer(rows, provider_api=provider_api)
        return normalizer(rows)


STOCK_RESEARCH_ADAPTER_REGISTRY: dict[str, DataItemAdapterSpec] = {
    "cn_a_instruments": DataItemAdapterSpec(
        data_item_code="cn_a_instruments",
        target_table="instruments",
        provider_apis={
            "tushare": "stock_basic",
            "akshare": "stock_info_a_code_name",
        },
        transform_version="cn_a_instruments.v1",
        normalized_record="NormalizedInstrument",
        primary_key=("market", "symbol"),
        notes="证券主数据适配为内部 Instrument。",
        normalizers={
            "tushare": normalize_tushare_instruments,
            "akshare": normalize_akshare_instruments,
        },
    ),
    "cn_a_trade_calendar": DataItemAdapterSpec(
        data_item_code="cn_a_trade_calendar",
        target_table="market_calendars",
        provider_apis={
            "tushare": "trade_cal",
            "akshare": "tool_trade_date_hist_sina",
        },
        transform_version="cn_a_trade_calendar.v1",
        normalized_record="NormalizedTradeCalendar",
        primary_key=("market", "trade_date"),
        notes="交易日历适配为内部 MarketCalendar。",
        normalizers={
            "tushare": normalize_tushare_trade_calendar,
            "akshare": normalize_akshare_trade_calendar,
        },
    ),
    "cn_a_daily_bars": DataItemAdapterSpec(
        data_item_code="cn_a_daily_bars",
        target_table="daily_bars",
        provider_apis={
            "tushare": "daily",
            "akshare": "stock_zh_a_hist",
        },
        transform_version="cn_a_daily_bars.v1",
        normalized_record="NormalizedDailyBar",
        primary_key=("market", "symbol", "trade_date"),
        notes="日线行情适配为内部 DailyBarRecord。",
        normalizers={
            "tushare": normalize_tushare_daily_bars,
            "akshare": normalize_akshare_daily_bars,
        },
    ),
    "cn_a_adj_factors": DataItemAdapterSpec(
        data_item_code="cn_a_adj_factors",
        target_table="adjustment_factors",
        provider_apis={
            "tushare": "adj_factor",
            "akshare": "stock_zh_a_daily",
        },
        transform_version="cn_a_adj_factors.v1",
        normalized_record="NormalizedAdjustmentFactor",
        primary_key=("market", "symbol", "trade_date"),
        notes="复权因子适配为内部 AdjustmentFactorRecord。",
        normalizers={
            "tushare": normalize_tushare_adj_factors,
            "akshare": normalize_akshare_adj_factors,
        },
    ),
    "cn_a_finance_basic": DataItemAdapterSpec(
        data_item_code="cn_a_finance_basic",
        target_table="data_item_records",
        provider_apis={
            "tushare": "fina_indicator",
            "akshare": "stock_financial_analysis_indicator",
        },
        transform_version="cn_a_finance_basic.point-in-time-v2",
        normalized_record="NormalizedDataItemRow",
        primary_key=("market", "symbol", "period_end"),
        notes=(
            "基础财务指标按公告时点保存为不可变通用数据项记录；"
            "FinanceBasicRecord 仅保留为兼容读模型。"
        ),
        normalizers={
            "tushare": normalize_tushare_fundamental_indicators,
            "akshare": normalize_akshare_fundamental_indicators,
        },
    ),
    "cn_a_daily_indicators": DataItemAdapterSpec(
        data_item_code="cn_a_daily_indicators",
        target_table="data_item_records",
        provider_apis={
            "tushare": "daily_basic",
        },
        transform_version="cn_a_daily_indicators.v1",
        normalized_record="NormalizedDataItemRow",
        primary_key=("instrument_code", "trade_date"),
        notes="每日估值、换手率、市值等指标适配为通用数据项记录。",
        normalizers={
            "tushare": normalize_tushare_daily_indicators,
        },
    ),
    "cn_a_financial_statements": DataItemAdapterSpec(
        data_item_code="cn_a_financial_statements",
        target_table="data_item_records",
        provider_apis={
            "tushare": "income/balancesheet/cashflow",
        },
        transform_version="cn_a_financial_statements.v1",
        normalized_record="NormalizedDataItemRow",
        primary_key=("instrument_code", "period_end", "statement_type"),
        notes="利润表、资产负债表、现金流量表适配为通用数据项记录。",
        normalizers={
            "tushare": normalize_tushare_financial_statement,
        },
    ),
    "cn_index_daily_bars": DataItemAdapterSpec(
        data_item_code="cn_index_daily_bars",
        target_table="data_item_records",
        provider_apis={
            "tushare": "index_daily",
            "akshare": "index_zh_a_hist",
        },
        transform_version="cn_index_daily_bars.v1",
        normalized_record="NormalizedDataItemRow",
        primary_key=("index_code", "trade_date"),
        notes="指数日线行情适配为通用数据项记录。",
        normalizers={
            "tushare": normalize_tushare_index_daily_bars,
            "akshare": normalize_akshare_index_daily_bars,
        },
    ),
    "cn_index_weights": DataItemAdapterSpec(
        data_item_code="cn_index_weights",
        target_table="data_item_records",
        provider_apis={
            "tushare": "index_weight",
        },
        transform_version="cn_index_weights.v1",
        normalized_record="NormalizedDataItemRow",
        primary_key=("index_code", "instrument_code", "trade_date"),
        notes="指数成分权重适配为通用数据项记录。",
        normalizers={
            "tushare": normalize_tushare_index_weights,
        },
    ),
    "cn_etf_tracking_index": DataItemAdapterSpec(
        data_item_code="cn_etf_tracking_index",
        target_table="data_item_records",
        provider_apis={
            "tushare": "fund_basic",
        },
        transform_version="cn_etf_tracking_index.v1",
        normalized_record="NormalizedDataItemRow",
        primary_key=("instrument_code",),
        notes=("ETF 与稳定跟踪指数代码适配为通用数据项记录；不根据自由文本业绩基准猜测指数。"),
        normalizers={
            "tushare": normalize_tushare_etf_tracking_index,
        },
    ),
    "cn_sw_industry_membership": DataItemAdapterSpec(
        data_item_code="cn_sw_industry_membership",
        target_table="data_item_records",
        provider_apis={
            "tushare": "index_member",
        },
        transform_version="cn_sw_industry_membership.v1",
        normalized_record="NormalizedDataItemRow",
        primary_key=("instrument_code", "in_date"),
        notes="申万一至三级行业成员关系适配为 point-in-time 通用数据项记录。",
        normalizers={
            "tushare": normalize_tushare_sw_industry_membership,
        },
    ),
    "cn_macro_indicators": DataItemAdapterSpec(
        data_item_code="cn_macro_indicators",
        target_table="data_item_records",
        provider_apis={
            "tushare": "cn_pmi/cn_cpi/cn_ppi/cn_m/sf_month/cn_gdp",
            "akshare": (
                "macro_china_pmi/macro_china_cpi/macro_china_ppi/"
                "macro_china_money_supply/macro_china_lpr/macro_china_gdp/"
                "macro_china_shrzgm"
            ),
        },
        transform_version="cn_macro_indicators.v1",
        normalized_record="NormalizedDataItemRow",
        primary_key=("indicator_code", "period"),
        notes="PMI、CPI、PPI、货币、社融、LPR、GDP 等宏观指标适配为通用数据项记录。",
        normalizers={
            "tushare": normalize_tushare_macro_indicators,
            "akshare": normalize_akshare_macro_indicators,
        },
    ),
    "cn_stock_news": DataItemAdapterSpec(
        data_item_code="cn_stock_news",
        target_table="data_item_records",
        provider_apis={
            "tushare": "news",
            "akshare": "stock_news_em",
        },
        transform_version="cn_stock_news.v1",
        normalized_record="NormalizedDataItemRow",
        primary_key=("document_id",),
        notes="个股新闻和财经新闻适配为通用文档数据项记录。",
        normalizers={
            "tushare": normalize_tushare_stock_news,
            "akshare": normalize_akshare_stock_news,
        },
    ),
    "cn_stock_announcements": DataItemAdapterSpec(
        data_item_code="cn_stock_announcements",
        target_table="data_item_records",
        provider_apis={
            "tushare": "anns",
            "akshare": "stock_notice_report",
        },
        transform_version="cn_stock_announcements.v1",
        normalized_record="NormalizedDataItemRow",
        primary_key=("document_id",),
        notes="上市公司公告适配为通用文档数据项记录。",
        normalizers={
            "tushare": normalize_tushare_stock_announcements,
            "akshare": normalize_akshare_stock_announcements,
        },
    ),
    "cn_a_money_flow": DataItemAdapterSpec(
        data_item_code="cn_a_money_flow",
        target_table="data_item_records",
        provider_apis={
            "tushare": "moneyflow/moneyflow_hsgt/hsgt_top10",
            "akshare": (
                "stock_fund_flow_individual/stock_individual_fund_flow_rank/"
                "stock_hsgt_fund_flow_summary_em"
            ),
        },
        transform_version="cn_a_money_flow.v1",
        normalized_record="NormalizedDataItemRow",
        primary_key=("flow_scope", "instrument_code", "trade_date"),
        notes="个股资金流和沪深港通资金流适配为通用数据项记录。",
        normalizers={
            "tushare": normalize_tushare_money_flow,
            "akshare": normalize_akshare_money_flow,
        },
    ),
    "cn_a_dragon_tiger": DataItemAdapterSpec(
        data_item_code="cn_a_dragon_tiger",
        target_table="data_item_records",
        provider_apis={
            "tushare": "top_list/top_inst",
            "akshare": "stock_lhb_detail_daily",
        },
        transform_version="cn_a_dragon_tiger.v1",
        normalized_record="NormalizedDataItemRow",
        primary_key=("instrument_code", "trade_date", "event_id"),
        notes="龙虎榜明细和机构席位适配为通用事件数据项记录。",
        normalizers={
            "tushare": normalize_tushare_dragon_tiger,
            "akshare": normalize_akshare_dragon_tiger,
        },
    ),
    "cn_a_block_trades": DataItemAdapterSpec(
        data_item_code="cn_a_block_trades",
        target_table="data_item_records",
        provider_apis={
            "tushare": "block_trade",
            "akshare": "stock_dzjy_mrmx",
        },
        transform_version="cn_a_block_trades.v1",
        normalized_record="NormalizedDataItemRow",
        primary_key=("instrument_code", "trade_date", "event_id"),
        notes="大宗交易明细适配为通用事件数据项记录。",
        normalizers={
            "tushare": normalize_tushare_block_trades,
            "akshare": normalize_akshare_block_trades,
        },
    ),
    "cn_market_sentiment": DataItemAdapterSpec(
        data_item_code="cn_market_sentiment",
        target_table="data_item_records",
        provider_apis={
            "akshare": "stock_news_em",
        },
        transform_version="cn_market_sentiment.v1",
        normalized_record="NormalizedDataItemRow",
        primary_key=("indicator_code", "period"),
        notes="将公开新闻流聚合为市场新闻热度代理指标，适配为通用数据项记录。",
        normalizers={
            "akshare": normalize_akshare_market_sentiment,
        },
    ),
}
