import type { ActionListItem } from "@/components/layout/action-list";
import type { BacktestRunRead } from "@/types/backtest";
import type { InstrumentRead, MarketRead } from "@/types/market";
import type { NewsArticleRead } from "@/types/news";
import type { SignalRead, StrategyRead } from "@/types/strategy";
import type { WatchlistRead } from "@/types/watchlist";

type ResearchActionInput = {
  articles: NewsArticleRead[];
  backtests: BacktestRunRead[];
  instruments: InstrumentRead[];
  markets: MarketRead[];
  signals: SignalRead[];
  strategies: StrategyRead[];
  watchlists: WatchlistRead[];
};

export function buildResearchSignalActionItems(signals: SignalRead[]): ActionListItem[] {
  const activeSignals = signals.filter((signal) => signal.status === "active");
  const activeSignalCount = activeSignals.length;

  if (activeSignalCount === 0) {
    return [];
  }

  return [
    {
      title: "有策略信号等待研究确认",
      description: `${activeSignalCount} 条活跃信号需要确认置信度、标的画像和交易前约束。`,
      href: `/research/signal-desk?signal_id=${encodeURIComponent(activeSignals[0].id)}`,
      label: "信号确认",
      actionLabel: "去确认信号",
      tone: "degraded",
    },
  ];
}

export function buildResearchActionItems({
  articles,
  backtests,
  instruments,
  markets,
  signals,
  strategies,
  watchlists,
}: ResearchActionInput): ActionListItem[] {
  const items: ActionListItem[] = [];
  const highImportanceEventCount = articles.filter((article) => article.importance >= 7).length;
  const watchlistItemCount = watchlists.reduce(
    (count, watchlist) => count + watchlist.items.length,
    0,
  );

  if (markets.length === 0) {
    items.push({
      title: "尚未配置市场规则",
      description: "缺少市场、交易日历和交易规则口径，先补齐基础规则，再确认回测区间和信号是否可交易。",
      href: "/research/market-rules",
      label: "市场规则",
      actionLabel: "去补市场规则",
      tone: "neutral",
    });
  }

  items.push(...buildResearchSignalActionItems(signals));

  if (highImportanceEventCount > 0) {
    items.push({
      title: "有高重要性事件需要评估",
      description: `${highImportanceEventCount} 条事件线索重要性较高，需要判断是否影响候选标的或交易计划。`,
      href: "/research/event-radar",
      label: "事件评估",
      actionLabel: "去评估事件",
      tone: "degraded",
    });
  }

  if (instruments.length === 0 || watchlistItemCount === 0) {
    items.push({
      title: "候选标的池尚未建立",
      description: "先补充基础标的和观察清单，再进入事件、信号和策略验证。",
      href: "/research/instrument-pool",
      label: "标的管理",
      actionLabel: "去建立标的池",
      tone: "neutral",
    });
  }

  if (strategies.length === 0) {
    items.push({
      title: "尚未配置研究策略",
      description: "已有候选标的但缺少可验证策略，先配置策略版本，再运行回测生成可复查的信号依据。",
      href: "/research/strategy-validation",
      label: "策略配置",
      actionLabel: "去配置策略",
      tone: "neutral",
    });
  }

  if (strategies.length > 0 && backtests.length === 0) {
    items.push({
      title: "策略缺少最近验证",
      description: "已有策略但暂无最近回测记录，先验证收益、回撤和交易次数。",
      href: "/research/strategy-validation",
      label: "补充验证",
      actionLabel: "去补充验证",
      tone: "neutral",
    });
  }

  return items;
}
