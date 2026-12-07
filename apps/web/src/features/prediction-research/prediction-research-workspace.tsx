"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";

import { marketWorkspaces } from "@/components/layout/main-navigation";
import { PageHeader } from "@/components/layout/page-header";
import { PageStack } from "@/components/layout/page-layout";
import { PageSectionLinks } from "@/components/layout/page-section-links";
import { WorkspaceBoardTable } from "@/components/layout/workspace-board-table";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { LoadingState } from "@/components/ui/feedback-state";
import { FieldGroup } from "@/components/ui/field";
import { SelectField } from "@/components/ui/select-field";
import { LoginRequiredState } from "@/features/auth/login-required-state";
import { useSession } from "@/features/auth/session-context";
import { EXPERIMENTS_PATH } from "@/lib/api/model-experiments";
import {
  fetchPredictionCatalog, INDUSTRY_STOCK_RANKING_PATH, predictionCatalogKey,
  STOCK_RANKING_PATH, STOCK_RETURN_FORECAST_PATH, STOCK_RISK_FORECAST_PATH, type PredictionTask,
} from "@/lib/api/prediction-research";

import { INDUSTRY_FORECAST_ANCHOR, IndustryForecastWorkspace } from "./industry-forecast-workspace";
import { INDUSTRY_RANKING_ANCHOR, IndustryRankingWorkspace } from "./industry-ranking-workspace";
import { MARKET_DIRECTION_ANCHOR, MarketDirectionWorkspace } from "./market-direction-workspace";
import { MARKET_FORECAST_ANCHOR, MarketForecastWorkspace } from "./market-forecast-workspace";
import { MARKET_RISK_ANCHOR, MarketRiskWorkspace } from "./market-risk-workspace";
import { ModelPublicationBoard } from "./model-publication-board";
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

export function PredictionResearchWorkspace() {
  const { accessToken, user } = useSession();
  const [priority, setPriority] = useState("all");
  const [paradigm, setParadigm] = useState("all");
  const query = useQuery({
    queryKey: predictionCatalogKey(user?.id ?? ""),
    queryFn: ({ signal }) => fetchPredictionCatalog(accessToken!, signal),
    enabled: Boolean(accessToken && user),
    retry: false,
  });
  const families = query.data?.map((family) => ({
    ...family,
    tasks: family.tasks.filter((task) =>
      (priority === "all" || task.priority === priority)
      && (paradigm === "all" || task.paradigms.some((use) => use.paradigm === paradigm)),
    ),
  }));
  return <PageStack>
    <PageHeader title="研究决策中心"
      description="时间序列预测估计未来收益、方向和风险，横截面预测比较同一时点的相对机会。"
      actionItems={[
        { href: "/quant/factors", label: "查看因子目录", variant: "outline" },
        { href: EXPERIMENTS_PATH, label: "查看历史实验", variant: "outline" },
      ]} />
    {!accessToken || !user ? <LoginRequiredState>登录后查看模型目录和本人的预测结果。</LoginRequiredState>
      : query.isPending ? <LoadingState>正在读取模型任务目录</LoadingState>
        : query.isError ? <ApiErrorAlert error={query.error} onRetry={() => void query.refetch()} />
          : <>
            <ModelPublicationBoard token={accessToken} owner={user.id} tasks={query.data.flatMap((family) => family.tasks)} />
            <PageSectionLinks label="预测结果" items={[
              { href: `#${MARKET_DIRECTION_ANCHOR}`, label: "查看市场上涨概率" },
              { href: `#${MARKET_FORECAST_ANCHOR}`, label: "查看市场收益预测" },
              { href: `#${MARKET_RISK_ANCHOR}`, label: "查看市场风险预测" },
              { href: `#${INDUSTRY_FORECAST_ANCHOR}`, label: "查看行业收益预测" },
              { href: `#${INDUSTRY_RANKING_ANCHOR}`, label: "查看行业排序研究" },
              { href: STOCK_RANKING_PATH, label: "查看全市场选股" },
              { href: INDUSTRY_STOCK_RANKING_PATH, label: "查看行业内选股" },
              { href: STOCK_RETURN_FORECAST_PATH, label: "查看个股绝对收益预测" },
              { href: STOCK_RISK_FORECAST_PATH, label: "查看个股下行风险预测" },
            ]} />
            <Card>
              <CardContent>
                <FieldGroup layout="filters">
                  <SelectField label="研究优先级" options={priorities} value={priority} onChange={setPriority} />
                  <SelectField label="预测范式" options={paradigms} value={paradigm} onChange={setParadigm} />
                </FieldGroup>
              </CardContent>
            </Card>
            {families?.filter((family) => family.tasks.length > 0).map((family) => (
              <Card key={family.code}>
                <CardHeader>
                  <CardTitle>{family.name}</CardTitle>
                </CardHeader>
                <CardContent>
                  <WorkspaceBoardTable label={family.name} rows={family.tasks} rowKey={(task) => task.task_id}
                    columns={[
                      { id: "name", label: "预测任务", render: (task) => `${task.code} · ${task.name}` },
                      { id: "priority", label: "优先级", render: (task) => task.priority },
                      { id: "paradigm", label: "预测范式", render: (task) => (
                        <div className="grid gap-1">
                          {task.paradigms.map((use) => (
                            <span key={use.paradigm}>{paradigms[use.paradigm]} · {paradigmRoles[use.role]}</span>
                          ))}
                        </div>
                      ) },
                      { id: "scope", label: "对象", render: (task) => scopes[task.scope] },
                      { id: "level", label: "研究层级", render: (task) => `L${task.research_level}` },
                      { id: "target", label: "目标", render: (task) => task.target },
                      { id: "horizon", label: "预测周期（交易日）", render: (task) => task.horizons.join("、") || "—" },
                      { id: "factors", label: "候选因子类别", render: (task) => task.factor_categories.join("、") || "—" },
                      { id: "stage", label: "研究入口", render: (task) => (
                        <div className="grid min-w-44 gap-1 whitespace-normal">
                          {task.task_id === "security.stock.return" ? <Button asChild variant="link" className="h-auto w-fit px-0">
                            <Link href={STOCK_RETURN_FORECAST_PATH}>查看个股绝对收益研究</Link>
                          </Button> : null}
                          {task.task_id === "opportunity.downside" ? <Button asChild variant="link" className="h-auto w-fit px-0">
                            <Link href={STOCK_RISK_FORECAST_PATH}>查看个股下行风险研究</Link>
                          </Button> : null}
                          {task.stage === "baseline" ? <span>已纳入基线研究</span> : null}
                          {task.stage === "forecast" ? <Button asChild variant="link" className="h-auto w-fit px-0">
                            {task.task_id === "market.return"
                              ? <a href={`#${MARKET_FORECAST_ANCHOR}`}>查看市场预测</a>
                              : task.task_id === "market.direction"
                                ? <a href={`#${MARKET_DIRECTION_ANCHOR}`}>查看市场上涨概率</a>
                                : task.task_id === "market.risk"
                                ? <a href={`#${MARKET_RISK_ANCHOR}`}>查看风险预测</a>
                                : task.task_id === "group.industry.rank"
                                  ? <a href={`#${INDUSTRY_RANKING_ANCHOR}`}>查看行业排序</a>
                                  : task.task_id === "security.stock.rank"
                                    ? <Link href={STOCK_RANKING_PATH}>查看全市场选股研究</Link>
                                    : task.task_id === "security.industry.rank"
                                      ? <Link href={INDUSTRY_STOCK_RANKING_PATH}>查看行业内选股研究</Link>
                                      : <a href={`#${INDUSTRY_FORECAST_ANCHOR}`}>查看行业收益</a>}
                          </Button> : null}
                          {task.stage === "research" ? <span>研究准备</span> : null}
                          {task.task_id === "market.regime" ? <Button asChild variant="link" className="h-auto w-fit px-0">
                            <Link href={marketWorkspaces.overview.href}>查看当前市场状态</Link>
                          </Button> : null}
                          <span className="text-xs text-muted-foreground">{task.preparation}</span>
                        </div>
                      ) },
                    ]} />
                </CardContent>
              </Card>
            ))}
            <MarketDirectionWorkspace token={accessToken} owner={user.id} />
            <MarketForecastWorkspace token={accessToken} owner={user.id} />
            <MarketRiskWorkspace token={accessToken} owner={user.id} />
            <IndustryForecastWorkspace token={accessToken} owner={user.id} />
            <IndustryRankingWorkspace token={accessToken} owner={user.id} />
            <PredictionReviewWorkspace token={accessToken} />
          </>}
  </PageStack>;
}
