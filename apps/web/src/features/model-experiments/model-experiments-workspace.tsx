"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";

import { PageHeader } from "@/components/layout/page-header";
import { PageStack } from "@/components/layout/page-layout";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { LoginRequiredState } from "@/features/auth/login-required-state";
import { useSession } from "@/features/auth/session-context";
import { Pager } from "@/components/ui/cursor-pager";
import { COMPARISONS_PATH } from "@/lib/api/model-comparisons";
import { EXPERIMENTS_PATH, fetchExperiment, fetchExperiments } from "@/lib/api/model-experiments";
import { StrategyBacktestEntries } from "@/features/strategies/strategy-backtest-entries";
import { factorValidationLink, strategyBacktestPath, strategyBoardPath } from "@/features/strategies/strategy-workflow-links";

import { ExperimentForm } from "./experiment-form";
import { ExperimentReceipt } from "./experiment-receipt";
import { ModelComparisonsWorkspace } from "./model-comparisons-workspace";
import { ModelBaselineRuns } from "./model-baseline-runs";

export function ModelExperimentsWorkspace() {
  const { accessToken, user } = useSession();
  const view = useSearchParams().get("view");
  const comparing = view === "compare";
  const canManage = user?.roles.some((role) => ["admin", "operator", "researcher"].includes(role)) ?? false;

  if (view === "backtest") return (
    <PageStack>
      <PageHeader title="纯量化回测"
        description="从已登记的策略版本发起信号和成交回放，查看样本外与前向验证所需的证据。"
        actionItems={[factorValidationLink, { href: "#single-signal-replay", label: "单次成交回放", variant: "outline" },
          { href: EXPERIMENTS_PATH, label: "模型实验", variant: "outline" },
          { href: strategyBoardPath, label: "策略看板", variant: "outline" }]} />
      <StrategyBacktestEntries />
    </PageStack>
  );

  return (
    <PageStack>
      <PageHeader
        title="实验与回测"
        actionItems={[{ href: strategyBacktestPath, label: "纯量化回测" }]}
        description={comparing
          ? "核对基线和候选方案使用的数据与评估口径，确认两份结果能否比较。"
          : "为实验固定数据版本、模型参数与时间切分，便于复现训练和验证。"}
      />
      {accessToken && user ? (
        comparing
          ? <ModelComparisonsWorkspace key={user.id} token={accessToken} owner={user.id} canManage={canManage} />
          : <Experiments key={user.id} token={accessToken} owner={user.id} canManage={canManage} />
      ) : <LoginRequiredState>登录后查看本人的模型实验。</LoginRequiredState>}
    </PageStack>
  );
}

function Experiments({ token, owner, canManage }: { token: string; owner: string; canManage: boolean }) {
  const router = useRouter();
  const client = useQueryClient();
  const selected = useSearchParams().get("experimentId") ?? "";
  const [cursor, setCursor] = useState("");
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
        <Button asChild variant="outline" className="self-start"><Link href={EXPERIMENTS_PATH}>返回模型实验</Link></Button>
        {detail.isPending ? <LoadingState>正在读取模型实验</LoadingState> : null}
        {detail.isError ? <ApiErrorAlert error={detail.error} onRetry={() => void detail.refetch()} /> : null}
        {detail.data ? (
          <>
            <ExperimentReceipt snapshot={detail.data} saved />
            <ModelBaselineRuns
              key={detail.data.id} token={token} owner={owner} experimentId={detail.data.id}
              snapshotHash={detail.data.snapshot_hash} canManage={canManage}
            />
          </>
        ) : null}
      </>
    );
  }

  return (
    <>
      <Button asChild variant="outline" className="self-start"><Link href={COMPARISONS_PATH}>试验比较</Link></Button>
      {canManage ? <ExperimentForm token={token} owner={owner} onSaved={(id) => {
        void client.invalidateQueries({ queryKey: listKey });
        router.push(`${EXPERIMENTS_PATH}?experimentId=${encodeURIComponent(id)}`);
      }} /> : null}
      <Card>
        <CardHeader><CardTitle>我的模型实验</CardTitle></CardHeader>
        <CardContent className="flex min-w-0 flex-col gap-3">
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
              {cursor || list.data.next_cursor ? <Pager cursor={cursor} next={list.data.next_cursor} onChange={setCursor} /> : null}
            </>
          ) : null}
        </CardContent>
      </Card>
    </>
  );
}
