"use client";

import Link from "next/link";
import { FormEvent, useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { StatusPill } from "@/components/ui/status-pill";
import { fetchInstruments, fetchMarkets } from "@/lib/api-client";
import type { InstrumentRead, MarketRead } from "@/types/market";

type LoadState =
  | { status: "loading"; error?: undefined }
  | { status: "ready"; error?: undefined }
  | { status: "error"; error: string };

type InstrumentListProps = {
  accessToken: string | null;
};

export function InstrumentList({ accessToken }: InstrumentListProps) {
  const [markets, setMarkets] = useState<MarketRead[]>([]);
  const [instruments, setInstruments] = useState<InstrumentRead[]>([]);
  const [marketCode, setMarketCode] = useState("");
  const [query, setQuery] = useState("");
  const [submittedQuery, setSubmittedQuery] = useState("");
  const [state, setState] = useState<LoadState>({ status: "loading" });

  useEffect(() => {
    let mounted = true;

    async function loadMarkets() {
      if (!accessToken) {
        return;
      }
      const nextMarkets = await fetchMarkets(accessToken).catch(() => []);
      if (mounted) {
        setMarkets(nextMarkets);
      }
    }

    void loadMarkets();

    return () => {
      mounted = false;
    };
  }, [accessToken]);

  useEffect(() => {
    let mounted = true;

    async function loadInstruments() {
      if (!accessToken) {
        return;
      }

      setState({ status: "loading" });
      try {
        const nextInstruments = await fetchInstruments(accessToken, {
          market: marketCode || undefined,
          q: submittedQuery || undefined,
          limit: 100,
        });
        if (mounted) {
          setInstruments(nextInstruments);
          setState({ status: "ready" });
        }
      } catch (error: unknown) {
        if (mounted) {
          setState({
            status: "error",
            error: error instanceof Error ? error.message : "证券列表加载失败。",
          });
        }
      }
    }

    void loadInstruments();

    return () => {
      mounted = false;
    };
  }, [accessToken, marketCode, submittedQuery]);

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSubmittedQuery(query.trim());
  }

  return (
    <section className="space-y-6">
      <div className="rounded-lg border border-border bg-white/90 p-6 shadow-panel">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <StatusPill tone="degraded">里程碑 2</StatusPill>
            <h1 className="mt-4 text-3xl font-semibold text-foreground">证券主数据</h1>
            <p className="mt-3 max-w-3xl text-sm leading-6 text-muted-foreground">
              按市场和关键词筛选证券，证券详情会保留市场、交易所、每手股数、最小报价单位和上市状态。
            </p>
          </div>
          <div className="text-right text-sm text-muted-foreground">
            <p className="font-medium text-foreground">当前结果</p>
            <p className="mt-1">{instruments.length} 条证券</p>
          </div>
        </div>
      </div>

      <form
        className="flex flex-col gap-3 rounded-lg border border-border bg-white p-4 shadow-sm md:flex-row md:items-end"
        onSubmit={handleSubmit}
      >
        <label className="flex min-w-44 flex-col gap-2 text-sm font-medium text-foreground">
          市场
          <select
            className="h-10 rounded-md border border-border bg-white px-3 text-sm text-foreground"
            onChange={(event) => setMarketCode(event.target.value)}
            value={marketCode}
          >
            <option value="">全部市场</option>
            {markets.map((market) => (
              <option key={market.id} value={market.code}>
                {market.code} · {market.name}
              </option>
            ))}
          </select>
        </label>
        <label className="flex flex-1 flex-col gap-2 text-sm font-medium text-foreground">
          关键词
          <Input
            onChange={(event) => setQuery(event.target.value)}
            placeholder="输入 symbol 或证券名称"
            value={query}
          />
        </label>
        <Button className="md:w-28" type="submit">
          查询
        </Button>
      </form>

      {state.status === "error" ? (
        <div className="rounded-lg border border-danger/25 bg-white p-5 text-sm text-danger shadow-sm">
          {state.error}
        </div>
      ) : null}

      <div className="overflow-hidden rounded-lg border border-border bg-white shadow-sm">
        <div className="grid grid-cols-[1fr_1.2fr_0.8fr_0.8fr_0.8fr_0.8fr] gap-4 border-b border-border bg-muted/45 px-4 py-3 text-xs font-semibold text-muted-foreground max-lg:hidden">
          <span>代码</span>
          <span>名称</span>
          <span>市场</span>
          <span>类型</span>
          <span>每手</span>
          <span>状态</span>
        </div>

        {state.status === "loading" ? (
          <div className="p-5 text-sm text-muted-foreground">正在加载证券列表...</div>
        ) : null}

        {state.status === "ready" && instruments.length === 0 ? (
          <div className="p-5 text-sm text-muted-foreground">暂无符合条件的证券。</div>
        ) : null}

        {instruments.map((instrument) => (
          <Link
            className="grid gap-2 border-b border-border px-4 py-4 text-sm last:border-b-0 hover:bg-muted/35 lg:grid-cols-[1fr_1.2fr_0.8fr_0.8fr_0.8fr_0.8fr] lg:gap-4"
            href={`/instruments/${instrument.market.code}/${instrument.symbol}`}
            key={instrument.id}
          >
            <span className="font-semibold text-primary">{instrument.symbol}</span>
            <span className="text-foreground">{instrument.name}</span>
            <span className="text-muted-foreground">
              {instrument.market.code} / {instrument.exchange.code}
            </span>
            <span className="text-muted-foreground">{instrument.instrument_type}</span>
            <span className="text-muted-foreground">{instrument.lot_size}</span>
            <span className="text-muted-foreground">{instrument.listing_status}</span>
          </Link>
        ))}
      </div>
    </section>
  );
}
