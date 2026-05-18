"use client";

import Link from "next/link";
import { FormEvent, useEffect, useState } from "react";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { StatusPill } from "@/components/ui/status-pill";
import { fetchSignals, fetchStrategies, fetchStrategyRuns } from "@/lib/api-client";
import type { SignalRead, StrategyRead, StrategyRunRead } from "@/types/strategy";

type LoadState =
  | { status: "loading"; error?: undefined }
  | { status: "ready"; error?: undefined }
  | { status: "error"; error: string };

type StrategyCenterProps = {
  accessToken: string | null;
  showIntro?: boolean;
};

type SignalFilters = {
  symbol?: string;
  status?: string;
  limit: number;
};

const DEFAULT_SIGNAL_FILTERS: SignalFilters = {
  limit: 50,
};

function optionalFilter(value: string) {
  const trimmed = value.trim();
  return trimmed ? trimmed : undefined;
}

function directionText(direction: string) {
  return direction === "buy" ? "买入" : direction === "sell" ? "卖出" : direction;
}

function statusText(status: string) {
  const labels: Record<string, string> = {
    active: "生效中",
    dismissed: "已忽略",
    expired: "已过期",
  };
  return labels[status] ?? status;
}

function formatPercent(value: string | number) {
  const parsed = Number(value);
  if (!Number.isFinite(parsed)) {
    return "-";
  }
  return `${(parsed * 100).toFixed(2)}%`;
}

function formatDateTime(value: string | null) {
  return value ? value.replace("T", " ").slice(0, 16) : "-";
}

function currentVersionLabel(strategy: StrategyRead) {
  return strategy.current_version?.version ?? "未配置";
}

function orderDraftHref(signal: SignalRead) {
  const params = new URLSearchParams({
    source_type: "signal",
    source_id: signal.id,
    market: signal.market,
    symbol: signal.symbol,
    side: signal.direction,
  });
  return `/orders?${params.toString()}`;
}

export function StrategyCenter({ accessToken, showIntro = true }: StrategyCenterProps) {
  const [strategies, setStrategies] = useState<StrategyRead[]>([]);
  const [signals, setSignals] = useState<SignalRead[]>([]);
  const [runs, setRuns] = useState<StrategyRunRead[]>([]);
  const [state, setState] = useState<LoadState>({ status: "loading" });
  const [symbol, setSymbol] = useState("");
  const [signalStatus, setSignalStatus] = useState("");

  async function loadSignals(filters: SignalFilters) {
    if (!accessToken) {
      return;
    }

    setState({ status: "loading" });
    try {
      const nextSignals = await fetchSignals(accessToken, filters);
      setSignals(nextSignals);
      setState({ status: "ready" });
    } catch (error: unknown) {
      setState({
        status: "error",
        error: error instanceof Error ? error.message : "策略信号加载失败。",
      });
    }
  }

  useEffect(() => {
    let mounted = true;

    async function loadStrategyCenter() {
      if (!accessToken) {
        return;
      }

      setState({ status: "loading" });
      try {
        const [nextStrategies, nextSignals, nextRuns] = await Promise.all([
          fetchStrategies(accessToken),
          fetchSignals(accessToken, DEFAULT_SIGNAL_FILTERS),
          fetchStrategyRuns(accessToken, { limit: 5 }),
        ]);
        if (mounted) {
          setStrategies(nextStrategies);
          setSignals(nextSignals);
          setRuns(nextRuns);
          setState({ status: "ready" });
        }
      } catch (error: unknown) {
        if (mounted) {
          setState({
            status: "error",
            error: error instanceof Error ? error.message : "策略中心加载失败。",
          });
        }
      }
    }

    void loadStrategyCenter();

    return () => {
      mounted = false;
    };
  }, [accessToken]);

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void loadSignals({
      symbol: optionalFilter(symbol),
      status: optionalFilter(signalStatus),
      limit: DEFAULT_SIGNAL_FILTERS.limit,
    });
  }

  return (
    <section className="flex flex-col gap-6">
      {showIntro ? (
        <Card className="bg-card/90 shadow-panel">
          <CardContent className="p-6">
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div>
              <StatusPill tone="degraded">辅助判断</StatusPill>
              <h1 className="mt-4 text-3xl font-semibold text-foreground">策略中心</h1>
              <p className="mt-3 max-w-3xl text-sm leading-6 text-muted-foreground">
                查看当前策略提示、关键参数和最近表现，把可验证的信号转化为需要人工确认的投资线索。
              </p>
            </div>
            <div className="text-right text-sm text-muted-foreground">
              <p className="font-medium text-foreground">常用策略</p>
              <p className="mt-1">simple_momentum / mean_reversion</p>
              <p className="mt-1">信号仅作为决策参考</p>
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
            <LoadingState>正在加载策略中心...</LoadingState>
          </CardContent>
        </Card>
      ) : null}

      <section className="grid gap-4 lg:grid-cols-2">
        {strategies.map((strategy) => (
          <Card key={strategy.id}>
            <CardContent className="p-5">
            <div className="flex items-start justify-between gap-3">
              <div>
                <h2 className="text-lg font-semibold text-foreground">{strategy.name}</h2>
                <p className="mt-1 text-sm text-primary">{strategy.code}</p>
              </div>
              <Badge variant="outline">{strategy.is_active ? "启用" : "停用"}</Badge>
            </div>
            {strategy.description ? (
              <p className="mt-3 text-sm leading-6 text-muted-foreground">{strategy.description}</p>
            ) : null}
            <div className="mt-4 grid gap-3 text-sm sm:grid-cols-3">
              <div>
                <p className="text-muted-foreground">策略版本</p>
                <p className="mt-1 font-medium text-foreground">{currentVersionLabel(strategy)}</p>
              </div>
              <div>
                <p className="text-muted-foreground">回看窗口</p>
                <p className="mt-1 font-medium text-foreground">
                  {String(strategy.current_version?.parameters.lookback ?? "-")}
                </p>
              </div>
              <div>
                <p className="text-muted-foreground">阈值</p>
                <p className="mt-1 font-medium text-foreground">
                  {String(strategy.current_version?.parameters.threshold ?? "-")}
                </p>
              </div>
            </div>
            </CardContent>
          </Card>
        ))}
      </section>

      <Card>
        <CardContent className="p-4">
          <form onSubmit={handleSubmit}>
            <FieldGroup className="grid gap-3 md:grid-cols-[1fr_1fr_auto] md:items-end">
              <Field>
                <FieldLabel htmlFor="strategy-signal-symbol">证券代码</FieldLabel>
                <Input
                  id="strategy-signal-symbol"
                  onChange={(event) => setSymbol(event.target.value)}
                  placeholder="例如：600000.SS"
                  value={symbol}
                />
              </Field>
              <Field>
                <FieldLabel htmlFor="strategy-signal-status">信号状态</FieldLabel>
                <Select
                  onValueChange={(value) => setSignalStatus(value === "all" ? "" : value)}
                  value={signalStatus || "all"}
                >
                  <SelectTrigger aria-label="信号状态" id="strategy-signal-status">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectGroup>
                      <SelectItem value="all">全部</SelectItem>
                      <SelectItem value="active">生效中</SelectItem>
                      <SelectItem value="expired">已过期</SelectItem>
                      <SelectItem value="dismissed">已忽略</SelectItem>
                    </SelectGroup>
                  </SelectContent>
                </Select>
              </Field>
              <Button type="submit">筛选</Button>
            </FieldGroup>
          </form>
        </CardContent>
      </Card>

      <Card className="overflow-hidden">
        <div className="border-b border-border p-5">
          <h2 className="text-lg font-semibold text-foreground">策略信号</h2>
        </div>
        <div className="grid grid-cols-[1fr_0.8fr_0.8fr_0.8fr_1fr] gap-3 border-b border-border bg-muted/45 px-4 py-3 text-xs font-semibold text-muted-foreground max-lg:hidden">
          <span>证券</span>
          <span>方向</span>
          <span>置信度</span>
          <span>状态</span>
          <span>日期</span>
        </div>
        {signals.map((signal) => (
          <article className="border-b border-border px-4 py-4 last:border-b-0" key={signal.id}>
            <div className="grid gap-2 text-sm lg:grid-cols-[1fr_0.8fr_0.8fr_0.8fr_1fr] lg:gap-3">
              <span className="font-medium text-foreground">{signal.symbol}</span>
              <span className="text-primary">{directionText(signal.direction)}</span>
              <span className="text-muted-foreground">{formatPercent(signal.confidence)}</span>
              <span className="text-muted-foreground">{statusText(signal.status)}</span>
              <span className="text-muted-foreground">{signal.signal_date}</span>
            </div>
            <p className="mt-2 text-sm leading-6 text-muted-foreground">{signal.reason}</p>
            {signal.status === "active" ? (
              <Button asChild className="mt-3" size="sm" variant="outline">
                <Link
                  aria-label={`为 ${signal.symbol} 创建订单草稿`}
                  href={orderDraftHref(signal)}
                >
                  创建订单草稿
                </Link>
              </Button>
            ) : null}
          </article>
        ))}
        {state.status === "ready" && signals.length === 0 ? (
          <div className="p-5">
            <EmptyState>暂无策略信号。</EmptyState>
          </div>
        ) : null}
      </Card>

      <Card>
          <CardContent className="p-5">
        <h2 className="text-lg font-semibold text-foreground">最近运行</h2>
        <div className="mt-4 flex flex-col gap-3">
          {runs.map((run) => (
            <Card className="shadow-none" key={run.id}>
              <CardContent className="p-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-medium text-foreground">{run.strategy_code}</span>
                  <span className="text-sm text-muted-foreground">{run.status}</span>
                </div>
                <p className="mt-2 text-sm text-muted-foreground">
                  {run.strategy_version} / {run.run_type} / {formatDateTime(run.started_at)}
                </p>
                {run.message ? <p className="mt-2 text-sm text-foreground">{run.message}</p> : null}
              </CardContent>
            </Card>
          ))}
          {state.status === "ready" && runs.length === 0 ? (
            <EmptyState>暂无策略运行。</EmptyState>
          ) : null}
        </div>
        </CardContent>
      </Card>
    </section>
  );
}
