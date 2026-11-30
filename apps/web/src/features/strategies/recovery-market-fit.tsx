"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useId } from "react";

import { ApiErrorAlert } from "@/components/ui/api-error";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Field, FieldDescription, FieldLabel } from "@/components/ui/field";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { StatusPill, type StatusTone } from "@/components/ui/status-pill";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { marketRegimeDetailHref, marketV5Label, scopedRegimeLabel } from "@/features/market/market-mechanisms";
import { readRecoveryMarketContext } from "@/features/market/market-monitor-client";
import { MetricHistoryButton, type HistorySubject } from "@/features/metrics/metric-history";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import { boardPath, strategyLabel } from "./strategy-board-config";
import { formatPoints, formatSignedPercent } from "./strategy-board-comparison";
import { formatBoardValue } from "./strategy-board-market";
import type { BoardAccess } from "./strategy-board-watch";

type Scope = "D1" | "D2";
type Context = OpenApiSchemas["RecoveryMarketContextRead"];
type Industry = Context["industries"][number];
const dispositions = {
  priority: ["重点研究", "ok"],
  selective: ["选择性研究", "degraded"],
  observe: ["条件观察", "degraded"],
  inactive: ["暂不启用", "neutral"],
  rotation: ["暂不启用，优先行业轮动", "neutral"],
  blocked: ["暂停新增风险", "failed"],
  inapplicable: ["不适用", "neutral"],
} as const satisfies Record<Context["market"]["d1"], readonly [string, StatusTone]>;
const scopes = { D1: "d1", D2: "d2" } as const;

function Fit({ fit }: { fit: keyof typeof dispositions }) {
  const [title, tone] = dispositions[fit];
  return <StatusPill tone={tone}>{title}</StatusPill>;
}

export function RecoveryMarketFit({ access, scope, selected, setSelected }: {
  access: BoardAccess; scope: Scope; selected: string; setSelected: (value: string) => void;
}) {
  const id = useId();
  const context = useQuery({
    queryKey: ["recovery-market-context", access.owner, ""],
    queryFn: ({ signal }) => readRecoveryMarketContext(access.token, "", signal),
    staleTime: 60_000, refetchInterval: 60_000, retry: false,
  });
  const data = context.data;
  const industry = data?.industries.find((row) => row.state.symbol === selected);
  const details = useQuery({
    queryKey: ["recovery-market-context", access.owner, selected, data?.market_date],
    queryFn: ({ signal }) => readRecoveryMarketContext(access.token, selected, signal),
    enabled: scope === "D2" && Boolean(industry && data?.market_date)
      && (data?.market_status === "ok" || data?.market_status === "incomplete"),
    staleTime: 60_000, retry: false,
  });
  const residual = details.data?.market_date === data?.market_date
    ? details.data?.industries.find((row) => row.state.symbol === selected)?.residual10 : undefined;
  const decision = data && (scope === "D2" ? industry?.decision ?? data.market : data.market);
  const scenario = data?.matrix.find((row) => row.code === decision?.scenario);
  const riskOverride = decision?.scenario === "liquidity_crisis";

  return <Card asChild>
    <section id="recovery-market-fit" aria-labelledby={id} className="scroll-mt-24">
      <CardHeader>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <CardTitle asChild><h2 id={id}>当前修复场景</h2></CardTitle>
          <div className="flex flex-wrap gap-1.5">
            <Button asChild variant="outline" size="sm"><Link href={marketRegimeDetailHref}>查看市场判定</Link></Button>
            <Button asChild variant="outline" size="sm"><Link href={boardPath(scope === "D1" ? "D2" : "D1")}>
              {scope === "D1" ? "查看行业修复看板" : "查看宽基修复看板"}
            </Link></Button>
          </div>
        </div>
        <CardDescription>{scope === "D1"
          ? "市场级择时 · 观察沪深 300、中证 500、中证 1000 等宽基的共同修复。候选周期 3～15 个交易日。"
          : "行业级择时与选择 · 观察电子、通信、计算机、医药等行业的独立修复。候选周期 5～20 个交易日。"}</CardDescription>
      </CardHeader>
      <CardContent className="flex min-w-0 flex-col gap-4">
        {context.isPending ? <LoadingState>正在核对收盘市场状态</LoadingState> : context.isError
          ? <ApiErrorAlert error={context.error} onRetry={() => void context.refetch()} />
          : data && decision ? <>
            <Card variant="inset" density="compact">
              <CardContent className="grid gap-2">
                <div className="flex flex-wrap items-center gap-2">
                  <Badge variant="outline">{marketV5Label(data.market_regime)}</Badge>
                  <span className="text-xs text-muted-foreground">{data.market_date ? `${data.market_date} 收盘` : "收盘日待核对"}</span>
                </div>
                <div className="flex flex-wrap items-center gap-2" aria-live="polite">
                  <h3 className="font-semibold">{riskOverride ? "系统性风控已触发" : scenario?.label ?? "修复场景待核对"}</h3>
                  <Fit fit={decision[scopes[scope]]} />
                </div>
                <p className="text-sm text-muted-foreground">{decision.reason}</p>
                {decision[scopes[scope]] === "rotation" ? <Button asChild size="sm" variant="outline" className="w-fit">
                  <Link href={boardPath("B1")}>查看行业 ETF 轮动</Link>
                </Button> : null}
              </CardContent>
            </Card>
            {scope === "D2" ? <>
              {data.industries.length ? <Field className="sm:max-w-sm">
                <FieldLabel htmlFor={`${id}-industry`}>查看行业场景</FieldLabel>
                <Select value={industry ? selected : "all-a"} onValueChange={(value) => setSelected(value === "all-a" ? "" : value)}>
                  <SelectTrigger id={`${id}-industry`} aria-describedby={`${id}-review`} className="w-full">
                    <SelectValue placeholder="选择申万一级行业" />
                  </SelectTrigger>
                  <SelectContent><SelectGroup>
                    <SelectItem value="all-a">全 A 市场参照</SelectItem>
                    {data.industries.map(({ state }) => <SelectItem key={state.symbol} value={state.symbol}>{state.name}</SelectItem>)}
                  </SelectGroup></SelectContent>
                </Select>
                <FieldDescription id={`${id}-review`}>须独立复核产业和盈利预期。确认长期恶化时否决新增机会。</FieldDescription>
              </Field> : <EmptyState title="暂无同日行业截面" />}
              {industry ? <IndustryContext industry={industry} day={data.market_date} residual={residual}
                residualPending={details.isFetching} /> : null}
            </> : null}
            <details className="min-w-0 border-t pt-3">
              <summary className="cursor-pointer text-sm font-medium">查看八种市场环境的适配矩阵</summary>
              <Table aria-label="宽基与行业修复适配矩阵" scrollLabel="修复适配矩阵横向滚动区" className="mt-2 min-w-[40rem]">
                <TableHeader><TableRow>
                  <TableHead scope="col">市场环境</TableHead><TableHead scope="col">{strategyLabel("D1")}</TableHead>
                  <TableHead scope="col">{strategyLabel("D2")}</TableHead><TableHead scope="col">判定依据</TableHead>
                </TableRow></TableHeader>
                <TableBody>{data.matrix.map((row) => <TableRow key={row.code} data-state={scenario?.code === row.code ? "selected" : undefined}>
                  <TableHead scope="row" className="h-auto whitespace-normal py-2.5 font-medium text-foreground">
                    {row.label}{scenario?.code === row.code ? <span className="mt-1 block text-xs text-primary">
                      {riskOverride ? "按此场景处理" : "当前场景"}
                    </span> : null}
                  </TableHead>
                  <TableCell><Fit fit={row.d1} /></TableCell><TableCell><Fit fit={row.d2} /></TableCell>
                  <TableCell className="max-w-72 text-sm text-muted-foreground">{row.evidence}</TableCell>
                </TableRow>)}</TableBody>
              </Table>
            </details>
            <p className="text-xs text-muted-foreground">场景阈值为研究基线。新增机会须通过修复确认、策略资格与独立风控。</p>
          </> : null}
      </CardContent>
    </section>
  </Card>;
}

function IndustryContext({ industry, day, residual, residualPending }: {
  industry: Industry; day: string | null; residual?: number | null; residualPending: boolean;
}) {
  const { state } = industry;
  const subject: HistorySubject = { scope: "sector", name: state.name, symbol: state.symbol, asOf: day ?? undefined };
  const metrics = [
    { key: "absolute20", label: "20 日绝对收益", value: state.absolute_return20, unit: "percent", format: formatSignedPercent },
    { key: "aboveMa20", label: "成分股 20 日广度", value: state.rules?.M5?.breadth?.observed, unit: "percent", format: (value: number) => formatBoardValue(value, "percent") },
    { key: "breadthChange5", label: "广度五日变化", value: state.rules?.M4?.breadth_repair?.observed, unit: "points", format: formatPoints },
    { key: "relativeLog20", label: "20 日相对强度", value: state.relative_log_return20, unit: "percent", format: formatSignedPercent },
  ] as const;
  return <Card variant="flat" density="compact">
    <CardContent className="grid gap-2.5">
      <div className="flex flex-wrap items-center gap-1.5">
        <h4 className="text-sm font-semibold">{state.name}</h4>
        {state.labels.map((label) => <Badge key={label} variant="outline">{scopedRegimeLabel(label, "industry")}</Badge>)}
      </div>
      <dl className="grid grid-cols-2 gap-2.5 sm:grid-cols-3 lg:grid-cols-5">
        {metrics.map(({ value, format, key, label, unit }) => <div key={key} className="min-w-0">
          <dt className="text-xs text-muted-foreground">{label}</dt>
          <dd className="font-medium tabular-nums"><MetricHistoryButton subject={subject} metric={{ key, label, unit }}>
            {value == null ? "暂无数据" : format(value)}
          </MetricHistoryButton></dd>
        </div>)}
        <div className="min-w-0">
          <dt className="text-xs text-muted-foreground">行业 10 日残差收益</dt>
          <dd className="font-medium tabular-nums"><MetricHistoryButton subject={subject}
            metric={{ key: "residual10", label: "行业 10 日残差收益", unit: "percent" }}>
            {residualPending ? "正在计算" : residual == null ? "暂无数据" : formatSignedPercent(residual)}
          </MetricHistoryButton></dd>
        </div>
      </dl>
      <p className="text-xs text-muted-foreground">残差以中证全指为基准，用形成期之前 120 个交易日拟合行业对市场的敏感度。</p>
    </CardContent>
  </Card>;
}
