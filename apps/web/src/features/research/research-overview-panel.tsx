import { useStockLabel } from "@/features/market/stock-label";
import { ContentLayout } from "@/components/ui/content-layout";
import Link from "next/link";

import { ActionList } from "@/components/layout/action-list";
import { Button } from "@/components/ui/button";
import { EmptyActionGroup, EmptyState } from "@/components/ui/feedback-state";
import { StatusPill } from "@/components/ui/status-pill";
import { Table, TableBody, TableCell, TableColumns, TableRow } from "@/components/ui/table";
import type { InstrumentRead, MarketRead } from "@/types/market";
import type { NewsArticleRead } from "@/types/news";
import type { WatchlistRead } from "@/types/watchlist";

import { ResearchMetric, ResearchSection } from "./research-workspace-frame";

type ResearchOverviewPanelProps = {
  markets: MarketRead[];
  instruments: InstrumentRead[];
  watchlists: WatchlistRead[];
  articles: NewsArticleRead[];
};

export function ResearchOverviewPanel({
  markets,
  instruments,
  watchlists,
  articles,
}: ResearchOverviewPanelProps) {
  const stockLabel = useStockLabel();
  const watchlistItemCount = watchlists.reduce(
    (count, watchlist) => count + watchlist.items.length,
    0,
  );
  return (
    <>
      <ResearchSection title="指标摘要">
        <ContentLayout layout="summary" spacing="compact">
          <ResearchMetric label="市场" value={markets.length} />
          <ResearchMetric label="候选标的" value={instruments.length} />
          <ResearchMetric label="观察标的" value={watchlistItemCount} />
          <ResearchMetric label="事件线索" value={articles.length} />
        </ContentLayout>
      </ResearchSection>

      <ResearchSection
        description="从标的、事件和数据证据进入研究；量化实验与回测统一在 WealthQuant 工作台完成。"
        title="研究动作"
      >
        <ActionList
          emptyActionItems={[
            { href: "/research/watchlists", label: "复查观察清单" },
            { href: "/quant/projects", label: "检查策略信号", variant: "outline" },
          ]}
          emptyActionsLabel="研究待办巡检路径"
          emptyDescription="暂无必须立即处理的研究动作，可以按既定节奏复查标的和策略。"
          emptyTitle="暂无研究待办"
          items={[]}
        />
      </ResearchSection>

      <ResearchSection
        description="按事件重要性呈现待处理线索。"
        title="待处理线索"
      >
        <Table>
          <TableColumns columns={["来源", "研究对象", "摘要", "状态"]} />
          <TableBody>
            {articles.slice(0, 3).map((article) => (
              <TableRow key={article.id}>
                <TableCell>事件线索</TableCell>
                <TableCell>
                  {article.instrument_links.map((link) => `${link.market}/${stockLabel(link.symbol, undefined, link.market)}`).join("、") ||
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
            {articles.length === 0 ? (
              <TableRow>
                <TableCell colSpan={4}>
                  <EmptyState title="暂无待处理研究线索"
                    action={
                      <EmptyActionGroup label="研究线索恢复路径">
                        <Button asChild size="sm">
                          <Link href="/data/sources">同步事件数据</Link>
                        </Button>
                        <Button asChild size="sm" variant="outline">
                          <Link href="/quant/projects">查看量化项目</Link>
                        </Button>
                      </EmptyActionGroup>
                    }
                  >
                    暂无待处理研究线索。先同步公告新闻，再决定是否补充观察标的或进入量化实验。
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
