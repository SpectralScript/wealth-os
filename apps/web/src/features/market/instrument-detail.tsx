"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { StatusPill } from "@/components/ui/status-pill";
import { fetchInstrument } from "@/lib/api-client";
import type { InstrumentRead } from "@/types/market";

type LoadState =
  | { status: "loading"; error?: undefined }
  | { status: "ready"; error?: undefined }
  | { status: "error"; error: string };

type InstrumentDetailProps = {
  accessToken: string | null;
  marketCode: string;
  symbol: string;
};

const fieldLabels = {
  instrument_type: "证券类型",
  lot_size: "每手股数",
  tick_size: "最小报价单位",
  listing_status: "上市状态",
};

export function InstrumentDetail({ accessToken, marketCode, symbol }: InstrumentDetailProps) {
  const [instrument, setInstrument] = useState<InstrumentRead | null>(null);
  const [state, setState] = useState<LoadState>({ status: "loading" });

  useEffect(() => {
    let mounted = true;

    async function loadInstrument() {
      if (!accessToken) {
        return;
      }

      setState({ status: "loading" });
      try {
        const nextInstrument = await fetchInstrument(accessToken, marketCode, symbol);
        if (mounted) {
          setInstrument(nextInstrument);
          setState({ status: "ready" });
        }
      } catch (error: unknown) {
        if (mounted) {
          setState({
            status: "error",
            error: error instanceof Error ? error.message : "证券详情加载失败。",
          });
        }
      }
    }

    void loadInstrument();

    return () => {
      mounted = false;
    };
  }, [accessToken, marketCode, symbol]);

  return (
    <section className="space-y-6">
      <div className="rounded-lg border border-border bg-white/90 p-6 shadow-panel">
        <Link className="text-sm font-medium text-primary" href="/instruments">
          返回证券列表
        </Link>

        {state.status === "loading" ? (
          <p className="mt-6 text-sm text-muted-foreground">正在加载证券详情...</p>
        ) : null}

        {state.status === "error" ? (
          <p className="mt-6 text-sm text-danger">{state.error}</p>
        ) : null}

        {state.status === "ready" && instrument ? (
          <>
            <div className="mt-5 flex flex-wrap items-start justify-between gap-4">
              <div>
                <StatusPill tone="ok">{instrument.market.code}</StatusPill>
                <h1 className="mt-4 text-3xl font-semibold text-foreground">
                  {instrument.symbol}
                </h1>
                <p className="mt-2 text-lg text-muted-foreground">{instrument.name}</p>
              </div>
              <div className="text-right text-sm text-muted-foreground">
                <p className="font-medium text-foreground">{instrument.exchange.code}</p>
                <p className="mt-1">{instrument.exchange.name}</p>
              </div>
            </div>

            <dl className="mt-6 grid gap-4 border-t border-border pt-5 sm:grid-cols-2 lg:grid-cols-4">
              <div>
                <dt className="text-xs font-semibold text-muted-foreground">
                  {fieldLabels.instrument_type}
                </dt>
                <dd className="mt-2 text-base font-semibold text-foreground">
                  {instrument.instrument_type}
                </dd>
              </div>
              <div>
                <dt className="text-xs font-semibold text-muted-foreground">
                  {fieldLabels.lot_size}
                </dt>
                <dd className="mt-2 text-base font-semibold text-foreground">
                  {instrument.lot_size}
                </dd>
              </div>
              <div>
                <dt className="text-xs font-semibold text-muted-foreground">
                  {fieldLabels.tick_size}
                </dt>
                <dd className="mt-2 text-base font-semibold text-foreground">
                  {instrument.tick_size}
                </dd>
              </div>
              <div>
                <dt className="text-xs font-semibold text-muted-foreground">
                  {fieldLabels.listing_status}
                </dt>
                <dd className="mt-2 text-base font-semibold text-foreground">
                  {instrument.listing_status}
                </dd>
              </div>
            </dl>
          </>
        ) : null}
      </div>

      {instrument ? (
        <div className="rounded-lg border border-border bg-white p-5 shadow-sm">
          <h2 className="text-base font-semibold text-foreground">市场与交易所</h2>
          <div className="mt-4 grid gap-4 md:grid-cols-2">
            <div className="text-sm leading-6 text-muted-foreground">
              <p className="font-medium text-foreground">{instrument.market.name}</p>
              <p>币种：{instrument.market.currency}</p>
              <p>时区：{instrument.market.timezone}</p>
            </div>
            <div className="text-sm leading-6 text-muted-foreground">
              <p className="font-medium text-foreground">{instrument.exchange.name}</p>
              <p>交易所代码：{instrument.exchange.code}</p>
            </div>
          </div>
        </div>
      ) : null}
    </section>
  );
}
