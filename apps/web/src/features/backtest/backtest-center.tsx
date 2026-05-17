"use client";

import { FormEvent, useCallback, useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { StatusPill } from "@/components/ui/status-pill";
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
    <section className="space-y-6">
      {showIntro ? (
        <div className="rounded-lg border border-border bg-white/90 p-6 shadow-panel">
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
        </div>
      ) : null}

      {state.status === "error" ? (
        <div className="rounded-lg border border-danger/25 bg-white p-5 text-sm text-danger shadow-sm">
          {state.error}
        </div>
      ) : null}

      {state.status === "loading" ? (
        <div className="rounded-lg border border-border bg-white p-5 text-sm text-muted-foreground shadow-sm">
          正在加载回测中心...
        </div>
      ) : null}

      <section className="grid gap-5 xl:grid-cols-[0.9fr_1.2fr]">
        <form className="rounded-lg border border-border bg-white p-5 shadow-sm" onSubmit={handleCreate}>
          <h2 className="text-lg font-semibold text-foreground">回测配置</h2>
          <div className="mt-4 grid gap-3 sm:grid-cols-2">
            <label className="flex flex-col gap-2 text-sm font-medium text-foreground">
              策略代码
              <Input
                onChange={(event) => setForm({ ...form, strategyCode: event.target.value })}
                value={form.strategyCode}
              />
            </label>
            <label className="flex flex-col gap-2 text-sm font-medium text-foreground">
              策略版本
              <Input
                onChange={(event) => setForm({ ...form, version: event.target.value })}
                value={form.version}
              />
            </label>
            <label className="flex flex-col gap-2 text-sm font-medium text-foreground">
              市场代码
              <Input
                onChange={(event) => setForm({ ...form, market: event.target.value })}
                value={form.market}
              />
            </label>
            <label className="flex flex-col gap-2 text-sm font-medium text-foreground">
              证券代码
              <Input
                onChange={(event) => setForm({ ...form, symbol: event.target.value })}
                value={form.symbol}
              />
            </label>
            <label className="flex flex-col gap-2 text-sm font-medium text-foreground">
              开始日期
              <Input
                onChange={(event) => setForm({ ...form, startDate: event.target.value })}
                type="date"
                value={form.startDate}
              />
            </label>
            <label className="flex flex-col gap-2 text-sm font-medium text-foreground">
              结束日期
              <Input
                onChange={(event) => setForm({ ...form, endDate: event.target.value })}
                type="date"
                value={form.endDate}
              />
            </label>
            <label className="flex flex-col gap-2 text-sm font-medium text-foreground sm:col-span-2">
              初始资金
              <Input
                onChange={(event) => setForm({ ...form, initialCash: event.target.value })}
                value={form.initialCash}
              />
            </label>
          </div>
          <Button className="mt-4 w-full" disabled={isSubmitting} type="submit">
            {isSubmitting ? "正在运行..." : "运行回测"}
          </Button>
        </form>

        <section className="overflow-hidden rounded-lg border border-border bg-white shadow-sm">
          <div className="border-b border-border p-5">
            <h2 className="text-lg font-semibold text-foreground">历史回测</h2>
          </div>
          {runs.map((run) => (
            <button
              className="block w-full border-b border-border px-4 py-4 text-left last:border-b-0 hover:bg-muted/40"
              key={run.id}
              onClick={() => void selectRun(run.id)}
              type="button"
            >
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <p className="font-medium text-foreground">{run.name}</p>
                  <p className="mt-1 text-sm text-primary">{run.strategy_code}</p>
                </div>
                <span className="rounded-md border border-border px-2.5 py-1 text-sm text-muted-foreground">
                  {statusText(run.status)}
                </span>
              </div>
              <div className="mt-3 grid gap-2 text-sm text-muted-foreground sm:grid-cols-2">
                <span>
                  {run.start_date} 至 {run.end_date}
                </span>
                <span>最终权益：{metricText(run.report?.metrics.final_equity)}</span>
              </div>
            </button>
          ))}
          {state.status === "ready" && runs.length === 0 ? (
            <p className="p-5 text-sm text-muted-foreground">暂无回测记录。</p>
          ) : null}
        </section>
      </section>

      {selectedRun ? (
        <section className="space-y-5">
          <section className="rounded-lg border border-border bg-white p-5 shadow-sm">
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
          </section>

          <section className="grid gap-5 xl:grid-cols-[1fr_1fr]">
            <section className="overflow-hidden rounded-lg border border-border bg-white shadow-sm">
              <div className="border-b border-border p-5">
                <h2 className="text-lg font-semibold text-foreground">权益曲线</h2>
              </div>
              <div className="grid grid-cols-[1fr_1fr_1fr] gap-3 border-b border-border bg-muted/45 px-4 py-3 text-xs font-semibold text-muted-foreground">
                <span>日期</span>
                <span>总权益</span>
                <span>市值</span>
              </div>
              {equity.map((point) => (
                <div
                  className="grid grid-cols-[1fr_1fr_1fr] gap-3 border-b border-border px-4 py-3 text-sm last:border-b-0"
                  key={point.id}
                >
                  <span className="font-medium text-foreground">{point.trade_date}</span>
                  <span className="text-muted-foreground">{metricText(point.total_equity)}</span>
                  <span className="text-muted-foreground">{metricText(point.market_value)}</span>
                </div>
              ))}
            </section>

            <section className="overflow-hidden rounded-lg border border-border bg-white shadow-sm">
              <div className="border-b border-border p-5">
                <h2 className="text-lg font-semibold text-foreground">交易明细</h2>
              </div>
              <div className="grid grid-cols-[0.8fr_1fr_0.8fr_1fr] gap-3 border-b border-border bg-muted/45 px-4 py-3 text-xs font-semibold text-muted-foreground">
                <span>方向</span>
                <span>证券</span>
                <span>数量</span>
                <span>净额</span>
              </div>
              {trades.map((trade) => (
                <div
                  className="grid grid-cols-[0.8fr_1fr_0.8fr_1fr] gap-3 border-b border-border px-4 py-3 text-sm last:border-b-0"
                  key={trade.id}
                >
                  <span className="font-medium text-primary">{sideText(trade.side)}</span>
                  <span className="text-foreground">{trade.symbol}</span>
                  <span className="text-muted-foreground">{trade.quantity}</span>
                  <span className="text-muted-foreground">{metricText(trade.net_amount)}</span>
                </div>
              ))}
              {trades.length === 0 ? (
                <p className="p-5 text-sm text-muted-foreground">暂无交易明细。</p>
              ) : null}
            </section>
          </section>
        </section>
      ) : null}
    </section>
  );
}

function Metric({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-md border border-border bg-muted/30 p-4">
      <p className="text-sm text-muted-foreground">{label}</p>
      <p className="mt-2 text-lg font-semibold text-foreground">{value}</p>
    </div>
  );
}
