"use client";

import { useEffect, useMemo, useState } from "react";

import { StatusPill } from "@/components/ui/status-pill";
import { fetchMarketRules, fetchMarketSessions, fetchMarkets } from "@/lib/api-client";
import type { MarketRead, MarketRuleRead, MarketSessionRead } from "@/types/market";

import { formatMarketRuleValue, formatTradingSession } from "./market-format";

type LoadState =
  | { status: "loading"; error?: undefined }
  | { status: "ready"; error?: undefined }
  | { status: "error"; error: string };

type MarketDetails = {
  rules: MarketRuleRead[];
  sessions: MarketSessionRead[];
};

type MarketOverviewProps = {
  accessToken: string | null;
};

function todayIsoDate() {
  return new Date().toISOString().slice(0, 10);
}

export function MarketOverview({ accessToken }: MarketOverviewProps) {
  const [markets, setMarkets] = useState<MarketRead[]>([]);
  const [details, setDetails] = useState<Record<string, MarketDetails>>({});
  const [state, setState] = useState<LoadState>({ status: "loading" });
  const tradeDate = useMemo(() => todayIsoDate(), []);

  useEffect(() => {
    let mounted = true;

    async function loadMarkets() {
      if (!accessToken) {
        return;
      }

      setState({ status: "loading" });
      try {
        const nextMarkets = await fetchMarkets(accessToken);
        const detailEntries = await Promise.all(
          nextMarkets.map(async (market) => {
            const [sessions, rules] = await Promise.all([
              fetchMarketSessions(accessToken, market.code),
              fetchMarketRules(accessToken, market.code, tradeDate),
            ]);
            return [market.code, { sessions, rules }] as const;
          }),
        );

        if (mounted) {
          setMarkets(nextMarkets);
          setDetails(Object.fromEntries(detailEntries));
          setState({ status: "ready" });
        }
      } catch (error: unknown) {
        if (mounted) {
          setState({
            status: "error",
            error: error instanceof Error ? error.message : "市场主数据加载失败。",
          });
        }
      }
    }

    void loadMarkets();

    return () => {
      mounted = false;
    };
  }, [accessToken, tradeDate]);

  return (
    <section className="space-y-6">
      <div className="rounded-lg border border-border bg-white/90 p-6 shadow-panel">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <StatusPill tone="degraded">里程碑 2</StatusPill>
            <h1 className="mt-4 text-3xl font-semibold text-foreground">市场主数据</h1>
            <p className="mt-3 max-w-3xl text-sm leading-6 text-muted-foreground">
              集中查看市场、交易所、交易时段和按交易日期生效的市场规则，后续策略、回测和风控都从这里取规则版本。
            </p>
          </div>
          <div className="text-right text-sm text-muted-foreground">
            <p className="font-medium text-foreground">规则日期</p>
            <p className="mt-1">{tradeDate}</p>
          </div>
        </div>
      </div>

      {state.status === "error" ? (
        <div className="rounded-lg border border-danger/25 bg-white p-5 text-sm text-danger shadow-sm">
          {state.error}
        </div>
      ) : null}

      {state.status === "loading" ? (
        <div className="rounded-lg border border-border bg-white p-5 text-sm text-muted-foreground shadow-sm">
          正在加载市场主数据...
        </div>
      ) : null}

      {state.status === "ready" && markets.length === 0 ? (
        <div className="rounded-lg border border-border bg-white p-5 text-sm text-muted-foreground shadow-sm">
          暂无市场数据，可在开发环境调用参考数据种子端点。
        </div>
      ) : null}

      <div className="grid gap-5 xl:grid-cols-2">
        {markets.map((market) => {
          const marketDetails = details[market.code] ?? { rules: [], sessions: [] };
          return (
            <article
              className="rounded-lg border border-border bg-white/90 p-5 shadow-sm"
              key={market.code}
            >
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <p className="text-sm font-semibold text-primary">{market.code}</p>
                  <h2 className="mt-1 text-xl font-semibold text-foreground">{market.name}</h2>
                </div>
                <div className="text-right text-sm text-muted-foreground">
                  <p>{market.currency}</p>
                  <p className="mt-1">{market.timezone}</p>
                </div>
              </div>

              <div className="mt-5 border-t border-border pt-4">
                <h3 className="text-sm font-semibold text-foreground">交易所</h3>
                <div className="mt-3 flex flex-wrap gap-2">
                  {market.exchanges.map((exchange) => (
                    <span
                      className="rounded-md border border-border bg-muted/45 px-2.5 py-1 text-xs font-medium text-foreground"
                      key={exchange.id}
                    >
                      {exchange.code} · {exchange.name}
                    </span>
                  ))}
                </div>
              </div>

              <div className="mt-5 border-t border-border pt-4">
                <h3 className="text-sm font-semibold text-foreground">交易时段</h3>
                <ul className="mt-3 space-y-2 text-sm text-muted-foreground">
                  {marketDetails.sessions.map((session) => (
                    <li className="flex justify-between gap-4" key={session.id}>
                      <span>{formatTradingSession(session)}</span>
                      <span>#{session.order}</span>
                    </li>
                  ))}
                  {marketDetails.sessions.length === 0 ? <li>暂无交易时段</li> : null}
                </ul>
              </div>

              <div className="mt-5 border-t border-border pt-4">
                <h3 className="text-sm font-semibold text-foreground">生效规则</h3>
                <ul className="mt-3 space-y-3">
                  {marketDetails.rules.map((rule) => (
                    <li className="text-sm" key={rule.id}>
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="font-medium text-foreground">{rule.rule_code}</span>
                        <span className="text-xs text-muted-foreground">
                          {rule.effective_from}
                          {rule.effective_to ? ` 至 ${rule.effective_to}` : " 起"}
                        </span>
                      </div>
                      <p className="mt-1 leading-6 text-muted-foreground">
                        {formatMarketRuleValue(rule.rules)}
                      </p>
                    </li>
                  ))}
                  {marketDetails.rules.length === 0 ? (
                    <li className="text-sm text-muted-foreground">暂无生效规则</li>
                  ) : null}
                </ul>
              </div>
            </article>
          );
        })}
      </div>
    </section>
  );
}
