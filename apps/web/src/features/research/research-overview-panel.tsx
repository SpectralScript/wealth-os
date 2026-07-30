import Link from "next/link";

import { ActionList } from "@/components/layout/action-list";
import { Button } from "@/components/ui/button";
import { EmptyActionGroup, EmptyState } from "@/components/ui/feedback-state";
import { StatusPill } from "@/components/ui/status-pill";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import type { BacktestRunRead } from "@/types/backtest";
import type { InstrumentRead, MarketRead } from "@/types/market";
import type { NewsArticleRead } from "@/types/news";
import type { SignalRead, StrategyRead } from "@/types/strategy";
import type { WatchlistRead } from "@/types/watchlist";

import { buildResearchActionItems } from "./research-action-model";
import { directionText, formatPercent, metricText, runStatusText, symbolsText } from "./research-format";
import { ResearchMetric, ResearchSection } from "./research-workspace-frame";

type ResearchOverviewPanelProps = {
  markets: MarketRead[];
  instruments: InstrumentRead[];
  watchlists: WatchlistRead[];
  articles: NewsArticleRead[];
  strategies: StrategyRead[];
  signals: SignalRead[];
  backtests: BacktestRunRead[];
};

export function ResearchOverviewPanel({
  markets,
  instruments,
  watchlists,
  articles,
  strategies,
  signals,
  backtests,
}: ResearchOverviewPanelProps) {
  const watchlistItemCount = watchlists.reduce(
    (count, watchlist) => count + watchlist.items.length,
    0,
  );
  const actionItems = buildResearchActionItems({
    articles,
    backtests,
    instruments,
    markets,
    signals,
    strategies,
    watchlists,
  });

  return (
    <>
      <ResearchSection title="指标摘要">
        <div className="grid gap-3 md:grid-cols-3 xl:grid-cols-6">
          <ResearchMetric label="市场" value={markets.length} />
          <ResearchMetric label="候选标的" value={instruments.length} />
          <ResearchMetric label="观察标的" value={watchlistItemCount} />
          <ResearchMetric label="事件线索" value={articles.length} />
          <ResearchMetric label="策略" value={strategies.length} />
          <ResearchMetric label="活跃信号" value={signals.length} />
        </div>
      </ResearchSection>

      <ResearchSection
        description="把活跃信号、高重要性事件和验证缺口转成下一步研究入口。"
        title="研究动作"
      >
        <ActionList
          emptyActionItems={[
            { href: "/research/instrument-pool", label: "复查标的池" },
            { href: "/research/signal-desk", label: "检查策略信号", variant: "outline" },
          ]}
          emptyActionsLabel="研究待办巡检路径"
          emptyDescription="暂无必须立即处理的研究动作，可以按既定节奏复查标的和策略。"
          emptyTitle="暂无研究待办"
          items={actionItems}
        />
      </ResearchSection>

      <ResearchSection
        description="按标的、事件和策略统一呈现待处理线索，优先关注活跃信号和高重要性事件。"
        title="待处理线索"
      >
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>来源</TableHead>
              <TableHead>研究对象</TableHead>
              <TableHead>摘要</TableHead>
              <TableHead>状态</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {signals.map((signal) => (
              <TableRow key={signal.id}>
                <TableCell>策略信号</TableCell>
                <TableCell>
                  <div className="font-medium text-foreground">{signal.symbol}</div>
                  <div className="mt-1 text-xs text-muted-foreground">{signal.strategy_code}</div>
                </TableCell>
                <TableCell>{signal.reason}</TableCell>
                <TableCell>
                  <StatusPill tone="degraded">
                    {directionText(signal.direction)} · {formatPercent(signal.confidence)}
                  </StatusPill>
                </TableCell>
              </TableRow>
            ))}
            {articles.slice(0, 3).map((article) => (
              <TableRow key={article.id}>
                <TableCell>事件线索</TableCell>
                <TableCell>
                  {article.instrument_links.map((link) => `${link.market}/${link.symbol}`).join("、") ||
                    "-"}
                </TableCell>
                <TableCell>{article.title}</TableCell>
                <TableCell>
                  <StatusPill tone={article.importance >= 7 ? "degraded" : "neutral"}>
                    重要性 {article.importance}
                  </StatusPill>
                </TableCell>
              </TableRow>
            ))}
            {signals.length === 0 && articles.length === 0 ? (
              <TableRow>
                <TableCell colSpan={4}>
                  <EmptyState title="暂无待处理研究线索"
                    action={
                      <EmptyActionGroup label="研究线索恢复路径">
                        <Button asChild size="sm">
                          <Link href="/data/runs">同步事件数据</Link>
                        </Button>
                        <Button asChild size="sm" variant="outline">
                          <Link href="/research/signal-desk">查看信号台</Link>
                        </Button>
                      </EmptyActionGroup>
                    }
                  >
                    暂无待处理研究线索。先同步公告新闻并检查信号台，再决定是否补充观察标的或生成交易意图。
                  </EmptyState>
                </TableCell>
              </TableRow>
            ) : null}
          </TableBody>
        </Table>
      </ResearchSection>

      <ResearchSection
        description="用最近回测结果校验策略表现，避免只依据单次信号形成交易候选。"
        title="最近验证"
      >
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>回测</TableHead>
              <TableHead>范围</TableHead>
              <TableHead>结果</TableHead>
              <TableHead>动作</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {backtests.map((run) => (
              <TableRow key={run.id}>
                <TableCell>
                  <div className="font-medium text-foreground">{run.name}</div>
                  <div className="mt-1 text-xs text-muted-foreground">{run.strategy_code}</div>
                </TableCell>
                <TableCell>
                  {run.market} / {symbolsText(run)}
                </TableCell>
                <TableCell>
                  <div className="flex flex-col gap-1">
                    <span>{runStatusText(run.status)}</span>
                    <span className="text-muted-foreground">
                      最终权益 {metricText(run.report?.metrics.final_equity)}
                    </span>
                  </div>
                </TableCell>
                <TableCell>
                  <Button asChild size="sm" variant="outline">
                    <Link href="/research/strategy-validation">查看验证</Link>
                  </Button>
                </TableCell>
              </TableRow>
            ))}
            {backtests.length === 0 ? (
              <TableRow>
                <TableCell colSpan={4}>
                  <EmptyState title="暂无回测记录"
                    action={
                      <EmptyActionGroup label="回测记录恢复路径">
                        <Button asChild size="sm">
                          <Link href="/research/strategy-validation">查看策略验证</Link>
                        </Button>
                        <Button asChild size="sm" variant="outline">
                          <Link href="/data/assets">配置研究数据</Link>
                        </Button>
                      </EmptyActionGroup>
                    }
                  >
                    暂无回测记录。先补齐行情、市场规则和策略参数，再回到策略验证确认收益、回撤和交易次数。
                  </EmptyState>
                </TableCell>
              </TableRow>
            ) : null}
          </TableBody>
        </Table>
      </ResearchSection>
    </>
  );
}
