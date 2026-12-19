"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useSearchParams } from "next/navigation";

import { WorkspacePage } from "@/components/layout/workspace-page";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeading } from "@/components/ui/card";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { LoginRequiredState } from "@/features/auth/login-required-state";
import { useSession } from "@/features/auth/session-context";
import { Pager, useCursorPager } from "@/components/ui/cursor-pager";
import { COMPARISONS_PATH } from "@/lib/api/model-comparisons";
import { EXPERIMENTS_PATH, fetchExperiment, fetchExperiments } from "@/lib/api/model-experiments";
import { PREDICTION_RESEARCH_PATH } from "@/lib/api/prediction-research";
import { StrategyBacktestEntries } from "@/features/strategies/strategy-backtest-entries";
import { factorValidationLink, strategyBacktestPath, strategyBoardPath } from "@/features/strategies/strategy-workflow-links";

import { ExperimentReceipt } from "./experiment-receipt";
import { ModelComparisonsWorkspace } from "./model-comparisons-workspace";
import { ModelBaselineRuns } from "./model-baseline-runs";

export function ModelExperimentsWorkspace() {
  const { accessToken, user } = useSession();
  const params = useSearchParams();
  const view = params.get("view");
  const comparing = view === "compare";
  const navigationAction = comparing && params.get("comparisonId")
    ? { href: COMPARISONS_PATH, label: "返回试验比较" }
    : comparing || params.get("experimentId")
      ? { href: EXPERIMENTS_PATH, label: "返回模型实验" }
      : { href: COMPARISONS_PATH, label: "试验比较" };
  const canManage = user?.roles.some((role) => ["admin", "operator", "researcher"].includes(role)) ?? false;

  if (view === "backtest") return (
    <WorkspacePage title="纯量化回测"
      description="从已登记的策略版本发起信号和成交回放，查看样本外与前向验证所需的证据。"
      actionItems={[factorValidationLink, { href: "#single-signal-replay", label: "单次成交回放", variant: "outline" },
        { href: EXPERIMENTS_PATH, label: "模型实验", variant: "outline" },
        { href: strategyBoardPath, label: "策略看板", variant: "outline" }]}
    >
      <StrategyBacktestEntries />
    </WorkspacePage>
  );

  return (
    <WorkspacePage
      title="实验与回测"
      actionItems={[
        { href: PREDICTION_RESEARCH_PATH, label: "已发布模型" },
        { href: strategyBacktestPath, label: "纯量化回测" },
        ...(accessToken && user ? [navigationAction] : []),
      ]}
      description={comparing
        ? "核对基线和候选方案使用的数据与评估口径，确认两份结果能否比较。"
        : "查看已保存的实验规格、训练记录与历史验证。"}
    >
      {accessToken && user ? (
        comparing
          ? <ModelComparisonsWorkspace key={user.id} token={accessToken} owner={user.id} canManage={canManage} />
          : <Experiments key={user.id} token={accessToken} owner={user.id} />
      ) : <LoginRequiredState>登录后查看本人的模型实验。</LoginRequiredState>}
    </WorkspacePage>
  );
}

function Experiments({ token, owner }: { token: string; owner: string }) {
  const selected = useSearchParams().get("experimentId") ?? "";
  const [cursor, setCursor, cursorPath] = useCursorPager();
  const listKey = ["model-experiments", owner];
  const list = useQuery({
    queryKey: [...listKey, cursor],
    queryFn: ({ signal }) => fetchExperiments(token, cursor, signal),
    enabled: !selected,
    retry: false,
  });
  const detail = useQuery({
    queryKey: ["model-experiment", owner, selected],
    queryFn: ({ signal }) => fetchExperiment(token, selected, signal),
    enabled: Boolean(selected),
    retry: false,
  });

  if (selected) {
    return (
      <>
        {detail.isPending ? <LoadingState>正在读取模型实验</LoadingState> : null}
        {detail.isError ? <ApiErrorAlert error={detail.error} onRetry={() => void detail.refetch()} /> : null}
        {detail.data ? (
          <>
            <ExperimentReceipt snapshot={detail.data} saved />
            <ModelBaselineRuns
              key={detail.data.id} token={token} owner={owner} experimentId={detail.data.id}
            />
          </>
        ) : null}
      </>
    );
  }

  return (
    <>
      <Card>
        <CardHeading title="我的模型实验" />
        <CardContent layout="stack" spacing="compact">
          {list.isPending ? <LoadingState>正在读取已保存的实验</LoadingState> : null}
          {list.isError ? <ApiErrorAlert error={list.error} onRetry={() => void list.refetch()} /> : null}
          {list.data ? (
            <>
              {list.data.items.length ? (
                <ul className="divide-y divide-border">
                  {list.data.items.map((item) => (
                    <li key={item.id}>
                      <Button asChild variant="link" className="h-auto max-w-full justify-start whitespace-normal break-all px-0 text-left">
                        <Link href={`${EXPERIMENTS_PATH}?experimentId=${encodeURIComponent(item.id)}`}>{item.name}</Link>
                      </Button>
                    </li>
                  ))}
                </ul>
              ) : <EmptyState title="暂无已保存的模型实验">保存后的规格会显示在这里。</EmptyState>}
              {cursor || list.data.next_cursor ? <Pager label="模型实验" path={cursorPath} next={list.data.next_cursor} disabled={list.isFetching} onChange={setCursor} /> : null}
            </>
          ) : null}
        </CardContent>
      </Card>
    </>
  );
}
