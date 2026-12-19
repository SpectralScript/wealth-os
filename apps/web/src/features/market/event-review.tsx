"use client";

import { useStockLabel } from "@/features/market/stock-label";
import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import {
  WorkspaceDetailBody,
  WorkspaceDetailDescription,
  WorkspaceDetailHeader,
  WorkspaceDetailTitle,
} from "@/components/layout/workspace-detail-layout";
import { InlineGroup } from "@/components/layout/inline-group";
import { Button } from "@/components/ui/button";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { FactGrid } from "@/components/ui/fact-grid";
import { useSession } from "@/features/auth/session-context";
import { eventHistory, type EventContext } from "@/features/signals/context";
import { formatChinaDateTime } from "@/lib/time";
import { MarketQuoteChart } from "./market-quote-chart";
import { formatMarketNumber, formatMarketPercent, readMarketHistoryPage } from "./market-monitor-client";
export function EventReview({
  symbol,
  name,
  event,
  latest,
  close,
}: {
  symbol: string;
  name: string;
  event: EventContext;
  latest: () => void;
  close: () => void;
}) {
  const stockLabel = useStockLabel();
  const { accessToken, user } = useSession();
  const query = useQuery({
    queryKey: ["event-history", user?.id, symbol, event.day, event.batch],
    enabled: Boolean(accessToken && user),
    retry: false,
    queryFn: async ({ signal }) => {
      const before = new Date(Date.parse(event.day + "T00:00:00Z") + 86400000).toISOString().slice(0, 10);
      const page = await readMarketHistoryPage(accessToken!, "stock", symbol, before, signal);
      return eventHistory(page, symbol, event.day);
    },
  });
  const bar = query.data?.at(-1);
  return (
    <>
      <WorkspaceDetailHeader>
        <InlineGroup className="pr-10">
          <WorkspaceDetailTitle data-market-window-heading tabIndex={-1}>
            {stockLabel(symbol, name)} · 事件日回看
          </WorkspaceDetailTitle>
          <Button variant="outline" size="sm" onClick={latest}>
            查看最新行情
          </Button>
          {event.href && (
            <Button asChild variant="outline" size="sm">
              <Link onNavigate={close} href={event.href}>
                核对来源
              </Link>
            </Button>
          )}
        </InlineGroup>
        <WorkspaceDetailDescription>
          {event.day} · {event.label}
          {event.batch && " · 记录时间 " + formatChinaDateTime(event.batch)}
        </WorkspaceDetailDescription>
      </WorkspaceDetailHeader>
      <WorkspaceDetailBody className="grid content-start gap-3">
        <p className="text-sm font-medium">{event.reason}</p>
        <p className="text-xs text-muted-foreground">
          日线按不复权价格截至事件日，行情为当前可查历史。原扫描的价格口径、阶段与批次以来源记录为准。
        </p>
        {query.isPending ? (
          <LoadingState>正在定位事件日…</LoadingState>
        ) : query.isError || !bar || bar.trade_date !== event.day ? (
          <EmptyState
            title={query.isError ? "历史行情读取失败" : "未找到事件日的日 K"}
            action={
              <Button variant="outline" size="sm" onClick={() => void query.refetch()}>
                重试
              </Button>
            }
          >
            未使用相邻交易日或最新指标补齐。
          </EmptyState>
        ) : (
          <>
            <FactGrid
              columns={4}
              facts={[
                { label: "事件日收盘（元）", value: formatMarketNumber(bar.close) },
                {
                  label: "较昨收",
                  value: formatMarketPercent(
                    bar.previous_close && bar.previous_close > 0 ? bar.close / bar.previous_close - 1 : null,
                  ),
                },
                { label: "成交量（股）", value: bar.volume?.toLocaleString("zh-CN") ?? "—" },
                { label: "成交额（元）", value: formatMarketNumber(bar.amount ?? null) },
              ]}
            />
            <MarketQuoteChart
              rows={query.data!}
              mode="price"
              period="day"
              volumeUnit="股"
              details={{ label: "历史日线明细" }}
              dayContext={(day) =>
                day === event.day ? (
                  <span className="text-xs font-medium text-primary">{event.label} · 事件日</span>
                ) : null
              }
            />
          </>
        )}
      </WorkspaceDetailBody>
    </>
  );
}
