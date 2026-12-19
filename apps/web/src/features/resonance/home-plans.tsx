"use client";

import { SignalTiming } from "./signal-timing";
import { ContentLayout } from "@/components/ui/content-layout";
import { useQuery } from "@tanstack/react-query";
import Link from "next/link";

import { ApiErrorAlert } from "@/components/ui/api-error";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { LoadingState } from "@/components/ui/feedback-state";
import { PagedItems } from "@/components/ui/paged-items";
import { useSession } from "@/features/auth/session-context";
import { getJson } from "@/lib/api/core";

import { livePlan } from "./live-overview";
import { livePlanInterval, signalStatus, signalLabels, type Workspace } from "./model";

export function HomePlans() {
  const { user, accessToken } = useSession();
  const query = useQuery({
    queryKey: ["resonance", user?.id, "live", ""],
    enabled: Boolean(user && accessToken),
    queryFn: ({ signal }) =>
      getJson<Workspace>("/api/v1/resonance?mode=live&include_dividend=true", accessToken!, signal),
    refetchInterval: (q) => livePlanInterval(Date.now(), q.state.data?.runs),
  });
  if (query.isPending) return <LoadingState>读取实盘计划</LoadingState>;
  if (query.isError) return <ApiErrorAlert error={query.error} onRetry={() => void query.refetch()} />;
  const active = query.data.runs.filter((r) => r.active).sort((a, b) => livePlan(a).order - livePlan(b).order);
  const pending = active.filter((r) => livePlan(r).order === 1).length;
  return (
    <ContentLayout layout="grid" spacing="compact">
      {active.length > 0 && <span className="text-xs text-muted-foreground">信号时间均为北京时间</span>}
      {active.length > 4 && pending > 0 && (
        <p className="text-sm font-medium text-destructive">全部计划中有 {pending} 个策略待核对</p>
      )}
      {active.length === 0 ? (
        <p className="text-sm text-muted-foreground">
          <strong className="mb-1 block font-medium text-foreground">暂无实盘策略</strong>可先通过历史回放比较策略。请在券商 App 交易，成交后回来记账。
        </p>
      ) : (
        <PagedItems items={active} label="实盘计划" size={4}>
          {(visible) => visible.map((r) => {
            const status = livePlan(r);
            const notice = signalStatus(r);
            return (
              <div key={r.id} className="flex flex-wrap items-center justify-between gap-3 border-t pt-3 first:border-0 first:pt-0">
                <div className="grid gap-1">
                  <strong className="text-sm">
                    {r.strategy} · {query.data.benchmarks.find((b) => b.code === r.strategy)?.name}
                  </strong>
                  <span className="text-xs text-muted-foreground">
                    {r.due ? r.due + " 开盘 · " : ""}持仓 {r.holdings ?? "—"} 只
                  </span>
                  {notice && <span className="text-xs text-muted-foreground">
                    {notice.partial && signalLabels[notice.kind] + " · "}{notice.reason}
                  </span>}
                  <SignalTiming run={r} />
                </div>
                <div className="flex items-center gap-2">
                  <Badge variant={notice?.kind === "review" ? "destructive" : status.order < 3 ? "default" : "secondary"}>
                    {status.label}
                  </Badge>
                  <Button asChild variant="outline" size="sm">
                    <Link
                      href={"/portfolio/resonance?mode=live&identity=" + encodeURIComponent(r.id)}
                      aria-label={"查看 " + r.strategy + " 实盘"}
                    >
                      查看策略
                    </Link>
                  </Button>
                </div>
              </div>
            );
          })}
        </PagedItems>
      )}
    </ContentLayout>
  );
}
