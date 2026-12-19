"""按信号当日有效区间连接申万三级代码，当前成分与已移出成分均须读取。"""

from datetime import date

from wealth_quant.features.market_activity import IndustryMembership, industry_assignments

from app.domain.strategy_kernel import FeedError
from app.infrastructure.wealth_quant.sector_memberships import shenwan_catalog
from app.infrastructure.wealth_quant.series.market import CloseFeed


def levels(feed: CloseFeed, day: date) -> dict[str, dict[str, str]]:
    members: dict[str, set[IndustryMembership]] = {k: set() for k in ("l1", "l2", "l3")}
    for parent in shenwan_catalog(feed.source):
        for status in ("Y", "N"):
            rows = feed.rows("index_member_all", l1_code=parent, is_new=status)
            if len(rows) >= 2000 or (not rows and status == "Y"):
                raise FeedError(f"行业 {parent} 成分空缺或可能截断")
            for row in rows:
                if row["l1_code"] != parent or not row["ts_code"]:
                    raise FeedError("行业成分代码与请求不符")
                start = date.fromisoformat(row["in_date"])
                end = date.fromisoformat(row["out_date"]) if row["out_date"] else None
                if start > day or (end and end <= start):
                    continue
                for key, items in members.items():
                    group = row[key + "_code"]
                    if group:
                        items.add(IndustryMembership(row["ts_code"], group, start, end))
    return {k: dict(industry_assignments(day, list(v))) for k, v in members.items()}
