"use client";

import { useMutation } from "@tanstack/react-query";
import { Download, FlaskConical } from "lucide-react";
import dynamic from "next/dynamic";
import { type FormEvent, useMemo, useState } from "react";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldDescription, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { TableCell, TableHead, TableRow } from "@/components/ui/table";
import { DataTable } from "@/components/ui/data-table";
import { Tabs, TabsContent } from "@/components/ui/tabs";
import { useSession } from "@/features/auth/session-context";
import { getJson, postJson } from "@/lib/api/core";
import { cn } from "@/lib/utils";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import { formatMarketNumber, formatMarketPercent, marketStrategyNames } from "./market-monitor-client";
import { MarketWorkspaceTabs } from "./market-workspace-layout";

const BacktestChart = dynamic(() => import("./market-breadth-chart").then(module => module.MarketBreadthChart), {
  ssr: false, loading: () => <LoadingState>正在加载累计收益图…</LoadingState>,
});
const emptyBenchmark = { name: "", values: [] };
const noDateSelection = () => {};
const experimentName = {
  A: "固定策略", B: "均线过滤", C: "趋势与广度", D: "多维环境", E: "多策略路由与风险否决",
};
const colors = { A: "#64748b", B: "#2563eb", C: "#0d9488", D: "#c2410c", E: "#9333ea" };
const verdictName = { baseline: "基准", insufficient: "样本不足", unstable: "改善未稳定", supported: "观察到稳定改善" };
const variantName: Record<number, string> = { "-1": "宽松", 0: "基准参数", 1: "严格" };
type Result = OpenApiSchemas["MarketValidationRead"];
type Metric = OpenApiSchemas["MarketValidationMetricsRead"];
type Settings = Omit<OpenApiSchemas["MarketValidationRequest"], "evidence" | "baseline">;
type NumericField = { key: keyof Settings; label: string; value: number; min: number; max: number; step: number };
const windows: NumericField[] = [
  { key: "train_sessions", label: "训练窗口（交易日）", value: 120, min: 20, max: 400, step: 1 },
  { key: "test_sessions", label: "样本外窗口（交易日）", value: 40, min: 10, max: 250, step: 1 },
  { key: "gap_sessions", label: "隔离期（交易日）", value: 1, min: 1, max: 30, step: 1 },
];
const costs: NumericField[] = [
  { key: "initial_cash", label: "起始资金（元）", value: 500000, min: 1000, max: 1e9, step: 1 },
  { key: "commission_rate", label: "佣金费率", value: 0.0003, min: 0, max: 0.05, step: 0.0001 },
  { key: "minimum_commission", label: "最低佣金（元）", value: 5, min: 0, max: 100, step: 0.01 },
  { key: "sell_tax_rate", label: "卖出税率", value: 0.0005, min: 0, max: 0.05, step: 0.0001 },
  { key: "slippage_bps", label: "滑点（基点）", value: 5, min: 0, max: 500, step: 0.01 },
  { key: "participation", label: "集合竞价成交量参与比例", value: 0.1, min: 0.001, max: 1, step: 0.001 },
  { key: "good_day_return", label: "优质行情收益门槛", value: 0.01, min: 0.001, max: 0.999, step: 0.001 },
];

function saveJson(filename: string, data: unknown) {
  const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1_000);
}

function NumericFields({ fields, disabled }: { fields: NumericField[]; disabled: boolean }) {
  return fields.map(({ key, label, value, min, max, step }) => <Field key={key}>
    <FieldLabel htmlFor={`validation-${key}`}>{label}</FieldLabel>
    <Input id={`validation-${key}`} name={key} type="number" defaultValue={value} min={min} max={max}
      step={step} required disabled={disabled} />
  </Field>);
}

export function MarketValidationWorkspace() {
  const { accessToken, user } = useSession();
  const [baseline, setBaseline] = useState<Result["configuration"]["baseline"]>("A");
  const [file, setFile] = useState<File>();
  const [localError, setLocalError] = useState("");
  const [lastResult, setLastResult] = useState<Result>();
  const study = useMutation({
    mutationFn: async ({ input, settings, baseline }: {
      input: File; settings: Record<string, number>; baseline: Result["configuration"]["baseline"];
    }) => {
      let evidence: unknown;
      try {
        evidence = JSON.parse(await input.text());
      } catch {
        throw new Error("无法解析文件，请选择 UTF-8 编码的 JSON。");
      }
      return postJson<Result, unknown>("/api/v1/market-monitor/environment/validation", { evidence, baseline, ...settings }, accessToken ?? undefined);
    },
    onSuccess: setLastResult,
  });
  const schema = useMutation({
    mutationFn: () => getJson<Record<string, unknown>>("/api/v1/market-monitor/environment/validation/schema", accessToken ?? undefined),
    onSuccess: (value) => saveJson("market-validation-input.schema.json", value),
  });
  const canRun = Boolean(user?.roles.some(role => role === "admin" || role === "researcher"));

  const run = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!file || study.isPending || !canRun) return;
    setLocalError("");
    if (file.size > 12 * 1024 * 1024) {
      setLocalError("固定实验文件不得超过 12 MB。");
      return;
    }
    const values = new FormData(event.currentTarget);
    const settings = Object.fromEntries([...windows, ...costs].map(({ key }) => [key, Number(values.get(key))]));
    study.mutate({ input: file, baseline, settings });
  };

  return <div className="grid min-w-0 items-start gap-4 xl:grid-cols-[minmax(17rem,21rem)_minmax(0,1fr)]">
      <Card className="min-w-0 shadow-none">
        <CardHeader className="flex-row flex-wrap items-center justify-between gap-2 border-b px-4 py-3">
          <CardTitle asChild className="text-base"><h2 id="market-validation-form">滚动样本外实验</h2></CardTitle>
          <Button variant="ghost" size="sm" disabled={!canRun || schema.isPending} onClick={() => schema.mutate()}>
            <Download aria-hidden="true" />输入规范
          </Button>
        </CardHeader>
        <CardContent className="px-4 py-4">
          {!canRun ? <EmptyState title="需要研究员或管理员权限" /> :
            <form onSubmit={run} aria-labelledby="market-validation-form" className="flex flex-col gap-4">
              <FieldGroup className="grid gap-3 sm:grid-cols-2 xl:grid-cols-1">
                <Field className="sm:col-span-2 xl:col-span-1">
                  <FieldLabel htmlFor="market-validation-file">固定实验文件</FieldLabel>
                  <Input id="market-validation-file" type="file" accept="application/json,.json" required
                    disabled={study.isPending} aria-describedby="market-validation-file-help"
                    onChange={event => {
                      setFile(event.target.files?.[0]);
                      setLastResult(undefined);
                      setLocalError("");
                      study.reset();
                    }} />
                  <FieldDescription id="market-validation-file-help">
                    JSON，最大 12 MB。需包含时点股票池、收盘证据、各策略目标和开盘成交约束。
                    撮合覆盖沪深主板与创业板普通 A 股。
                  </FieldDescription>
                </Field>
                <NumericFields fields={windows} disabled={study.isPending} />
              </FieldGroup>
              <FieldGroup className="max-w-sm">
                <Field>
                  <FieldLabel htmlFor="market-validation-baseline">基准策略</FieldLabel>
                  <Select value={baseline} disabled={study.isPending}
                    onValueChange={value => setBaseline(value as typeof baseline)}>
                    <SelectTrigger id="market-validation-baseline"><SelectValue /></SelectTrigger>
                    <SelectContent>
                      <SelectGroup>{Object.entries(marketStrategyNames).map(([code, name]) =>
                        <SelectItem key={code} value={code}>{code} · {name}</SelectItem>)}</SelectGroup>
                    </SelectContent>
                  </Select>
                </Field>
              </FieldGroup>
              <details>
                <summary className="cursor-pointer text-sm">成交成本与比较口径</summary>
                <FieldGroup className="mt-3 grid gap-3 sm:grid-cols-2">
                  <NumericFields fields={costs} disabled={study.isPending} />
                </FieldGroup>
              </details>
              <Button type="submit" disabled={!file || study.isPending}><FlaskConical aria-hidden="true" />
                {study.isPending ? "正在运行…" : "运行五组对照实验"}
              </Button>
              {localError || study.error || schema.error ? <Alert variant="destructive">
                <AlertDescription>{localError || study.error?.message || schema.error?.message}</AlertDescription>
              </Alert> : null}
            </form>}
        </CardContent>
      </Card>
      <div className="grid min-w-0 gap-3">
        {study.isPending ? <Card role="status" className="shadow-none">
          <CardContent><LoadingState>
            {lastResult ? "正在运行新实验，下方保留上次结果。" : "正在读取证据并运行样本外撮合…"}
          </LoadingState></CardContent>
        </Card> : null}
        {lastResult ? <>
          {study.isError ? <p className="text-sm text-muted-foreground">本次运行失败，下方为上次成功结果。</p> : null}
          <ValidationResult key={lastResult.input_sha256} data={lastResult} />
        </> : !study.isPending ? <Card className="shadow-none">
          <CardContent><EmptyState title="暂无样本外对照结果">
            {canRun ? "选择固定实验文件并运行，查看累计收益、风险指标和参数敏感性。" : undefined}
          </EmptyState></CardContent>
        </Card> : null}
      </div>
  </div>;
}

const metricColumns: { key: keyof Metric; label: string; format?: (value: number | null) => string }[] = [
  { key: "net_return", label: "净收益", format: formatMarketPercent },
  { key: "max_drawdown", label: "最大回撤", format: formatMarketPercent },
  { key: "sharpe", label: "Sharpe" },
  { key: "calmar", label: "Calmar" },
  { key: "longest_loss_streak", label: "最长连续亏损（日）" },
  { key: "switches", label: "切换次数" },
  { key: "switch_rate", label: "策略日切换率", format: formatMarketPercent },
  { key: "unfilled_rate", label: "未成交订单率", format: formatMarketPercent },
  { key: "unproductive_trade_rate", label: "无收益交易日率", format: formatMarketPercent },
  { key: "missed_good_days", label: "优质行情遗漏率", format: formatMarketPercent },
  { key: "average_cash", label: "平均现金占比", format: formatMarketPercent },
  { key: "return_per_exposure", label: "净收益 / 平均仓位", format: formatMarketPercent },
  { key: "fees_cny", label: "佣金和税费（元）" },
  { key: "filled_orders", label: "实际成交笔数" },
  { key: "unresolved_days", label: "净值缺失日" },
];

const resultViews = [
  { value: "performance", label: "绩效对照" },
  { value: "windows", label: "窗口与参数" },
  { value: "methodology", label: "数据与口径" },
] as const;
const primaryMetrics = new Set<keyof Metric>(["net_return", "max_drawdown", "sharpe", "calmar", "switch_rate", "missed_good_days"]);

function ValidationResult({ data }: { data: Result }) {
  const baseline = data.experiments.find((row) => row.verdict === "baseline");
  const [selected, setSelected] = useState<keyof typeof experimentName>(
    () => data.experiments.find((row) => row.verdict === "supported")?.code ?? "E",
  );
  const [allMetrics, setAllMetrics] = useState(false);
  const experiment = data.experiments.find(row => row.code === selected);
  const supported = data.experiments.filter((row) => row.verdict === "supported").length;
  const chart = useMemo(() => ({
    dates: data.experiments[0]?.curve.map(point => point.trade_date) ?? [],
    lines: data.experiments.map(row => ({
      name: `${row.code} ${experimentName[row.code]}`, color: colors[row.code], unit: "%" as const,
      values: row.curve.map(point => point.net_value == null ? null : 100 * (point.net_value - 1)),
    })),
  }), [data.experiments]);
  const displayMetrics = allMetrics ? metricColumns : metricColumns.filter(({ key }) => primaryMetrics.has(key));
  const hasCurve = chart.lines.some(({ values }) => values.some((value) => value !== null));

  return <section className="min-w-0" aria-labelledby="market-validation-result">
    <Card className="min-w-0 shadow-none">
      <CardHeader className="flex-row flex-wrap items-center justify-between gap-3 px-4 py-3">
        <div className="grid gap-1">
          <CardTitle asChild className="text-base"><h2 id="market-validation-result">样本外对照结果</h2></CardTitle>
        </div>
        <Button variant="outline" size="sm" onClick={() => saveJson(`market-validation-${data.input_sha256.slice(0, 12)}.json`, data)}>
          <Download aria-hidden="true" />导出结果
        </Button>
      </CardHeader>
      <dl aria-label="验证摘要" className="grid grid-cols-2 gap-x-4 gap-y-2 border-y bg-muted/35 px-4 py-3 text-xs sm:grid-cols-4">
        {[
          ["对照基准", baseline ? `${baseline.code} · ${experimentName[baseline.code]}` : "—"],
          ["稳定改善", `${supported} / ${data.experiments.length - Number(Boolean(baseline))} 组`],
          ["样本外窗口", `${data.experiments[0]?.windows.length ?? 0} 个`],
          ["风险否决", `${data.risk_veto_days} 日`],
        ].map(([label, value]) => <div key={label} className="grid gap-0.5">
          <dt className="text-muted-foreground">{label}</dt><dd className="text-sm font-medium tabular-nums">{value}</dd>
        </div>)}
        {data.excluded_tail ? <div className="col-span-full text-muted-foreground">
          <dt className="inline">未满一窗：</dt><dd className="inline tabular-nums">尾部 {data.excluded_tail} 日</dd>
        </div> : null}
      </dl>
      <Tabs defaultValue="performance" activationMode="manual" className="min-w-0">
        <div className="px-4"><MarketWorkspaceTabs label="样本外结果视图" views={resultViews} /></div>
        <TabsContent value="performance" className="mt-0 min-w-0 gap-4 py-4 data-[state=active]:grid">
          <div className="px-4">
            {hasCurve ? <BacktestChart dates={chart.dates} lines={chart.lines} benchmark={emptyBenchmark} fixedRatio={false}
              separateChange={false} onDate={noDateSelection} axisName="累计收益" ariaLabel="五组实验样本外累计收益图" /> :
              <EmptyState title="本次实验暂无可绘制的样本外净值" />}
          </div>
          <div className="flex flex-wrap items-center justify-between gap-2 px-4">
            <h3 className="text-sm font-semibold">样本外指标</h3>
            <div role="group" aria-label="验证指标范围" className="flex gap-1 rounded-md bg-muted p-0.5">
              <Button type="button" variant={allMetrics ? "ghost" : "secondary"} size="sm"
                aria-pressed={!allMetrics} onClick={() => setAllMetrics(false)}>核心指标</Button>
              <Button type="button" variant={allMetrics ? "secondary" : "ghost"} size="sm"
                aria-pressed={allMetrics} onClick={() => setAllMetrics(true)}>全部指标</Button>
            </div>
          </div>
          <DataTable key={String(allMetrics)} aria-label="五组样本外指标对照" className="min-w-[46rem]" rows={data.experiments}
            columns={[
              { label: "实验", value: row => row.code, className: "sticky left-0 z-[1] border-r bg-muted" },
              { label: "样本外判断", value: row => verdictName[row.verdict] },
              ...displayMetrics.map(({ key, label }) => ({
                label, value: (row: (typeof data.experiments)[number]) => row.metrics[key], className: "whitespace-nowrap text-right",
              })),
            ]}>
            {shown => shown.map(row => <TableRow key={row.code}>
              <TableHead scope="row" className={cn("sticky left-0 z-[1] whitespace-nowrap border-r bg-card", row === baseline && "text-primary")}>
                {row.code} · {experimentName[row.code]}{row === baseline ? <span className="sr-only">（基准）</span> : null}
              </TableHead>
              <TableCell className="whitespace-nowrap">
                <Badge variant={row.verdict === "supported" ? "default" : "outline"}>{verdictName[row.verdict]}</Badge>
              </TableCell>
              {displayMetrics.map(({ key, format = formatMarketNumber }) => <TableCell key={key} className="whitespace-nowrap text-right tabular-nums">
                {key === "switches" || key === "filled_orders" || key === "unresolved_days" || key === "longest_loss_streak"
                  ? row.metrics[key]?.toLocaleString("zh-CN") ?? "—" : format(row.metrics[key])}
              </TableCell>)}
            </TableRow>)}
          </DataTable>
        </TabsContent>
        <TabsContent value="methodology" className="mt-0 p-4">
          <div className="grid gap-3 text-sm text-muted-foreground">
            <p>训练只使用隔离期之前的账户结果选择参数。样本外持仓跨窗口延续，交易在形成信号后的下一交易日开盘。</p>
            <p>风险否决将下一次目标设为空仓。无法卖出的持仓按实际交易约束保留。</p>
            <p>无收益交易日率表示有成交且当日净收益不为正的日期占比。优质行情遗漏率表示基准达收益门槛而实验期末为空仓的日期比例。</p>
            <p>至少三个样本外窗口，且整体与至少三分之二窗口同时提高净收益、降低回撤，所有预设邻域方向一致时，标为观察到稳定改善。</p>
            <p className="break-all">输入摘要 {data.input_sha256}。实验文件由研究方固定来源，来源摘要随结果导出。</p>
          </div>
        </TabsContent>
        <TabsContent value="windows" className="mt-0 min-w-0 gap-3 py-4 data-[state=active]:grid">
          <div className="flex flex-wrap items-center justify-between gap-2 px-4">
            <h3 className="text-sm font-semibold">滚动窗口与参数敏感性</h3>
            <Select value={selected} onValueChange={value => setSelected(value as typeof selected)}>
              <SelectTrigger className="w-60" aria-label="选择实验查看窗口明细"><SelectValue /></SelectTrigger>
              <SelectContent><SelectGroup>{Object.entries(experimentName).map(([code, name]) =>
                <SelectItem key={code} value={code}>{code} · {name}</SelectItem>)}</SelectGroup></SelectContent>
            </Select>
          </div>
          <DataTable aria-label="滚动样本外窗口" rows={experiment?.windows ?? []} pageSize={15} initialSort={{ column: 1, direction: "ascending" }} resetKey={selected}
            columns={[
              { label: "训练区间", value: r => r.train_start },
              { label: "样本外区间", value: r => r.test_start },
              { label: "训练选定参数", value: r => variantName[r.selected] },
              { label: "净收益", value: r => r.metrics.net_return },
              { label: "最大回撤", value: r => r.metrics.max_drawdown },
            ]}>
            {(shown) => shown.map(row => <TableRow key={row.test_start} className="whitespace-nowrap tabular-nums">
                <TableCell>{row.train_start} – {row.train_end}</TableCell>
                <TableCell>{row.test_start} – {row.test_end}</TableCell>
                <TableCell>{selected === "A" ? "固定" : variantName[row.selected] ?? "—"}</TableCell>
                <TableCell>{formatMarketPercent(row.metrics.net_return)}</TableCell>
                <TableCell>{formatMarketPercent(row.metrics.max_drawdown)}</TableCell>
              </TableRow>)}
          </DataTable>
          {experiment?.sensitivity.length ? <DataTable aria-label="预设参数敏感性" rows={experiment.sensitivity}
            columns={[
              { label: "固定参数", value: r => variantName[r.variant] },
              { label: "净收益", value: r => r.metrics.net_return },
              { label: "最大回撤", value: r => r.metrics.max_drawdown },
            ]}>
            {(shown) => shown.map(row => <TableRow key={row.variant} className="tabular-nums">
                <TableCell>{variantName[row.variant]}</TableCell>
                <TableCell>{formatMarketPercent(row.metrics.net_return)}</TableCell>
                <TableCell>{formatMarketPercent(row.metrics.max_drawdown)}</TableCell>
              </TableRow>)}
          </DataTable> : null}
        </TabsContent>
      </Tabs>
    </Card>
  </section>;
}
