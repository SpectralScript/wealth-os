"use client";

import { useSearchParams } from "next/navigation";

import { MainShell } from "@/components/layout/main-shell";
import { WorkflowTabs, type WorkflowTabItem } from "@/components/layout/workflow-tabs";
import { useSession } from "@/features/auth/session-context";
import { BacktestCenter } from "@/features/backtest/backtest-center";
import { InstrumentList } from "@/features/market/instrument-list";
import { MarketOverview } from "@/features/market/market-overview";
import { NewsRadar } from "@/features/news/news-radar";
import { StrategyCenter } from "@/features/strategy/strategy-center";
import { WatchlistOverview } from "@/features/watchlist/watchlist-overview";

export function ResearchWorkflow() {
  const { accessToken } = useSession();
  const searchParams = useSearchParams();

  const items: WorkflowTabItem[] = [
    {
      value: "markets",
      label: "市场规则",
      description: "交易日历、交易时段和规则版本",
      content: <MarketOverview accessToken={accessToken} showIntro={false} />,
    },
    {
      value: "instruments",
      label: "证券库",
      description: "标的资料、交易单位和上市状态",
      content: <InstrumentList accessToken={accessToken} showIntro={false} />,
    },
    {
      value: "watchlists",
      label: "自选股",
      description: "重点标的、价格阈值和画像",
      content: <WatchlistOverview accessToken={accessToken} showIntro={false} />,
    },
    {
      value: "news",
      label: "新闻公告",
      description: "消息观察和事件线索",
      content: <NewsRadar accessToken={accessToken} showIntro={false} />,
    },
    {
      value: "strategies",
      label: "策略",
      description: "策略库、信号和运行记录",
      content: <StrategyCenter accessToken={accessToken} showIntro={false} />,
    },
    {
      value: "backtests",
      label: "回测",
      description: "历史验证、指标摘要和交易明细",
      content: <BacktestCenter accessToken={accessToken} showIntro={false} />,
    },
  ];

  return (
    <MainShell>
      <WorkflowTabs
        activeTab={searchParams.get("tab")}
        defaultTab="markets"
        header={{
          badge: "投资研究",
          description:
            "将市场规则、标的检索、自选跟踪、新闻、策略和回测放在同一研究工作流中，减少在相邻页面之间来回跳转。",
          title: "研究中心",
          tone: "degraded",
        }}
        items={items}
      />
    </MainShell>
  );
}
