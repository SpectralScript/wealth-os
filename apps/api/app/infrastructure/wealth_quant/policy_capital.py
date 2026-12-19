"""将核验过的公开报告映射到 WealthQuant 研究输入。"""

from datetime import date, time
from functools import lru_cache

from wealth_quant.research.studies.policy_capital import assess_policy_capital
from wealth_quant.research.studies.policy_capital.catalog import BASKETS, ENTITIES
from wealth_quant.research.studies.policy_capital.market import at_china

from app.application.policy_capital_types import (
    PolicyCapitalBasket,
    PolicyCapitalCatalog,
    PolicyCapitalInput,
)


@lru_cache(maxsize=2)
def public_catalog(*, include_example: bool) -> PolicyCapitalCatalog:
    catalog = PolicyCapitalCatalog(
        entities=ENTITIES,
        baskets=tuple(
            PolicyCapitalBasket(index=index, style=style, symbols=symbols)
            for index, style, symbols in BASKETS
        ),
    )
    if not include_example:
        return catalog
    # 公告页只注明日期时，使用北京时间日末作为保守的可用时点。
    year_end, half_end = date(2025, 12, 31), date(2026, 6, 30)
    annual = at_china(date(2026, 3, 31), time(23, 59, 59))
    interim = at_china(date(2026, 8, 29), time(23, 59, 59))
    policy = at_china(date(2025, 4, 8), time(23, 59, 59))
    symbol = "510300.SH"
    packet = PolicyCapitalInput.model_validate(
        {
            "title": "510300 实名持仓与区间推算",
            "as_of": interim,
            "day": interim.date(),
            "mode": "after_close",
            "calendar": (),
            "sources": (
                {
                    "id": "510300-annual-2025",
                    "title": "华泰柏瑞沪深300ETF 2025 年年度报告",
                    "url": "https://www.sse.com.cn/disclosure/fund/announcement/c/new/2026-03-31/510300_20260331_W6CZ.pdf#page=75",
                    "kind": "fund_report",
                    "published_at": annual,
                    "available_at": annual,
                    "location": "第 75 页持有人结构，第 19 页期末单位净值",
                },
                {
                    "id": "510300-interim-2026",
                    "title": "华泰柏瑞沪深300ETF 2026 年中期报告",
                    "url": "https://static.howbuy.com/gkxx/ggfile/2026/2026-8/2026-08-29/5497945.pdf#page=60",
                    "kind": "fund_report",
                    "published_at": interim,
                    "available_at": interim,
                    "location": "第 60 页，机构投资者结构与份额折算",
                },
                {
                    "id": "pbc-20250408",
                    "title": "人民银行就支持中央汇金公司稳定资本市场答记者问",
                    "url": "https://jrj.sh.gov.cn/ZXYW178/20250408/09ee0448fe0345b58b0284ea89866013.html",
                    "kind": "regulator",
                    "published_at": policy,
                    "available_at": policy,
                },
            ),
            "funds": (
                {
                    "symbol": symbol,
                    "name": "沪深300ETF 华泰柏瑞",
                    "index": "沪深300",
                    "style": "large",
                    "effective_on": year_end,
                },
            ),
            "holdings": tuple(
                {
                    "symbol": symbol,
                    "holder": holder,
                    "report_on": year_end,
                    "known_at": annual,
                    "source_id": "510300-annual-2025",
                    "scope": "listed_etf",
                    "purpose": "unknown",
                    "units": units,
                    "total_units": "88829587690",
                    "price": "4.7536",
                    "valuation_basis": "nav",
                }
                for holder, units in (
                    ("中央汇金资产管理有限责任公司", "37858474974"),
                    ("中央汇金投资有限责任公司", "35654598859"),
                    ("北京诚旸投资有限公司－诚旸灵活配置私募证券投资基金", "179399890"),
                )
            ),
            "caps": (
                {
                    "symbol": symbol,
                    "earlier_on": year_end,
                    "report_on": half_end,
                    "known_at": interim,
                    "source_id": "510300-interim-2026",
                    "entity_ids": ("huijin", "huijin_am"),
                    "institutional_units": "11660211416",
                    "total_units": "18914887690",
                    "excludes_link_fund": True,
                    "includes_all_target_accounts": True,
                    "same_share_basis": True,
                },
            ),
            "events": (
                {
                    "id": "pbc-20250408-support",
                    "title": "人民银行表态支持中央汇金增持股票市场指数基金",
                    "occurred_at": policy,
                    "known_at": policy,
                    "source_id": "pbc-20250408",
                    "kind": "support_policy",
                    "entity_id": "huijin",
                },
            ),
        }
    )
    return catalog.model_copy(
        update={
            "example": packet,
            "example_report": assess_policy_capital(packet.study_packet()),
        }
    )
