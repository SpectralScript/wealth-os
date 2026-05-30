from __future__ import annotations

import hashlib
import json
from collections.abc import Sequence
from dataclasses import dataclass

from app.datahub.adapters.generic import NormalizedDataItemRow
from app.datahub.adapters.stock_research_batch1 import without_keys
from app.datahub.providers.common import normalize_cn_a_symbol, parse_compact_date


@dataclass
class MarketSentimentBucket:
    article_count: int
    instruments: set[str]
    sources: set[str]


def normalize_tushare_macro_indicators(
    rows: list[dict[str, object]],
    *,
    provider_api: str | None = None,
) -> Sequence[NormalizedDataItemRow]:
    return normalize_macro_indicators(rows, provider_code="tushare", provider_api=provider_api)


def normalize_akshare_macro_indicators(
    rows: list[dict[str, object]],
    *,
    provider_api: str | None = None,
) -> Sequence[NormalizedDataItemRow]:
    return normalize_macro_indicators(rows, provider_code="akshare", provider_api=provider_api)


def normalize_tushare_stock_news(
    rows: list[dict[str, object]],
    *,
    provider_api: str | None = None,
) -> Sequence[NormalizedDataItemRow]:
    return normalize_document_rows(
        rows,
        data_item_code="cn_stock_news",
        provider_code="tushare",
        provider_api=provider_api,
    )


def normalize_akshare_stock_news(
    rows: list[dict[str, object]],
    *,
    provider_api: str | None = None,
) -> Sequence[NormalizedDataItemRow]:
    return normalize_document_rows(
        rows,
        data_item_code="cn_stock_news",
        provider_code="akshare",
        provider_api=provider_api,
    )


def normalize_tushare_stock_announcements(
    rows: list[dict[str, object]],
    *,
    provider_api: str | None = None,
) -> Sequence[NormalizedDataItemRow]:
    return normalize_document_rows(
        rows,
        data_item_code="cn_stock_announcements",
        provider_code="tushare",
        provider_api=provider_api,
    )


def normalize_akshare_stock_announcements(
    rows: list[dict[str, object]],
    *,
    provider_api: str | None = None,
) -> Sequence[NormalizedDataItemRow]:
    return normalize_document_rows(
        rows,
        data_item_code="cn_stock_announcements",
        provider_code="akshare",
        provider_api=provider_api,
    )


def normalize_akshare_market_sentiment(
    rows: list[dict[str, object]],
    *,
    provider_api: str | None = None,
) -> Sequence[NormalizedDataItemRow]:
    api_name = provider_api or "unknown"
    grouped: dict[str, MarketSentimentBucket] = {}
    for row in rows:
        publish_date = normalize_publish_time(
            first_text(row, ("publish_time", "datetime", "发布时间", "ann_date", "公告日期"))
        )
        period = publish_date[:10] if publish_date else None
        if not period:
            continue
        bucket = grouped.setdefault(
            period,
            MarketSentimentBucket(article_count=0, instruments=set(), sources=set()),
        )
        bucket.article_count += 1
        instrument_code = extract_instrument_code(row)
        if instrument_code is not None:
            bucket.instruments.add(instrument_code)
        source = first_text(row, ("source", "文章来源", "来源"))
        if source is not None:
            bucket.sources.add(source)

    records: list[NormalizedDataItemRow] = []
    for period in sorted(grouped):
        bucket = grouped[period]
        records.append(
            NormalizedDataItemRow(
                data_item_code="cn_market_sentiment",
                provider_code="akshare",
                key={
                    "indicator_code": "stock_news_heat",
                    "period": period,
                },
                values={
                    "article_count": bucket.article_count,
                    "related_instrument_count": len(bucket.instruments),
                    "source_count": len(bucket.sources),
                },
                lineage={
                    "provider": "akshare",
                    "dataset": "cn_market_sentiment",
                    "provider_api": api_name,
                    "method": "news_count_proxy",
                },
            )
        )
    return records


def normalize_tushare_money_flow(
    rows: list[dict[str, object]],
    *,
    provider_api: str | None = None,
) -> Sequence[NormalizedDataItemRow]:
    return normalize_flow_rows(
        rows,
        data_item_code="cn_a_money_flow",
        provider_code="tushare",
        provider_api=provider_api,
    )


def normalize_akshare_money_flow(
    rows: list[dict[str, object]],
    *,
    provider_api: str | None = None,
) -> Sequence[NormalizedDataItemRow]:
    return normalize_flow_rows(
        rows,
        data_item_code="cn_a_money_flow",
        provider_code="akshare",
        provider_api=provider_api,
    )


def normalize_tushare_dragon_tiger(
    rows: list[dict[str, object]],
    *,
    provider_api: str | None = None,
) -> Sequence[NormalizedDataItemRow]:
    return normalize_event_rows(
        rows,
        data_item_code="cn_a_dragon_tiger",
        provider_code="tushare",
        provider_api=provider_api,
    )


def normalize_akshare_dragon_tiger(
    rows: list[dict[str, object]],
    *,
    provider_api: str | None = None,
) -> Sequence[NormalizedDataItemRow]:
    return normalize_event_rows(
        rows,
        data_item_code="cn_a_dragon_tiger",
        provider_code="akshare",
        provider_api=provider_api,
    )


def normalize_tushare_block_trades(
    rows: list[dict[str, object]],
    *,
    provider_api: str | None = None,
) -> Sequence[NormalizedDataItemRow]:
    return normalize_event_rows(
        rows,
        data_item_code="cn_a_block_trades",
        provider_code="tushare",
        provider_api=provider_api,
    )


def normalize_akshare_block_trades(
    rows: list[dict[str, object]],
    *,
    provider_api: str | None = None,
) -> Sequence[NormalizedDataItemRow]:
    return normalize_event_rows(
        rows,
        data_item_code="cn_a_block_trades",
        provider_code="akshare",
        provider_api=provider_api,
    )


def normalize_macro_indicators(
    rows: list[dict[str, object]],
    *,
    provider_code: str,
    provider_api: str | None,
) -> Sequence[NormalizedDataItemRow]:
    indicator_code = provider_api or "unknown"
    records: list[NormalizedDataItemRow] = []
    for row in rows:
        period = extract_period(row)
        if period is None:
            continue
        records.append(
            NormalizedDataItemRow(
                data_item_code="cn_macro_indicators",
                provider_code=provider_code,
                key={
                    "indicator_code": indicator_code,
                    "period": period,
                },
                values=without_keys(
                    row,
                    {
                        "month",
                        "quarter",
                        "period",
                        "date",
                        "stat_date",
                        "月份",
                        "季度",
                        "日期",
                    },
                ),
                lineage={
                    "provider": provider_code,
                    "dataset": "cn_macro_indicators",
                    "provider_api": indicator_code,
                },
            )
        )
    return records


def normalize_document_rows(
    rows: list[dict[str, object]],
    *,
    data_item_code: str,
    provider_code: str,
    provider_api: str | None,
) -> Sequence[NormalizedDataItemRow]:
    api_name = provider_api or "unknown"
    records: list[NormalizedDataItemRow] = []
    for row in rows:
        title = first_text(row, ("title", "新闻标题", "标题", "ann_title"))
        url = first_text(row, ("url", "新闻链接", "链接", "URL"))
        publish_time = normalize_publish_time(
            first_text(row, ("publish_time", "datetime", "发布时间", "ann_date", "公告日期"))
        )
        instrument_code = extract_instrument_code(row)
        document_id = stable_document_id(
            {
                "provider": provider_code,
                "api": api_name,
                "title": title,
                "url": url,
                "publish_time": publish_time,
                "instrument_code": instrument_code,
            }
        )
        values = dict(row)
        values.update(
            {
                "title": title,
                "publish_time": publish_time,
                "url": url,
            }
        )
        if instrument_code is not None:
            values["instrument_code"] = instrument_code
        content = first_text(row, ("content", "新闻内容", "内容"))
        if content is not None:
            values["content"] = content
        source = first_text(row, ("source", "文章来源", "来源"))
        if source is not None:
            values["source"] = source
        records.append(
            NormalizedDataItemRow(
                data_item_code=data_item_code,
                provider_code=provider_code,
                key={"document_id": document_id},
                values=values,
                lineage={
                    "provider": provider_code,
                    "dataset": data_item_code,
                    "provider_api": api_name,
                },
            )
        )
    return records


def normalize_flow_rows(
    rows: list[dict[str, object]],
    *,
    data_item_code: str,
    provider_code: str,
    provider_api: str | None,
) -> Sequence[NormalizedDataItemRow]:
    api_name = provider_api or "unknown"
    records: list[NormalizedDataItemRow] = []
    for row in rows:
        trade_date = extract_trade_date(row)
        if trade_date is None:
            continue
        instrument_code = extract_instrument_code(row)
        flow_scope = "hsgt" if "hsgt" in api_name else "stock"
        key: dict[str, object] = {
            "flow_scope": flow_scope,
            "trade_date": trade_date,
        }
        if instrument_code is not None:
            key["instrument_code"] = instrument_code
        records.append(
            NormalizedDataItemRow(
                data_item_code=data_item_code,
                provider_code=provider_code,
                key=key,
                values=without_keys(
                    row,
                    {"ts_code", "symbol", "股票代码", "代码", "trade_date", "日期"},
                ),
                lineage={
                    "provider": provider_code,
                    "dataset": data_item_code,
                    "provider_api": api_name,
                },
            )
        )
    return records


def normalize_event_rows(
    rows: list[dict[str, object]],
    *,
    data_item_code: str,
    provider_code: str,
    provider_api: str | None,
) -> Sequence[NormalizedDataItemRow]:
    api_name = provider_api or "unknown"
    records: list[NormalizedDataItemRow] = []
    for index, row in enumerate(rows):
        trade_date = extract_trade_date(row)
        instrument_code = extract_instrument_code(row)
        if trade_date is None or instrument_code is None:
            continue
        records.append(
            NormalizedDataItemRow(
                data_item_code=data_item_code,
                provider_code=provider_code,
                key={
                    "instrument_code": instrument_code,
                    "trade_date": trade_date,
                    "event_id": (
                        f"{provider_code}:{api_name}:{instrument_code}:"
                        f"{trade_date}:{index}"
                    ),
                },
                values=without_keys(
                    row,
                    {"ts_code", "symbol", "股票代码", "代码", "trade_date", "日期"},
                ),
                lineage={
                    "provider": provider_code,
                    "dataset": data_item_code,
                    "provider_api": api_name,
                },
            )
        )
    return records


def extract_period(row: dict[str, object]) -> str | None:
    raw = first_text(
        row,
        ("month", "quarter", "period", "date", "stat_date", "月份", "季度", "日期"),
    )
    if raw is None:
        return None
    text = raw.strip()
    if not text:
        return None
    if len(text) == 6 and text.isdigit():
        return f"{text[:4]}-{text[4:6]}"
    if len(text) == 8 and text.isdigit():
        parsed = parse_compact_date(text)
        return parsed.isoformat() if parsed is not None else None
    return text


def extract_trade_date(row: dict[str, object]) -> str | None:
    raw = first_text(row, ("trade_date", "date", "日期", "交易日期"))
    if raw is None:
        return None
    parsed = parse_compact_date(raw)
    return parsed.isoformat() if parsed is not None else raw


def normalize_publish_time(value: str | None) -> str | None:
    if value is None:
        return None
    text = value.strip()
    if len(text) == 8 and text.isdigit():
        parsed = parse_compact_date(text)
        return parsed.isoformat() if parsed is not None else text
    return text


def extract_instrument_code(row: dict[str, object]) -> str | None:
    raw = first_text(row, ("ts_code", "symbol", "股票代码", "代码", "关键词", "证券代码"))
    if raw is None:
        return None
    symbol = raw.strip()
    if not symbol:
        return None
    if len(symbol) == 6 and symbol.isdigit():
        return normalize_cn_a_symbol(symbol)
    if "." in symbol:
        return normalize_cn_a_symbol(symbol)
    return symbol


def first_text(row: dict[str, object], keys: tuple[str, ...]) -> str | None:
    for key in keys:
        value = row.get(key)
        if value is None:
            continue
        text = str(value).strip()
        if text:
            return text
    return None


def stable_document_id(payload: dict[str, object]) -> str:
    digest = hashlib.sha256(
        json.dumps(payload, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")
    ).hexdigest()
    return f"sha256:{digest}"
