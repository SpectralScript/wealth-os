"use client";

import { FormEvent, useCallback, useEffect, useState } from "react";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { DatePicker } from "@/components/ui/date-picker";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { StatusPill } from "@/components/ui/status-pill";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import {
  createBacktest,
  fetchBacktestDetail,
  fetchBacktestEquity,
  fetchBacktests,
  fetchBacktestTrades,
} from "@/lib/api-client";
import type {
  BacktestCreate,
  BacktestEquityPointRead,
  BacktestRunRead,
  BacktestTradeRead,
} from "@/types/backtest";

type LoadState =
  | { status: "loading"; error?: undefined }
  | { status: "ready"; error?: undefined }
  | { status: "error"; error: string };

type BacktestCenterProps = {
  accessToken: string | null;
  showIntro?: boolean;
};

const DEFAULT_FORM = {
  endDate: "",
  initialCash: "100000",
  market: "",
  startDate: "",
  strategyCode: "simple_momentum",
  symbol: "",
  version: "v1",
};

function statusText(status: string) {
  const labels: Record<string, string> = {
    completed: "已完成",
    failed: "失败",
    running: "运行中",
  };
  return labels[status] ?? status;
}

function sideText(side: string) {
  return side === "buy" ? "买入" : side === "sell" ? "卖出" : side;
}

function metricText(value: string | number | undefined) {
  return value === undefined ? "-" : String(value);
}

function formatPercent(value: string | number | undefined) {
  const parsed = Number(value);
  if (!Number.isFinite(parsed)) {
    return "-";
  }
  return `${(parsed * 100).toFixed(2)}%`;
}

function symbolsText(run: BacktestRunRead | null) {
  const symbols = run?.universe.symbols;
  return Array.isArray(symbols) ? symbols.join(", ") : "-";
}

export function BacktestCenter({ accessToken, showIntro = true }: BacktestCenterProps) {
  const [runs, setRuns] = useState<BacktestRunRead[]>([]);
  const [selectedRun, setSelectedRun] = useState<BacktestRunRead | null>(null);
  const [equity, setEquity] = useState<BacktestEquityPointRead[]>([]);
  const [trades, setTrades] = useState<BacktestTradeRead[]>([]);
  const [state, setState] = useState<LoadState>({ status: "loading" });
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [form, setForm] = useState(DEFAULT_FORM);

  const selectRun = useCallback(async (backtestId: string) => {
    if (!accessToken) {
      return;
    }
    const [detail, nextEquity, nextTrades] = await Promise.all([
      fetchBacktestDetail(accessToken, backtestId),
      fetchBacktestEquity(accessToken, backtestId),
      fetchBacktestTrades(accessToken, backtestId),
    ]);
    setSelectedRun(detail);
    setEquity(nextEquity);
    setTrades(nextTrades);
  }, [accessToken]);

  useEffect(() => {
    let mounted = true;

    async function loadBacktests() {
      if (!accessToken) {
        return;
      }

      setState({ status: "loading" });
      try {
        const nextRuns = await fetchBacktests(accessToken, { limit: 20 });
        if (!mounted) {
          return;
        }
        setRuns(nextRuns);
        setState({ status: "ready" });
        if (nextRuns[0]) {
          await selectRun(nextRuns[0].id);
        }
      } catch (error: unknown) {
        if (mounted) {
          setState({
            status: "error",
            error: error instanceof Error ? error.message : "回测中心加载失败。",
          });
        }
      }
    }

    void loadBacktests();

    return () => {
      mounted = false;
    };
  }, [accessToken, selectRun]);

  async function handleCreate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!accessToken) {
      return;
    }

    const payload: BacktestCreate = {
      end_date: form.endDate,
      fee_model: { commission_bps: "2.5", min_fee: "5.00" },
      initial_cash: form.initialCash,
      market: form.market.trim(),
      slippage_model: { slippage_bps: "5.0" },
      start_date: form.startDate,
      strategy_code: form.strategyCode.trim(),
      symbols: form.symbol
        .split(",")
        .map((item) => item.trim())
        .filter(Boolean),
      version: form.version.trim() || "v1",
    };

    setIsSubmitting(true);
    try {
      const created = await createBacktest(accessToken, payload);
      setRuns((current) => [created, ...current.filter((run) => run.id !== created.id)]);
      setSelectedRun(created);
      await selectRun(created.id);
      setState({ status: "ready" });
    } catch (error: unknown) {
      setState({
        status: "error",
        error: error instanceof Error ? error.message : "回测创建失败。",
      });
    } finally {
      setIsSubmitting(false);
    }
  }

  return (
    <section className="flex flex-col gap-6">
      {showIntro ? (
        <Card className="bg-card/90 shadow-panel">
          <CardContent className="p-6">
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div>
              <StatusPill tone="degraded">历史验证</StatusPill>
              <h1 className="mt-4 text-3xl font-semibold text-foreground">回测中心</h1>
              <p className="mt-3 max-w-3xl text-sm leading-6 text-muted-foreground">
                用历史行情验证策略思路，查看权益曲线、成交明细和关键指标，再决定是否纳入日常观察。
              </p>
            </div>
            <div className="text-right text-sm text-muted-foreground">
              <p className="font-medium text-foreground">默认模型</p>
              <p className="mt-1">下一交易日开盘撮合</p>
              <p className="mt-1">佣金 2.5bps / 滑点 5bps</p>
            </div>
          </div>
          </CardContent>
        </Card>
      ) : null}

      {state.status === "error" ? (
        <Alert className="border-danger/25 text-danger">
          <AlertDescription>{state.error}</AlertDescription>
        </Alert>
      ) : null}

      {state.status === "loading" ? (
        <Card>
          <CardContent className="p-5">
            <LoadingState>正在加载回测中心...</LoadingState>
          </CardContent>
        </Card>
      ) : null}

      <section className="grid gap-5 xl:grid-cols-[0.9fr_1.2fr]">
        <Card>
          <CardContent className="p-5">
        <form onSubmit={handleCreate}>
          <h2 className="text-lg font-semibold text-foreground">回测配置</h2>
          <FieldGroup className="mt-4 grid gap-3 sm:grid-cols-2">
            <Field>
              <FieldLabel htmlFor="backtest-strategy-code">策略代码</FieldLabel>
              <Input
                id="backtest-strategy-code"
                onChange={(event) => setForm({ ...form, strategyCode: event.target.value })}
                value={form.strategyCode}
              />
            </Field>
            <Field>
              <FieldLabel htmlFor="backtest-version">策略版本</FieldLabel>
              <Input
                id="backtest-version"
                onChange={(event) => setForm({ ...form, version: event.target.value })}
                value={form.version}
              />
            </Field>
            <Field>
              <FieldLabel htmlFor="backtest-market">市场代码</FieldLabel>
              <Input
                id="backtest-market"
                onChange={(event) => setForm({ ...form, market: event.target.value })}
                value={form.market}
              />
            </Field>
            <Field>
              <FieldLabel htmlFor="backtest-symbol">证券代码</FieldLabel>
              <Input
                id="backtest-symbol"
                onChange={(event) => setForm({ ...form, symbol: event.target.value })}
                value={form.symbol}
              />
            </Field>
            <Field>
              <FieldLabel htmlFor="backtest-start-date">开始日期</FieldLabel>
              <DatePicker
                aria-label="开始日期"
                id="backtest-start-date"
                onChange={(value) => setForm({ ...form, startDate: value })}
                value={form.startDate}
              />
            </Field>
            <Field>
              <FieldLabel htmlFor="backtest-end-date">结束日期</FieldLabel>
              <DatePicker
                aria-label="结束日期"
                id="backtest-end-date"
                onChange={(value) => setForm({ ...form, endDate: value })}
                value={form.endDate}
              />
            </Field>
            <Field className="sm:col-span-2">
              <FieldLabel htmlFor="backtest-initial-cash">初始资金</FieldLabel>
              <Input
                id="backtest-initial-cash"
                onChange={(event) => setForm({ ...form, initialCash: event.target.value })}
                value={form.initialCash}
              />
            </Field>
          </FieldGroup>
          <Button className="mt-4 w-full" disabled={isSubmitting} type="submit">
            {isSubmitting ? "正在运行..." : "运行回测"}
          </Button>
        </form>
          </CardContent>
        </Card>

        <Card className="overflow-hidden">
          <div className="border-b border-border p-5">
            <h2 className="text-lg font-semibold text-foreground">历史回测</h2>
          </div>
          {runs.map((run) => (
            <Button
              className="h-auto w-full justify-start rounded-none border-b border-border px-4 py-4 text-left last:border-b-0"
              key={run.id}
              onClick={() => void selectRun(run.id)}
              type="button"
              variant="ghost"
            >
              <div className="w-full">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <p className="font-medium text-foreground">{run.name}</p>
                    <p className="mt-1 text-sm text-primary">{run.strategy_code}</p>
                  </div>
                  <Badge variant="outline">{statusText(run.status)}</Badge>
                </div>
                <div className="mt-3 grid gap-2 text-sm text-muted-foreground sm:grid-cols-2">
                  <span>
                    {run.start_date} 至 {run.end_date}
                  </span>
                  <span>最终权益：{metricText(run.report?.metrics.final_equity)}</span>
                </div>
              </div>
            </Button>
          ))}
          {state.status === "ready" && runs.length === 0 ? (
            <div className="p-5">
              <EmptyState>暂无回测记录。</EmptyState>
            </div>
          ) : null}
        </Card>
      </section>

      {selectedRun ? (
        <section className="flex flex-col gap-5">
          <Card>
            <CardContent className="p-5">
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div>
                <h2 className="text-lg font-semibold text-foreground">指标摘要</h2>
                <p className="mt-2 text-sm text-muted-foreground">{selectedRun.name}</p>
              </div>
              <p className="text-sm text-muted-foreground">
                {selectedRun.market} / {symbolsText(selectedRun)}
              </p>
            </div>
            <div className="mt-4 grid gap-3 sm:grid-cols-4">
              <Metric label="最终权益" value={metricText(selectedRun.report?.metrics.final_equity)} />
              <Metric
                label="总收益率"
                value={formatPercent(selectedRun.report?.metrics.total_return)}
              />
              <Metric
                label="最大回撤"
                value={formatPercent(selectedRun.report?.metrics.max_drawdown)}
              />
              <Metric label="交易数" value={metricText(selectedRun.report?.metrics.trade_count)} />
            </div>
            {selectedRun.report?.summary ? (
              <p className="mt-4 text-sm leading-6 text-muted-foreground">
                {selectedRun.report.summary}
              </p>
            ) : null}
            </CardContent>
          </Card>

          <section className="grid gap-5 xl:grid-cols-[1fr_1fr]">
            <Card className="overflow-hidden">
              <div className="border-b border-border p-5">
                <h2 className="text-lg font-semibold text-foreground">权益曲线</h2>
              </div>
              <Table>
                <TableHeader className="bg-muted/45">
                  <TableRow>
                    <TableHead>日期</TableHead>
                    <TableHead>总权益</TableHead>
                    <TableHead>市值</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {equity.map((point) => (
                    <TableRow key={point.id}>
                      <TableCell className="font-medium text-foreground">{point.trade_date}</TableCell>
                      <TableCell>{metricText(point.total_equity)}</TableCell>
                      <TableCell>{metricText(point.market_value)}</TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </Card>

            <Card className="overflow-hidden">
              <div className="border-b border-border p-5">
                <h2 className="text-lg font-semibold text-foreground">交易明细</h2>
              </div>
              <Table>
                <TableHeader className="bg-muted/45">
                  <TableRow>
                    <TableHead>方向</TableHead>
                    <TableHead>证券</TableHead>
                    <TableHead>数量</TableHead>
                    <TableHead>净额</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {trades.map((trade) => (
                    <TableRow key={trade.id}>
                      <TableCell className="font-medium text-primary">{sideText(trade.side)}</TableCell>
                      <TableCell className="text-foreground">{trade.symbol}</TableCell>
                      <TableCell>{trade.quantity}</TableCell>
                      <TableCell>{metricText(trade.net_amount)}</TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
              {trades.length === 0 ? (
                <div className="p-5">
                  <EmptyState>暂无交易明细。</EmptyState>
                </div>
              ) : null}
            </Card>
          </section>
        </section>
      ) : null}
    </section>
  );
}

function Metric({ label, value }: { label: string; value: string }) {
  return (
    <Card className="bg-muted/30">
      <CardContent className="p-4">
      <p className="text-sm text-muted-foreground">{label}</p>
      <p className="mt-2 text-lg font-semibold text-foreground">{value}</p>
      </CardContent>
    </Card>
  );
}
