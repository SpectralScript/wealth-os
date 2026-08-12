import { describe, expect, it } from "vitest";

import type { BacktestRunRead } from "@/types/backtest";
import type { InstrumentRead, MarketRead } from "@/types/market";
import type { NewsArticleRead } from "@/types/news";
import type { SignalRead, StrategyRead } from "@/types/strategy";
import type { WatchlistRead } from "@/types/watchlist";

import { buildResearchActionItems } from "./research-action-model";

const market = {
  id: "market-cn",
  code: "CN",
  name: "中国 A 股",
  country_code: "CN",
  currency: "CNY",
  timezone: "Asia/Shanghai",
  exchanges: [{ id: "exchange-sse", code: "SSE", name: "上海证券交易所" }],
} satisfies MarketRead;

const instrument = {
  id: "instrument-1",
  symbol: "600000.SS",
  name: "浦发银行",
  instrument_type: "stock",
  lot_size: 100,
  tick_size: "0.01",
  listing_status: "listed",
  listed_on: null,
  delisted_on: null,
  market,
  exchange: market.exchanges[0],
} satisfies InstrumentRead;

const signal = {
  id: "signal-1",
  strategy_version_id: "version-1",
  strategy_run_id: "run-1",
  strategy_code: "simple_momentum",
  strategy_version: "v1",
  market: "CN",
  symbol: "600000.SS",
  signal_date: "2026-05-15",
  signal_type: "strategy_signal",
  direction: "buy",
  confidence: "0.72",
  status: "active",
  reason: "突破近 20 日高点。",
  expires_at: null,
  details: {},
  created_at: "2026-05-15T15:00:00Z",
} satisfies SignalRead;

const article = {
  id: "article-1",
  title: "浦发银行发布经营公告",
  summary: "资产质量保持稳定。",
  published_at: "2026-05-15T08:00:00Z",
  canonical_url: null,
  content_hash: "hash-1",
  event_type: "announcement",
  importance: 8,
  source: {
    id: "source-1",
    code: "akshare",
    name: "AKShare",
    source_type: "announcement",
  },
  source_document: {
    id: "doc-1",
    external_id: "doc-1",
    title: "公告原文",
    published_at: "2026-05-15T08:00:00Z",
    canonical_url: null,
    content_hash: "doc-hash",
    document_url: null,
  },
  instrument_links: [{ market: "CN", symbol: "600000.SS" }],
} satisfies NewsArticleRead;

const strategy = {
  id: "strategy-1",
  code: "simple_momentum",
  name: "简单动量",
  description: "观察趋势延续。",
  is_active: true,
  created_at: "2026-05-17T09:00:00Z",
  current_version: null,
} satisfies StrategyRead;

const backtest = {
  id: "backtest-1",
} as BacktestRunRead;

const watchlist = {
  id: "watchlist-1",
  name: "核心观察",
  description: null,
  items: [{ id: "item-1" }],
  created_at: "2026-05-15T00:00:00Z",
  updated_at: "2026-05-15T00:00:00Z",
} as WatchlistRead;

describe("research action model", () => {
  it("把活跃信号和高重要性事件映射为研究动作", () => {
    expect(
      buildResearchActionItems({
        articles: [article],
        backtests: [backtest],
        instruments: [instrument],
        markets: [market],
        signals: [signal],
        strategies: [strategy],
        watchlists: [watchlist],
      }),
    ).toEqual([
      {
        title: "有策略信号等待研究确认",
        description: "1 条活跃信号需要确认置信度、标的画像和交易前约束。",
        href: "/research/signal-desk?signal_id=signal-1",
        label: "信号确认",
        actionLabel: "去确认信号",
        tone: "degraded",
      },
      {
        title: "有高重要性事件需要评估",
        description: "1 条事件线索重要性较高，需要判断是否影响候选标的或调整建议。",
        href: "/research/event-radar",
        label: "事件评估",
        actionLabel: "去评估事件",
        tone: "degraded",
      },
    ]);
  });

  it("在研究覆盖不足时提示补充标的池和策略验证", () => {
    expect(
      buildResearchActionItems({
        articles: [],
        backtests: [],
        instruments: [],
        markets: [market],
        signals: [],
        strategies: [strategy],
        watchlists: [],
      }),
    ).toEqual([
      {
        title: "候选标的池尚未建立",
        description: "先补充基础标的和观察清单，再进入事件、信号和策略验证。",
        href: "/research/instrument-pool",
        label: "标的管理",
        actionLabel: "去建立标的池",
        tone: "neutral",
      },
      {
        title: "策略缺少最近验证",
        description: "已有策略但暂无最近回测记录，先验证收益、回撤和交易次数。",
        href: "/research/strategy-validation",
        label: "补充验证",
        actionLabel: "去补充验证",
        tone: "neutral",
      },
    ]);
  });

  it("已有候选标的但没有策略时提示先配置研究策略", () => {
    expect(
      buildResearchActionItems({
        articles: [],
        backtests: [],
        instruments: [instrument],
        markets: [market],
        signals: [],
        strategies: [],
        watchlists: [watchlist],
      }),
    ).toEqual([
      {
        title: "尚未配置研究策略",
        description: "已有候选标的但缺少可验证策略，先配置策略版本，再运行回测生成可复查的信号依据。",
        href: "/research/strategy-validation",
        label: "策略配置",
        actionLabel: "去配置策略",
        tone: "neutral",
      },
    ]);
  });

  it("没有市场规则时先提示补齐研究基础口径", () => {
    expect(
      buildResearchActionItems({
        articles: [],
        backtests: [backtest],
        instruments: [instrument],
        markets: [],
        signals: [],
        strategies: [strategy],
        watchlists: [watchlist],
      }),
    ).toEqual([
      {
        title: "尚未配置市场规则",
        description: "缺少市场、交易日历和交易规则口径，先补齐基础规则，再确认回测区间和信号是否可交易。",
        href: "/research/market-rules",
        label: "市场规则",
        actionLabel: "去补市场规则",
        tone: "neutral",
      },
    ]);
  });
});
