"use client";

import { FormEvent, useState } from "react";
import Link from "next/link";

import { EvidenceList } from "@/components/layout/evidence-list";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { DatePicker } from "@/components/ui/date-picker";
import { EmptyActionGroup, EmptyState } from "@/components/ui/feedback-state";
import { Field, FieldDescription, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { StatusPill } from "@/components/ui/status-pill";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Textarea } from "@/components/ui/textarea";
import {
  createPythonBacktest,
  createPythonParameterScan,
  createPythonStrategy,
  runDataJob,
} from "@/lib/api-client";
import type { BacktestRunRead } from "@/types/backtest";
import type {
  PythonBacktestParameterScanRead,
  PythonBacktestRunRead,
} from "@/types/backtest";
import type { StrategyRead, StrategyRunRead } from "@/types/strategy";

import {
  formatDateTime,
  formatPercent,
  metricText,
  runStatusText,
  runTypeText,
  symbolsText,
} from "./research-format";
import { ResearchMetric, ResearchSection } from "./research-workspace-frame";

type ResearchStrategyPanelProps = {
  accessToken: string;
  strategies: StrategyRead[];
  selectedStrategyCode: string;
  selectedMarketCode: string;
  selectedSymbol: string;
  runs: StrategyRunRead[];
  backtests: BacktestRunRead[];
};

const researchDataHref = "/data/items?dataset=cn_a_daily_bars";
const defaultPythonStrategyDataItems = ["cn_a_daily_bars", "llm_announcement_factors"];
const defaultPythonParameters = { lookback: 2, target_weight: 1 };
const defaultPythonParameterGrid = { target_weight: [0.3, 0.6, 1] };

export function ResearchStrategyPanel({
  accessToken,
  strategies,
  selectedStrategyCode,
  selectedMarketCode,
  selectedSymbol,
  runs,
  backtests,
}: ResearchStrategyPanelProps) {
  const [pythonCode, setPythonCode] = useState(() => defaultPythonStrategyCode(selectedSymbol));
  const [pythonStrategyCode, setPythonStrategyCode] = useState("python_research_strategy");
  const [pythonStrategyName, setPythonStrategyName] = useState("Python 研究策略");
  const [pythonStrategyVersion, setPythonStrategyVersion] = useState("v1");
  const [dataItemsInput, setDataItemsInput] = useState(
    defaultPythonStrategyDataItems.join("\n"),
  );
  const [pythonParametersInput, setPythonParametersInput] = useState(() =>
    JSON.stringify(defaultPythonParameters, null, 2),
  );
  const [pythonParameterGridInput, setPythonParameterGridInput] = useState(() =>
    JSON.stringify(defaultPythonParameterGrid, null, 2),
  );
  const [pythonScanSortMetric, setPythonScanSortMetric] = useState("total_return");
  const [market, setMarket] = useState(selectedMarketCode || "CN");
  const [symbols, setSymbols] = useState(selectedSymbol || "600000.SS");
  const [startDate, setStartDate] = useState("2026-01-01");
  const [endDate, setEndDate] = useState("2026-05-15");
  const [initialCash, setInitialCash] = useState("100000");
  const [isRunningPythonBacktest, setIsRunningPythonBacktest] = useState(false);
  const [pythonBacktestResult, setPythonBacktestResult] =
    useState<PythonBacktestRunRead | null>(null);
  const [pythonParameterScanResult, setPythonParameterScanResult] =
    useState<PythonBacktestParameterScanRead | null>(null);
  const [savedPythonStrategy, setSavedPythonStrategy] = useState<StrategyRead | null>(null);
  const [pythonBacktestError, setPythonBacktestError] = useState<string | null>(null);
  const [dataDependencySyncMessage, setDataDependencySyncMessage] = useState<string | null>(null);
  const [dataDependencySyncError, setDataDependencySyncError] = useState<string | null>(null);
  const [syncingDataItemCode, setSyncingDataItemCode] = useState<string | null>(null);
  const [isSavingPythonStrategy, setIsSavingPythonStrategy] = useState(false);
  const [isScanningPythonParameters, setIsScanningPythonParameters] = useState(false);
  const activeResearchOperation = isRunningPythonBacktest
    ? "Python 回测正在运行"
    : isSavingPythonStrategy
      ? "策略版本正在保存"
      : isScanningPythonParameters
        ? "参数扫描正在运行"
        : syncingDataItemCode
          ? "数据依赖正在同步"
          : null;
  const isResearchOperationRunning = activeResearchOperation !== null;
  const selectedStrategy =
    strategies.find((strategy) => strategy.code === selectedStrategyCode) ?? strategies[0] ?? null;
  const selectedStrategyBacktests = selectedStrategy
    ? backtests.filter((run) => run.strategy_code === selectedStrategy.code)
    : backtests;
  const visibleBacktests =
    selectedStrategyBacktests.length > 0 ? selectedStrategyBacktests : backtests;
  const pythonStrategyDataItems = parsePythonStrategyDataItems(dataItemsInput);

  async function runPythonBacktest() {
    const parsedSymbols = parseSymbolInput(symbols);
    if (!parsedSymbols.length) {
      setPythonBacktestError("请至少填写一个回测标的。");
      return;
    }
    if (!pythonStrategyDataItems.length) {
      setPythonBacktestError("请至少填写一个依赖数据项。");
      return;
    }
    const parsedParameters = parseJsonObject(pythonParametersInput, "策略参数");
    if (!parsedParameters.ok) {
      setPythonBacktestError(parsedParameters.message);
      return;
    }

    setIsRunningPythonBacktest(true);
    setPythonBacktestError(null);
    try {
      const result = await createPythonBacktest(accessToken, {
        name: "Python 动量验证",
        code: pythonCode,
        market,
        symbols: parsedSymbols,
        start_date: startDate,
        end_date: endDate,
        initial_cash: initialCash,
        data_items: pythonStrategyDataItems,
        parameters: parsedParameters.value,
      });
      setPythonBacktestResult(result);
      setDataDependencySyncMessage(null);
      setDataDependencySyncError(null);
    } catch (error: unknown) {
      setPythonBacktestError(
        error instanceof Error ? error.message : "Python 回测运行失败。",
      );
    } finally {
      setIsRunningPythonBacktest(false);
    }
  }

  async function handleRunPythonBacktest(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    await runPythonBacktest();
  }

  async function handleSavePythonStrategy() {
    if (!pythonStrategyCode.trim() || !pythonStrategyName.trim()) {
      setPythonBacktestError("请填写策略代码和策略名称。");
      return;
    }
    if (!pythonStrategyDataItems.length) {
      setPythonBacktestError("请至少填写一个依赖数据项。");
      return;
    }
    const parsedParameters = parseJsonObject(pythonParametersInput, "策略参数");
    if (!parsedParameters.ok) {
      setPythonBacktestError(parsedParameters.message);
      return;
    }

    setIsSavingPythonStrategy(true);
    setPythonBacktestError(null);
    try {
      const strategy = await createPythonStrategy(accessToken, {
        code: pythonStrategyCode.trim(),
        name: pythonStrategyName.trim(),
        description: "通过策略验证工作台保存的 Python 策略。",
        version: pythonStrategyVersion.trim() || "v1",
        source_code: pythonCode,
        parameters: parsedParameters.value,
        data_items: pythonStrategyDataItems,
      });
      setSavedPythonStrategy(strategy);
    } catch (error: unknown) {
      setPythonBacktestError(
        error instanceof Error ? error.message : "Python 策略保存失败。",
      );
    } finally {
      setIsSavingPythonStrategy(false);
    }
  }

  async function handleScanPythonParameters() {
    const parsedSymbols = parseSymbolInput(symbols);
    if (!parsedSymbols.length) {
      setPythonBacktestError("请至少填写一个回测标的。");
      return;
    }
    if (!pythonStrategyDataItems.length) {
      setPythonBacktestError("请至少填写一个依赖数据项。");
      return;
    }
    const parsedParameters = parseJsonObject(pythonParametersInput, "策略参数");
    if (!parsedParameters.ok) {
      setPythonBacktestError(parsedParameters.message);
      return;
    }
    const parsedParameterGrid = parseParameterGrid(pythonParameterGridInput);
    if (!parsedParameterGrid.ok) {
      setPythonBacktestError(parsedParameterGrid.message);
      return;
    }

    setIsScanningPythonParameters(true);
    setPythonBacktestError(null);
    try {
      const result = await createPythonParameterScan(accessToken, {
        name: "Python 参数扫描",
        code: pythonCode,
        market,
        symbols: parsedSymbols,
        start_date: startDate,
        end_date: endDate,
        initial_cash: initialCash,
        data_items: pythonStrategyDataItems,
        parameters: parsedParameters.value,
        parameter_grid: parsedParameterGrid.value,
        sort_metric: pythonScanSortMetric.trim() || "total_return",
      });
      setPythonParameterScanResult(result);
    } catch (error: unknown) {
      setPythonBacktestError(
        error instanceof Error ? error.message : "Python 参数扫描失败。",
      );
    } finally {
      setIsScanningPythonParameters(false);
    }
  }

  async function handleSyncDailyBarsDependency() {
    const parsedSymbols = parseSymbolInput(symbols);
    if (!parsedSymbols.length) {
      setDataDependencySyncError("请先填写需要补齐行情的标的。");
      return;
    }

    setSyncingDataItemCode("cn_a_daily_bars");
    setDataDependencySyncMessage(null);
    setDataDependencySyncError(null);
    try {
      const job = await runDataJob(accessToken, {
        job_code: "manual_cn_a_daily_bars_sync",
        provider_code: "tushare",
        dataset: "cn_a_daily_bars",
        market: syncMarketCode(market),
        symbols: parsedSymbols.map(toAshareSyncSymbol),
        job_type: "manual_sync",
        execute_now: true,
        params: {
          start: startDate,
          end: endDate,
        },
      });
      setDataDependencySyncMessage(
        job.status === "queued"
          ? "行情同步任务已排队：等待 worker 执行。请在任务完成后重新运行 Python 回测刷新数据依赖核验。"
          : `行情同步任务完成：读取 ${job.records_fetched} 条，新增 ${job.records_inserted} 条，更新 ${job.records_updated} 条。请重新运行 Python 回测刷新数据依赖核验。`,
      );
    } catch (error: unknown) {
      setDataDependencySyncError(error instanceof Error ? error.message : "行情同步任务执行失败。");
    } finally {
      setSyncingDataItemCode(null);
    }
  }

  return (
    <>
      <ResearchSection title="指标摘要">
        <div className="grid gap-3 md:grid-cols-3 xl:grid-cols-5">
          <ResearchMetric label="策略" value={strategies.length} />
          <ResearchMetric label="运行记录" value={runs.length} />
          <ResearchMetric label="最近回测" value={backtests.length} />
          <ResearchMetric
            label="当前策略"
            value={selectedStrategy?.code ?? "-"}
          />
        </div>
      </ResearchSection>

      <ResearchSection
        description="在同一个工作台里编辑 Python 策略、读取 WealthQuant 数据项并发起即时回测，适合把研究想法快速推进到可复核验证。"
        title="Python 量化研发工作台"
      >
        <div className="grid gap-4 xl:grid-cols-[minmax(0,1.3fr)_360px]">
          <form className="flex flex-col gap-4" onSubmit={handleRunPythonBacktest}>
            <Field>
              <FieldLabel htmlFor="python-strategy-code">Python 策略代码</FieldLabel>
              <Textarea
                className="min-h-[320px] font-mono text-sm leading-6"
                id="python-strategy-code"
                value={pythonCode}
                onChange={(event) => setPythonCode(event.target.value)}
              />
              <FieldDescription>
                支持 `history`、`attribute_history`、`get_current_data`、`data_items`、`llm_factor`、
                `get_price`、`order_target`、`order_value`、`order_target_value`、
                `order_shares`、`order_target_percent`、`run_daily`、`run_weekly`、
                `run_monthly`、`before_trading_start`、`after_trading_end`、`context.portfolio`
                和 `record`。
              </FieldDescription>
            </Field>

            <Field>
              <FieldLabel htmlFor="python-backtest-data-items">依赖数据项</FieldLabel>
              <Textarea
                className="min-h-[78px] font-mono text-sm leading-6"
                id="python-backtest-data-items"
                value={dataItemsInput}
                onChange={(event) => setDataItemsInput(event.target.value)}
              />
              <FieldDescription>
                每行或用逗号填写一个数据项，回测和保存策略版本都会记录这组依赖，便于复现和审计。
              </FieldDescription>
            </Field>

            <FieldGroup className="grid gap-3 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)_220px]">
              <Field>
                <FieldLabel htmlFor="python-backtest-parameters">策略参数</FieldLabel>
                <Textarea
                  className="min-h-[124px] font-mono text-sm leading-6"
                  id="python-backtest-parameters"
                  value={pythonParametersInput}
                  onChange={(event) => setPythonParametersInput(event.target.value)}
                />
                <FieldDescription>
                  JSON 对象会注入 <code>context.parameters</code>，也可通过{" "}
                  <code>parameter(&quot;target_weight&quot;)</code> 读取。
                </FieldDescription>
              </Field>
              <Field>
                <FieldLabel htmlFor="python-backtest-parameter-grid">参数扫描网格</FieldLabel>
                <Textarea
                  className="min-h-[124px] font-mono text-sm leading-6"
                  id="python-backtest-parameter-grid"
                  value={pythonParameterGridInput}
                  onChange={(event) => setPythonParameterGridInput(event.target.value)}
                />
                <FieldDescription>
                  每个 key 对应候选值数组，用于批量回测并比较候选组合。
                </FieldDescription>
              </Field>
              <Field>
                <FieldLabel htmlFor="python-backtest-scan-sort-metric">扫描排序指标</FieldLabel>
                <Input
                  id="python-backtest-scan-sort-metric"
                  value={pythonScanSortMetric}
                  onChange={(event) => setPythonScanSortMetric(event.target.value)}
                />
                <FieldDescription>
                  可填写 `total_return`、`sharpe_ratio`、`annualized_return` 等指标。
                </FieldDescription>
              </Field>
            </FieldGroup>

            <FieldGroup className="grid gap-3 md:grid-cols-4">
              <Field>
                <FieldLabel htmlFor="python-strategy-save-code">策略代码</FieldLabel>
                <Input
                  id="python-strategy-save-code"
                  value={pythonStrategyCode}
                  onChange={(event) => setPythonStrategyCode(event.target.value)}
                />
              </Field>
              <Field>
                <FieldLabel htmlFor="python-strategy-save-name">策略名称</FieldLabel>
                <Input
                  id="python-strategy-save-name"
                  value={pythonStrategyName}
                  onChange={(event) => setPythonStrategyName(event.target.value)}
                />
              </Field>
              <Field>
                <FieldLabel htmlFor="python-strategy-save-version">版本</FieldLabel>
                <Input
                  id="python-strategy-save-version"
                  value={pythonStrategyVersion}
                  onChange={(event) => setPythonStrategyVersion(event.target.value)}
                />
              </Field>
              <Field>
                <FieldLabel htmlFor="python-backtest-market">市场</FieldLabel>
                <Input
                  id="python-backtest-market"
                  value={market}
                  onChange={(event) => setMarket(event.target.value)}
                />
              </Field>
              <Field>
                <FieldLabel htmlFor="python-backtest-symbols">标的</FieldLabel>
                <Input
                  id="python-backtest-symbols"
                  value={symbols}
                  onChange={(event) => setSymbols(event.target.value)}
                />
              </Field>
              <Field>
                <FieldLabel htmlFor="python-backtest-start">开始日期</FieldLabel>
                <DatePicker
                  aria-label="选择回测开始日期"
                  id="python-backtest-start"
                  value={startDate}
                  onChange={setStartDate}
                />
              </Field>
              <Field>
                <FieldLabel htmlFor="python-backtest-end">结束日期</FieldLabel>
                <DatePicker
                  aria-label="选择回测结束日期"
                  id="python-backtest-end"
                  value={endDate}
                  onChange={setEndDate}
                />
              </Field>
              <Field>
                <FieldLabel htmlFor="python-backtest-cash">初始资金</FieldLabel>
                <Input
                  id="python-backtest-cash"
                  inputMode="decimal"
                  value={initialCash}
                  onChange={(event) => setInitialCash(event.target.value)}
                />
              </Field>
            </FieldGroup>

            {pythonBacktestError ? (
              <Alert className="border-danger/25 text-danger">
                <AlertDescription>
                  <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                    <span>{pythonBacktestError}</span>
                    <Button asChild className="shrink-0" size="sm" variant="outline">
                      <Link href={researchDataHref}>核对数据依赖</Link>
                    </Button>
                  </div>
                </AlertDescription>
              </Alert>
            ) : null}

            {activeResearchOperation ? (
              <Alert className="border-primary/30 bg-primary/5">
                <AlertDescription>
                  <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                    <span>
                      {activeResearchOperation}。任务完成前已暂停其它研究提交，避免重复运行和结果覆盖。
                    </span>
                    <StatusPill tone="neutral">处理中</StatusPill>
                  </div>
                </AlertDescription>
              </Alert>
            ) : null}

            <div className="flex flex-wrap items-center gap-3">
              <Button disabled={isResearchOperationRunning} type="submit">
                {isRunningPythonBacktest ? "正在运行..." : "运行 Python 回测"}
              </Button>
              <Button
                disabled={isResearchOperationRunning}
                type="button"
                variant="outline"
                onClick={handleSavePythonStrategy}
              >
                {isSavingPythonStrategy ? "正在保存..." : "保存策略版本"}
              </Button>
              <Button asChild type="button" variant="outline">
                <Link href={researchDataHref}>检查行情数据项</Link>
              </Button>
              <Button
                disabled={isResearchOperationRunning}
                type="button"
                variant="outline"
                onClick={handleScanPythonParameters}
              >
                {isScanningPythonParameters ? "正在扫描..." : "扫描参数"}
              </Button>
            </div>
          </form>

          <div className="flex flex-col gap-4">
            <Card className="bg-muted/20 shadow-none">
              <CardContent className="p-4">
                <h4 className="font-semibold text-foreground">数据项导入</h4>
                <p className="mt-2 text-sm leading-6 text-muted-foreground">
                  当前 Python 运行器可直接读取行情、公告情绪等数据项，并以 `wealthquant` 模块暴露行情、因子和下单 API。
                </p>
                <pre className="mt-3 overflow-x-auto rounded-md bg-background p-3 text-xs text-foreground">
                  <code>{pythonDataItemExample}</code>
                </pre>
                <div className="mt-3 flex flex-wrap gap-2">
                  {pythonStrategyDataItems.map((dataItem) => (
                    <Badge key={dataItem} variant="outline">
                      {dataItem}
                    </Badge>
                  ))}
                </div>
                <Button asChild className="mt-3" size="sm" variant="outline">
                  <Link href="/data/items?dataset=llm_announcement_factors">
                    检查 LLM 因子数据项
                  </Link>
                </Button>
              </CardContent>
            </Card>

            {pythonBacktestResult ? (
              <Card className="border-primary/30 bg-primary/5 shadow-none">
                <CardContent className="p-4">
                  <h4 className="font-semibold text-foreground">即时回测结果</h4>
                  <p className="mt-2 text-sm leading-6 text-foreground">
                    {pythonBacktestResult.summary}
                  </p>
                  <div className="mt-4 grid gap-3 sm:grid-cols-2">
                    <ResearchMetric
                      label="总收益率"
                      value={formatPercent(pythonBacktestResult.metrics.total_return)}
                    />
                    <ResearchMetric
                      label="年化收益"
                      value={formatPercent(pythonBacktestResult.metrics.annualized_return)}
                    />
                    <ResearchMetric
                      label="年化波动"
                      value={formatPercent(pythonBacktestResult.metrics.annualized_volatility)}
                    />
                    <ResearchMetric
                      label="Sharpe"
                      value={metricText(pythonBacktestResult.metrics.sharpe_ratio)}
                    />
                    <ResearchMetric
                      label="最大回撤"
                      value={formatPercent(pythonBacktestResult.metrics.max_drawdown)}
                    />
                    <ResearchMetric
                      label="胜率"
                      value={formatPercent(pythonBacktestResult.metrics.win_rate)}
                    />
                    <ResearchMetric
                      label="盈亏比"
                      value={metricText(pythonBacktestResult.metrics.profit_factor)}
                    />
                    <ResearchMetric
                      label="Calmar"
                      value={metricText(pythonBacktestResult.metrics.calmar_ratio)}
                    />
                    <ResearchMetric
                      label="收益回撤比"
                      value={metricText(pythonBacktestResult.metrics.return_drawdown_ratio)}
                    />
                    <ResearchMetric
                      label="日 VaR 95%"
                      value={formatPercent(pythonBacktestResult.metrics.daily_var_95)}
                    />
                    <ResearchMetric
                      label="日 CVaR 95%"
                      value={formatPercent(pythonBacktestResult.metrics.daily_cvar_95)}
                    />
                    <ResearchMetric
                      label="最大暴露"
                      value={formatPercent(pythonBacktestResult.metrics.max_market_exposure)}
                    />
                    <ResearchMetric
                      label="日均换手"
                      value={formatPercent(pythonBacktestResult.metrics.average_daily_turnover)}
                    />
                    <ResearchMetric
                      label="交易次数"
                      value={metricText(pythonBacktestResult.metrics.trade_count)}
                    />
                    <ResearchMetric
                      label="最终权益"
                      value={metricText(pythonBacktestResult.metrics.final_equity)}
                    />
                    <ResearchMetric
                      label="总手续费"
                      value={metricText(pythonBacktestResult.metrics.total_commission)}
                    />
                    {pythonBacktestResult.metrics.benchmark_symbol !== undefined ? (
                      <>
                        <ResearchMetric
                          label="基准"
                          value={metricText(pythonBacktestResult.metrics.benchmark_symbol)}
                        />
                        <ResearchMetric
                          label="基准收益"
                          value={formatPercent(pythonBacktestResult.metrics.benchmark_return)}
                        />
                        <ResearchMetric
                          label="超额收益"
                          value={formatPercent(pythonBacktestResult.metrics.excess_return)}
                        />
                        <ResearchMetric
                          label="信息比率"
                          value={metricText(pythonBacktestResult.metrics.information_ratio)}
                        />
                        <ResearchMetric
                          label="Beta"
                          value={metricText(pythonBacktestResult.metrics.beta)}
                        />
                      </>
                    ) : null}
                  </div>
                </CardContent>
              </Card>
            ) : (
              <EmptyState title="等待运行 Python 回测">
                编辑策略代码并确认数据项后运行回测，系统会返回收益、回撤、交易次数和 `record` 记录。
              </EmptyState>
            )}
            {pythonBacktestResult ? (
              <Card className="border-border bg-background shadow-none">
                <CardContent className="p-4">
                  <h4 className="font-semibold text-foreground">数据依赖核验</h4>
                  <p className="mt-2 text-sm leading-6 text-muted-foreground">
                    回测运行后记录依赖数据项的覆盖情况，缺失项需要先补齐再进入策略复核。
                  </p>
                  {dataDependencySyncMessage ? (
                    <Alert className="mt-4 border-success/30 bg-success/5 text-success">
                      <AlertDescription>
                        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                          <span>{dataDependencySyncMessage}</span>
                          <Button
                            className="shrink-0"
                            disabled={isResearchOperationRunning}
                            size="sm"
                            type="button"
                            variant="outline"
                            onClick={() => {
                              void runPythonBacktest();
                            }}
                          >
                            {isRunningPythonBacktest ? "正在运行..." : "重新运行回测"}
                          </Button>
                        </div>
                      </AlertDescription>
                    </Alert>
                  ) : null}
                  {dataDependencySyncError ? (
                    <Alert className="mt-4 border-danger/25 text-danger">
                      <AlertDescription>{dataDependencySyncError}</AlertDescription>
                    </Alert>
                  ) : null}
                  <Table className="mt-4">
                    <TableHeader>
                      <TableRow>
                        <TableHead>数据项</TableHead>
                        <TableHead>状态</TableHead>
                        <TableHead>记录数</TableHead>
                        <TableHead>最近观测</TableHead>
                        <TableHead>操作</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {pythonBacktestResult.data_dependencies.map((dependency) => (
                        <TableRow key={dependency.data_item_code}>
                          <TableCell className="font-mono text-xs">
                            {dependency.data_item_code}
                          </TableCell>
                          <TableCell>
                            <Badge
                              variant={dependency.status === "ready" ? "default" : "destructive"}
                            >
                              {dataDependencyStatusText(dependency.status)}
                            </Badge>
                          </TableCell>
                          <TableCell>{dependency.record_count}</TableCell>
                          <TableCell>{dependency.latest_observed_at ?? "-"}</TableCell>
                          <TableCell>
                            {dependency.status === "ready" ? (
                              <span className="text-xs text-muted-foreground">
                                {dependency.message}
                              </span>
                            ) : dependency.data_item_code === "cn_a_daily_bars" ? (
                              <Button
                                disabled={isResearchOperationRunning}
                                size="sm"
                                type="button"
                                variant="outline"
                                onClick={handleSyncDailyBarsDependency}
                              >
                                {syncingDataItemCode === dependency.data_item_code
                                  ? "正在同步..."
                                  : dataDependencyActionText(dependency.data_item_code)}
                              </Button>
                            ) : (
                              <Button asChild size="sm" variant="outline">
                                <Link href={dataItemHref(dependency.data_item_code)}>
                                  {dataDependencyActionText(dependency.data_item_code)}
                                </Link>
                              </Button>
                            )}
                          </TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                </CardContent>
              </Card>
            ) : null}
            {pythonBacktestResult ? (
              <Card className="border-border bg-background shadow-none">
                <CardContent className="p-4">
                  <div className="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between">
                    <div>
                      <h4 className="font-semibold text-foreground">交易明细</h4>
                      <p className="mt-2 text-sm leading-6 text-muted-foreground">
                        展示 Python 策略实际触发的买卖指令，便于复核调仓时点、数量和触发原因。
                      </p>
                    </div>
                    <Badge variant="outline">{pythonBacktestResult.trades.length} 笔交易</Badge>
                  </div>
                  {pythonBacktestResult.trades.length > 0 ? (
                    <Table className="mt-4">
                      <TableHeader>
                        <TableRow>
                          <TableHead>日期</TableHead>
                          <TableHead>方向</TableHead>
                          <TableHead>标的</TableHead>
                          <TableHead>价格</TableHead>
                          <TableHead>数量</TableHead>
                          <TableHead>成交金额</TableHead>
                          <TableHead>手续费</TableHead>
                          <TableHead>滑点 bps</TableHead>
                          <TableHead>原因</TableHead>
                        </TableRow>
                      </TableHeader>
                      <TableBody>
                        {pythonBacktestResult.trades.map((trade) => (
                          <TableRow
                            key={`${trade.trade_date}-${trade.symbol}-${trade.side}-${trade.quantity}-${trade.reason}`}
                          >
                            <TableCell>{trade.trade_date}</TableCell>
                            <TableCell>{tradeSideText(trade.side)}</TableCell>
                            <TableCell className="font-mono text-xs">{trade.symbol}</TableCell>
                            <TableCell>{metricText(trade.price)}</TableCell>
                            <TableCell>{trade.quantity}</TableCell>
                            <TableCell>{metricText(trade.gross_amount)}</TableCell>
                            <TableCell>{metricText(trade.commission)}</TableCell>
                            <TableCell>{metricText(trade.slippage_bps)}</TableCell>
                            <TableCell className="font-mono text-xs">{trade.reason}</TableCell>
                          </TableRow>
                        ))}
                      </TableBody>
                    </Table>
                  ) : (
                    <EmptyState title="暂无交易明细">
                      本次回测没有触发买卖指令。请检查信号阈值、目标权重和行情覆盖，再决定是否调整参数。
                    </EmptyState>
                  )}
                </CardContent>
              </Card>
            ) : null}
            {pythonBacktestResult ? (
              <Card className="border-border bg-background shadow-none">
                <CardContent className="p-4">
                  <h4 className="font-semibold text-foreground">策略记录</h4>
                  <p className="mt-2 text-sm leading-6 text-muted-foreground">
                    汇总 `record()` 输出的因子、阈值和调试值，用于解释策略为什么触发或跳过交易。
                  </p>
                  {pythonBacktestResult.records.length > 0 ? (
                    <Table className="mt-4">
                      <TableHeader>
                        <TableRow>
                          <TableHead>日期</TableHead>
                          <TableHead>记录值</TableHead>
                        </TableRow>
                      </TableHeader>
                      <TableBody>
                        {pythonBacktestResult.records.map((record) => (
                          <TableRow
                            key={`${record.trade_date}-${formatRecordValues(record.values)}`}
                          >
                            <TableCell>{record.trade_date}</TableCell>
                            <TableCell className="font-mono text-xs">
                              {formatRecordValues(record.values)}
                            </TableCell>
                          </TableRow>
                        ))}
                      </TableBody>
                    </Table>
                  ) : (
                    <EmptyState title="暂无策略记录">
                      策略尚未调用 `record()`。建议记录核心因子、阈值和仓位信号，方便复核回测证据。
                    </EmptyState>
                  )}
                </CardContent>
              </Card>
            ) : null}
            {pythonParameterScanResult ? (
              <Card className="border-border bg-background shadow-none">
                <CardContent className="p-4">
                  <div className="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between">
                    <div>
                      <h4 className="font-semibold text-foreground">参数扫描结果</h4>
                      <p className="mt-2 text-sm leading-6 text-muted-foreground">
                        {pythonParameterScanResult.summary}
                      </p>
                    </div>
                    <Badge variant="outline">
                      {pythonParameterScanResult.candidate_count} 组候选
                    </Badge>
                  </div>
                  <div className="mt-3 rounded-md border border-border bg-muted/20 p-3 text-sm">
                    <p className="font-medium text-foreground">最优参数</p>
                    <p className="mt-1 font-mono text-xs leading-5 text-muted-foreground">
                      {formatParameterSummary(pythonParameterScanResult.best_parameters)}
                    </p>
                  </div>
                  <Table className="mt-4">
                    <TableHeader>
                      <TableRow>
                        <TableHead>排名</TableHead>
                        <TableHead>参数</TableHead>
                        <TableHead>总收益率</TableHead>
                        <TableHead>Sharpe</TableHead>
                        <TableHead>最大回撤</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {pythonParameterScanResult.results.map((candidate) => (
                        <TableRow key={`${candidate.rank}-${formatParameterSummary(candidate.parameters)}`}>
                          <TableCell className="font-medium">Rank {candidate.rank}</TableCell>
                          <TableCell className="font-mono text-xs">
                            {formatParameterSummary(candidate.parameters)}
                          </TableCell>
                          <TableCell>{formatPercent(candidate.metrics.total_return)}</TableCell>
                          <TableCell>{metricText(candidate.metrics.sharpe_ratio)}</TableCell>
                          <TableCell>{formatPercent(candidate.metrics.max_drawdown)}</TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                </CardContent>
              </Card>
            ) : null}
            {savedPythonStrategy?.current_version ? (
              <Card className="border-success/30 bg-success/5 shadow-none">
                <CardContent className="p-4">
                  <h4 className="font-semibold text-foreground">
                    已保存策略版本：{savedPythonStrategy.code}@{savedPythonStrategy.current_version.version}
                  </h4>
                  <p className="mt-2 text-sm leading-6 text-muted-foreground">
                    运行器 {savedPythonStrategy.current_version.runtime}
                  </p>
                </CardContent>
              </Card>
            ) : null}
          </div>
        </div>
      </ResearchSection>

      <ResearchSection
        description="统一呈现策略版本、核心参数和启用状态，作为运行与回测结果的解释基础。"
        title="策略版本"
      >
        <div className="grid gap-4 xl:grid-cols-2">
          {strategies.map((strategy) => (
            <Card className="bg-muted/20 shadow-none" key={strategy.id}>
              <CardContent className="p-4">
                <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                  <div>
                    <h3 className="text-base font-semibold text-foreground">{strategy.name}</h3>
                    <p className="mt-1 text-sm text-primary">{strategy.code}</p>
                  </div>
                  <Badge variant="outline">{strategy.is_active ? "启用" : "停用"}</Badge>
                </div>
                {strategy.description ? (
                  <p className="mt-3 text-sm leading-6 text-muted-foreground">
                    {strategy.description}
                  </p>
                ) : null}
                <EvidenceList
                  className="mt-4 border-0 bg-transparent p-0"
                  emptyTitle="暂无策略参数"
                  gridClassName="sm:grid-cols-3"
                  itemClassName="border-0 bg-muted/20"
                  items={strategyEvidenceItems(strategy)}
                />
              </CardContent>
            </Card>
          ))}
          {strategies.length === 0 ? (
            <EmptyState title="尚未配置策略"
              action={
                <EmptyActionGroup label="策略配置恢复路径">
                  <Button asChild size="sm">
                    <Link href={researchDataHref}>配置研究数据</Link>
                  </Button>
                  <Button asChild size="sm" variant="outline">
                    <Link href="/research/market-rules">查看市场规则</Link>
                  </Button>
                </EmptyActionGroup>
            }
          >
              尚未配置策略。先配置研究数据、市场规则和策略版本，再运行验证形成信号依据。
            </EmptyState>
          ) : null}
        </div>
      </ResearchSection>

      <div className="grid gap-6 xl:grid-cols-2">
        <ResearchSection title="运行记录">
          <div className="flex flex-col gap-3">
            {runs.map((run) => (
              <Card className="shadow-none" key={run.id}>
                <CardContent className="p-4">
                  <div className="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between">
                    <div>
                      <p className="font-medium text-foreground">{run.strategy_code}</p>
                      <p className="mt-1 text-sm text-muted-foreground">
                        {run.strategy_version} / {runTypeText(run.run_type)} /{" "}
                        {formatDateTime(run.started_at)}
                      </p>
                    </div>
                    <StatusPill tone={run.status === "completed" ? "ok" : "neutral"}>
                      {runStatusText(run.status)}
                    </StatusPill>
                  </div>
                  {run.message ? <p className="mt-3 text-sm text-foreground">{run.message}</p> : null}
                </CardContent>
              </Card>
            ))}
            {runs.length === 0 ? (
              <EmptyState title="暂无策略运行记录"
                action={
                  <EmptyActionGroup label="策略运行恢复路径">
                    <Button asChild size="sm" variant="outline">
                      <Link href="/research/strategy-validation">查看策略验证</Link>
                    </Button>
                    <Button asChild size="sm" variant="outline">
                      <Link href={researchDataHref}>配置研究数据</Link>
                    </Button>
                  </EmptyActionGroup>
                }
              >
                暂无策略运行记录。先确认策略版本和数据窗口，再触发运行，生成可复查的信号来源。
              </EmptyState>
            ) : null}
          </div>
        </ResearchSection>
      </div>

      <ResearchSection
        description="通过收益、回撤和交易次数校验策略稳定性，作为信号进入交易前的验证依据。"
        title="回测验证"
      >
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>回测</TableHead>
              <TableHead>标的</TableHead>
              <TableHead>指标</TableHead>
              <TableHead>后续处理</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {visibleBacktests.map((run) => (
              <TableRow key={run.id}>
                <TableCell>
                  <div className="font-medium text-foreground">{run.name}</div>
                  <div className="mt-1 text-xs text-muted-foreground">
                    {run.start_date} 至 {run.end_date}
                  </div>
                </TableCell>
                <TableCell>
                  {run.market} / {symbolsText(run)}
                </TableCell>
                <TableCell>
                  <div className="flex flex-col gap-1">
                    <span>总收益率 {formatPercent(run.report?.metrics.total_return)}</span>
                    <span className="text-muted-foreground">
                      最大回撤 {formatPercent(run.report?.metrics.max_drawdown)} / 交易数{" "}
                      {metricText(run.report?.metrics.trade_count)}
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
            {visibleBacktests.length === 0 ? (
              <TableRow>
                <TableCell colSpan={4}>
                  <EmptyState title="暂无策略回测记录"
                    action={
                      <EmptyActionGroup label="策略回测恢复路径">
                        <Button asChild size="sm">
                          <Link href="/research/strategy-validation">查看策略验证</Link>
                        </Button>
                        <Button asChild size="sm" variant="outline">
                          <Link href={researchDataHref}>配置研究数据</Link>
                        </Button>
                      </EmptyActionGroup>
                    }
                  >
                    暂无策略回测记录。先补齐行情和市场规则，再通过收益、回撤和交易次数判断策略是否值得进入信号队列。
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

function defaultPythonStrategyCode(symbol: string) {
  const targetSymbol = symbol || "600000.SS";
  return [
    (
      "from wealthquant import attribute_history, get_current_data, " +
      "llm_factor, order_target_value, parameter, record, run_monthly, run_weekly"
    ),
    "",
    "def initialize(context):",
    "    run_weekly(rebalance, weekday=1, time=\"open\")",
    "    run_monthly(monthly_audit, monthday=1, time=\"close\")",
    "",
    "def before_trading_start(context):",
    "    record(trade_day=str(context.current_date))",
    "",
    "def rebalance(context):",
    "    lookback = int(parameter(\"lookback\", 2))",
    "    target_weight = float(parameter(\"target_weight\", 1.0))",
    "    target_value = float(parameter(\"target_value\", 100000)) * target_weight",
    `    bars = attribute_history("${targetSymbol}", lookback, fields=["close", "volume"])`,
    "    current = get_current_data()",
    `    quote = current["${targetSymbol}"]`,
    `    sentiment = float(llm_factor("${targetSymbol}", "sentiment_score", default=0))`,
    `    risk_score = float(llm_factor("${targetSymbol}", "risk_score", default=1))`,
    "    record(",
    "        history_count=len(bars),",
    "        target_value=target_value,",
    "        last_price=quote.last_price,",
    "        paused=quote.paused,",
    "        llm_sentiment=sentiment,",
    "        llm_risk=risk_score,",
    "        volume_sum=int(bars[\"volume\"].sum()) if len(bars) else 0,",
    "    )",
    "    if len(bars) < lookback:",
    "        return",
    "    if bars[\"close\"].iloc[-1] > bars[\"close\"].iloc[0] and sentiment > 0 and risk_score < 0.7:",
    `        order_target_value("${targetSymbol}", target_value)`,
    "    else:",
    `        order_target_value("${targetSymbol}", 0.0)`,
    "",
    "def after_trading_end(context):",
    "    record(final_equity=context.portfolio.total_value)",
    "",
    "def monthly_audit(context):",
    "    record(monthly_equity=context.portfolio.total_value)",
  ].join("\n");
}

const pythonDataItemExample = [
  "import numpy as np",
  "import pandas as pd",
  "from wealthquant import history, data_items, llm_factor",
  "",
  'closes = pd.Series(history("600000.SS", 20, "close"))',
  "volatility = float(np.std(closes.to_numpy()))",
  'factors = data_items("llm_announcement_factors", symbol="600000.SS", count=1)',
  'score = llm_factor("600000.SS", "sentiment_score", default=0)',
].join("\n");

function parsePythonStrategyDataItems(sourceText: string) {
  return Array.from(
    new Set(
      sourceText
        .split(/[\n,]/)
        .map((dataItem) => dataItem.trim())
        .filter(Boolean),
    ),
  );
}

function parseSymbolInput(sourceText: string) {
  return sourceText
    .split(",")
    .map((symbol) => symbol.trim())
    .filter(Boolean);
}

function syncMarketCode(marketCode: string) {
  return marketCode.trim() === "CN" ? "CN_A" : marketCode.trim() || "CN_A";
}

function toAshareSyncSymbol(symbol: string) {
  if (symbol.endsWith(".SS")) {
    return `${symbol.slice(0, -3)}.SH`;
  }
  return symbol;
}

type ParseObjectResult =
  | { ok: true; value: Record<string, unknown> }
  | { ok: false; message: string };

type ParseGridResult =
  | { ok: true; value: Record<string, unknown[]> }
  | { ok: false; message: string };

function parseJsonObject(sourceText: string, label: string): ParseObjectResult {
  try {
    const value: unknown = JSON.parse(sourceText);
    if (!isPlainObject(value)) {
      return { ok: false, message: `${label}必须是 JSON 对象。` };
    }
    return { ok: true, value };
  } catch {
    return { ok: false, message: `${label} JSON 格式不正确。` };
  }
}

function parseParameterGrid(sourceText: string): ParseGridResult {
  const parsed = parseJsonObject(sourceText, "参数扫描网格");
  if (!parsed.ok) {
    return parsed;
  }
  const invalidKey = Object.entries(parsed.value).find(
    ([, value]) => !Array.isArray(value) || value.length === 0,
  )?.[0];
  if (invalidKey) {
    return { ok: false, message: `参数扫描网格中的 ${invalidKey} 至少需要一个候选值。` };
  }
  return { ok: true, value: parsed.value as Record<string, unknown[]> };
}

function isPlainObject(value: unknown): value is Record<string, unknown> {
  return Boolean(value) && typeof value === "object" && !Array.isArray(value);
}

function formatParameterSummary(parameters: Record<string, unknown>) {
  const entries = Object.entries(parameters);
  if (!entries.length) {
    return "-";
  }
  return entries.map(([key, value]) => `${key}: ${String(value)}`).join(", ");
}

function dataDependencyStatusText(status: string) {
  if (status === "ready") {
    return "可用";
  }
  if (status === "missing") {
    return "缺失";
  }
  return status;
}

function dataItemHref(dataItemCode: string) {
  return `/data/items?dataset=${encodeURIComponent(dataItemCode)}`;
}

function dataDependencyActionText(dataItemCode: string) {
  if (dataItemCode === "cn_a_daily_bars") {
    return "同步行情数据";
  }
  if (dataItemCode === "llm_announcement_factors") {
    return "查看 LLM 因子记录";
  }
  return "检查数据项";
}

function tradeSideText(side: string) {
  if (side === "buy") {
    return "买入";
  }
  if (side === "sell") {
    return "卖出";
  }
  return side;
}

function formatRecordValues(values: Record<string, unknown>) {
  const entries = Object.entries(values);
  if (!entries.length) {
    return "-";
  }
  return entries.map(([key, value]) => `${key}: ${String(value)}`).join(", ");
}

function strategyEvidenceItems(strategy: StrategyRead) {
  return [
    { label: "版本", value: `版本 ${strategy.current_version?.version ?? "未配置"}` },
    {
      label: "回看窗口",
      value: String(strategy.current_version?.parameters.lookback ?? "-"),
    },
    {
      label: "阈值",
      value: String(strategy.current_version?.parameters.threshold ?? "-"),
    },
  ];
}
