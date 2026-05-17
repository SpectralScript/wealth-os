"use client";

import { useCallback, useEffect, useState } from "react";

import { StatusPill } from "@/components/ui/status-pill";
import {
  fetchPortfolioPositions,
  fetchPortfolios,
  fetchPortfolioSummary,
} from "@/lib/api-client";
import type { PortfolioRead, PortfolioSummaryRead, PositionRead } from "@/types/portfolio";

type LoadState =
  | { status: "loading"; error?: undefined }
  | { status: "ready"; error?: undefined }
  | { status: "error"; error: string };

type PortfolioOverviewProps = {
  accessToken: string | null;
  showIntro?: boolean;
};

function statusText(status: string) {
  return status === "active" ? "启用" : status === "archived" ? "已归档" : status;
}

function formatPercent(value: string) {
  const parsed = Number(value);
  if (!Number.isFinite(parsed)) {
    return "-";
  }
  return `${(parsed * 100).toFixed(2)}%`;
}

function exposureEntries(exposure: Record<string, string>) {
  return Object.entries(exposure).sort(([left], [right]) => left.localeCompare(right, "zh-Hans-CN"));
}

export function PortfolioOverview({ accessToken, showIntro = true }: PortfolioOverviewProps) {
  const [portfolios, setPortfolios] = useState<PortfolioRead[]>([]);
  const [selectedPortfolio, setSelectedPortfolio] = useState<PortfolioRead | null>(null);
  const [summary, setSummary] = useState<PortfolioSummaryRead | null>(null);
  const [positions, setPositions] = useState<PositionRead[]>([]);
  const [state, setState] = useState<LoadState>({ status: "loading" });

  const loadPortfolioDetail = useCallback(async (portfolio: PortfolioRead) => {
    if (!accessToken) {
      return;
    }
    const [nextSummary, nextPositions] = await Promise.all([
      fetchPortfolioSummary(accessToken, portfolio.id),
      fetchPortfolioPositions(accessToken, portfolio.id),
    ]);
    setSelectedPortfolio(portfolio);
    setSummary(nextSummary);
    setPositions(nextPositions);
  }, [accessToken]);

  useEffect(() => {
    let mounted = true;

    async function loadPortfolios() {
      if (!accessToken) {
        return;
      }
      setState({ status: "loading" });
      try {
        const nextPortfolios = await fetchPortfolios(accessToken);
        if (!mounted) {
          return;
        }
        setPortfolios(nextPortfolios);
        setState({ status: "ready" });
        if (nextPortfolios[0]) {
          await loadPortfolioDetail(nextPortfolios[0]);
        }
      } catch (error: unknown) {
        if (mounted) {
          setState({
            status: "error",
            error: error instanceof Error ? error.message : "组合总览加载失败。",
          });
        }
      }
    }

    void loadPortfolios();

    return () => {
      mounted = false;
    };
  }, [accessToken, loadPortfolioDetail]);

  return (
    <section className="space-y-6">
      {showIntro ? (
        <div className="rounded-lg border border-border bg-white/90 p-6 shadow-panel">
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div>
              <StatusPill tone="degraded">持仓与现金</StatusPill>
              <h1 className="mt-4 text-3xl font-semibold text-foreground">组合总览</h1>
              <p className="mt-3 max-w-3xl text-sm leading-6 text-muted-foreground">
                汇总现金、持仓市值、总权益和行业暴露，作为每日风险检查和交易确认的依据。
              </p>
            </div>
            <div className="text-right text-sm text-muted-foreground">
              <p className="font-medium text-foreground">当前组合</p>
              <p className="mt-1">{selectedPortfolio?.name ?? "-"}</p>
              <p className="mt-1">
                {selectedPortfolio ? statusText(selectedPortfolio.status) : "-"}
              </p>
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
          正在加载组合总览...
        </div>
      ) : null}

      {portfolios.length === 0 && state.status === "ready" ? (
        <div className="rounded-lg border border-border bg-white p-5 text-sm text-muted-foreground shadow-sm">
          暂无组合记录。
        </div>
      ) : null}

      {summary ? (
        <section className="grid gap-4 md:grid-cols-4">
          <MetricCard label="现金余额" value={summary.cash_balance} />
          <MetricCard label="可用现金" value={summary.available_cash} />
          <MetricCard label="持仓市值" value={summary.market_value} />
          <MetricCard label="总权益" value={summary.total_equity} />
        </section>
      ) : null}

      <section className="grid gap-5 xl:grid-cols-[1fr_1fr]">
        <section className="overflow-hidden rounded-lg border border-border bg-white shadow-sm">
          <div className="border-b border-border px-5 py-4">
            <h2 className="text-lg font-semibold text-foreground">持仓列表</h2>
            <p className="mt-1 text-sm text-muted-foreground">
              {summary ? `持仓数量 ${summary.position_count}` : "等待组合数据。"}
            </p>
          </div>
          {positions.length > 0 ? (
            <div className="overflow-x-auto">
              <table className="min-w-full divide-y divide-border text-sm">
                <thead className="bg-muted/50 text-left text-xs font-medium uppercase tracking-wide text-muted-foreground">
                  <tr>
                    <th className="px-5 py-3">证券</th>
                    <th className="px-5 py-3">行业</th>
                    <th className="px-5 py-3">数量</th>
                    <th className="px-5 py-3">可卖</th>
                    <th className="px-5 py-3">市值</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border">
                  {positions.map((position) => (
                    <tr key={position.id}>
                      <td className="px-5 py-3 font-medium text-foreground">{position.symbol}</td>
                      <td className="px-5 py-3 text-muted-foreground">{position.industry ?? "未分类"}</td>
                      <td className="px-5 py-3 text-muted-foreground">{position.quantity}</td>
                      <td className="px-5 py-3 text-muted-foreground">{position.available_quantity}</td>
                      <td className="px-5 py-3 text-muted-foreground">{position.market_value}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <div className="px-5 py-6 text-sm text-muted-foreground">暂无持仓记录。</div>
          )}
        </section>

        <section className="rounded-lg border border-border bg-white p-5 shadow-sm">
          <h2 className="text-lg font-semibold text-foreground">暴露分析</h2>
          <div className="mt-5 grid gap-5 md:grid-cols-2 xl:grid-cols-1">
            <ExposureList title="市场暴露" values={summary?.market_exposure ?? {}} />
            <ExposureList title="行业暴露" values={summary?.industry_exposure ?? {}} />
          </div>
        </section>
      </section>
    </section>
  );
}

function MetricCard({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-lg border border-border bg-white p-5 shadow-sm">
      <p className="text-sm text-muted-foreground">{label}</p>
      <p className="mt-2 text-2xl font-semibold text-foreground">{value}</p>
    </div>
  );
}

function ExposureList({ title, values }: { title: string; values: Record<string, string> }) {
  const entries = exposureEntries(values);
  return (
    <div>
      <h3 className="text-sm font-semibold text-foreground">{title}</h3>
      <div className="mt-3 space-y-3">
        {entries.length > 0 ? entries.map(([label, value]) => (
          <div className="flex items-center justify-between gap-4 rounded-md bg-muted/40 px-3 py-2" key={label}>
            <span className="text-sm font-medium text-foreground">{label}</span>
            <span className="text-sm text-muted-foreground">{formatPercent(value)}</span>
          </div>
        )) : (
          <p className="text-sm text-muted-foreground">暂无暴露数据。</p>
        )}
      </div>
    </div>
  );
}
