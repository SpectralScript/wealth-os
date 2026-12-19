"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useEffect, useState } from "react";

import { marketWorkspaces } from "@/components/layout/main-navigation";
import { WorkspacePage } from "@/components/layout/workspace-page";
import { DetailFlow } from "@/components/layout/detail-flow";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { WorkspaceBoardTable } from "@/components/layout/workspace-board-table";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeading } from "@/components/ui/card";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { FieldGroup } from "@/components/ui/field";
import { SelectField } from "@/components/ui/select-field";
import { LoginRequiredState } from "@/features/auth/login-required-state";
import { useSession } from "@/features/auth/session-context";
import { EXPERIMENTS_PATH } from "@/lib/api/model-experiments";
import { fetchPredictionCatalog, predictionCatalogKey, type PredictionTask } from "@/lib/api/prediction-research";

import { INDUSTRY_FORECAST_ANCHOR, IndustryForecastWorkspace } from "./industry-forecast-workspace";
import { INDUSTRY_RANKING_ANCHOR, IndustryRankingWorkspace } from "./industry-ranking-workspace";
import { MARKET_DIRECTION_ANCHOR, MarketDirectionWorkspace } from "./market-direction-workspace";
import { MARKET_FORECAST_ANCHOR, MarketForecastWorkspace } from "./market-forecast-workspace";
import { MARKET_RISK_ANCHOR, MarketRiskWorkspace } from "./market-risk-workspace";
import { ModelPublicationBoard, ModelReportLink } from "./model-publication-board";
import { PredictionReviewWorkspace } from "./prediction-review-workspace";

const scopes: Record<PredictionTask["scope"], string> = {
  market: "市场", industry: "行业", theme: "题材", style: "风格",
  stock: "股票", etf: "ETF", security: "股票与 ETF",
};

const priorities = {
  all: "全部优先级",
  P0: "P0 · 第一代核心",
  P1: "P1 · 基础稳定后增强",
  P2: "P2 · 扩展研究",
};

const paradigms = {
  all: "全部预测范式",
  time_series: "时间序列",
  cross_section: "横截面",
};

const paradigmRoles = { primary: "核心", important: "重要", supporting: "辅助" };

const reports = new Map([
  [MARKET_DIRECTION_ANCHOR, MarketDirectionWorkspace],
  [MARKET_FORECAST_ANCHOR, MarketForecastWorkspace],
  [MARKET_RISK_ANCHOR, MarketRiskWorkspace],
  [INDUSTRY_FORECAST_ANCHOR, IndustryForecastWorkspace],
  [INDUSTRY_RANKING_ANCHOR, IndustryRankingWorkspace],
]);

export function PredictionResearchWorkspace() {
  const { accessToken, user } = useSession();
  const [anchor, setAnchor] = useState("");
  const [view, setView] = useState("models");
  const [familyCode, setFamilyCode] = useState("all");
  const Report = reports.get(anchor);
  useEffect(() => {
    const sync = () => setAnchor(window.location.hash.slice(1));
    sync();
    window.addEventListener("hashchange", sync);
    return () => window.removeEventListener("hashchange", sync);
  }, []);
  const [priority, setPriority] = useState("all");
  const [paradigm, setParadigm] = useState("all");
  const query = useQuery({
    queryKey: predictionCatalogKey(user?.id ?? ""),
    queryFn: ({ signal }) => fetchPredictionCatalog(accessToken!, signal),
    enabled: Boolean(accessToken && user),
    retry: false,
  });
  const tasks = query.data?.flatMap((family) =>
    familyCode === "all" || family.code === familyCode ? family.tasks : [],
  ).filter((task) =>
    (priority === "all" || task.priority === priority)
    && (paradigm === "all" || task.paradigms.some((use) => use.paradigm === paradigm)),
  ) ?? [];
  return <WorkspacePage title="预测研究"
    description="时间序列预测估计未来收益、方向和风险，横截面预测比较同一时点的相对机会。"
    actionItems={[
      { href: "/quant/factors", label: "查看因子目录", variant: "outline" },
      { href: EXPERIMENTS_PATH, label: "查看历史实验", variant: "outline" },
    ]}
  >
    {!accessToken || !user ? <LoginRequiredState>登录后查看模型目录和本人的预测结果。</LoginRequiredState>
      : query.isPending ? <LoadingState>正在读取模型任务目录</LoadingState>
        : query.isError ? <ApiErrorAlert error={query.error} onRetry={() => void query.refetch()} />
          : <DetailFlow title="模型评估" backLabel={view === "tasks" ? "返回任务目录" : "返回模型列表"}
              onBack={() => {
                window.history.replaceState(window.history.state, "", window.location.pathname + window.location.search);
                setAnchor("");
              }}
              detail={Report ? <Report token={accessToken} owner={user.id} /> : null}>
            <Tabs value={view} onValueChange={setView}>
              <TabsList level={2} aria-label="预测研究视图">
                <TabsTrigger value="models">模型评估</TabsTrigger>
                <TabsTrigger value="tasks">任务目录</TabsTrigger>
                <TabsTrigger value="review">历史复核</TabsTrigger>
              </TabsList>
              <TabsContent value="models">
                <ModelPublicationBoard token={accessToken} owner={user.id} tasks={query.data.flatMap((family) => family.tasks)} />
              </TabsContent>
              <TabsContent value="tasks">
              <Card>
                <CardHeading title="预测任务" />
                <CardContent layout="grid">
                <FieldGroup layout="filters">
                  <SelectField label="研究优先级" options={priorities} value={priority} onChange={setPriority} />
                  <SelectField label="预测范式" options={paradigms} value={paradigm} onChange={setParadigm} />
                  <SelectField label="任务类别" value={familyCode} onChange={setFamilyCode}
                    options={{ all: "全部类别", ...Object.fromEntries(query.data.map((family) => [family.code, family.name])) }} />
                </FieldGroup>
                {tasks.length ? <WorkspaceBoardTable label="预测任务目录" pageSize={10} resetKey={[priority, paradigm, familyCode].join(":")}
                  rows={tasks} rowKey={(task) => task.task_id}
                    columns={[
                      { id: "name", label: "预测任务", render: (task) => `${task.code} · ${task.name}` },
                      { id: "priority", label: "优先级", render: (task) => task.priority },
                      { id: "paradigm", detail: true, label: "预测范式", render: (task) => (
                        <div className="grid gap-1">
                          {task.paradigms.map((use) => (
                            <span key={use.paradigm}>{paradigms[use.paradigm]} · {paradigmRoles[use.role]}</span>
                          ))}
                        </div>
                      ) },
                      { id: "scope", label: "对象", render: (task) => scopes[task.scope] },
                      { id: "level", detail: true, label: "研究层级", render: (task) => `L${task.research_level}` },
                      { id: "target", label: "目标", render: (task) => task.target },
                      { id: "horizon", label: "预测周期（交易日）", render: (task) => task.horizons.join("、") || "—" },
                      { id: "factors", detail: true, label: "候选因子类别", render: (task) => task.factor_categories.join("、") || "—" },
                      { id: "preparation", detail: true, label: "研究准备", render: (task) => task.preparation },
                      { id: "stage", label: "研究入口", render: (task) => (
                        <div className="flex flex-wrap items-center gap-2">
                          <ModelReportLink code={task.code} name={task.name} />
                          {task.stage === "baseline" ? <span>已纳入基线研究</span> : null}
                          {task.stage === "research" ? <span>研究准备</span> : null}
                          {task.task_id === "market.regime" ? <Button asChild variant="outline" size="sm" className="w-fit h-auto min-h-9 max-w-full whitespace-normal">
                            <Link href={marketWorkspaces.overview.href}>查看当前市场状态</Link>
                          </Button> : null}
                        </div>
                      ) },
                    ]} /> : <EmptyState title="没有符合筛选条件的预测任务"
                      action={<Button variant="outline" onClick={() => {
                        setPriority("all");
                        setParadigm("all");
                        setFamilyCode("all");
                      }}>重置筛选</Button>} />}
                </CardContent>
              </Card>
              </TabsContent>
              <TabsContent value="review" forceMount hidden={view !== "review"}><PredictionReviewWorkspace token={accessToken} /></TabsContent>
            </Tabs>
          </DetailFlow>}
  </WorkspacePage>;
}
