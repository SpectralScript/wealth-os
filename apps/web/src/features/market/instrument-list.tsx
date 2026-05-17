"use client";

import Link from "next/link";
import { FormEvent, useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { StatusPill } from "@/components/ui/status-pill";
import { fetchInstruments, fetchMarkets } from "@/lib/api-client";
import type { InstrumentRead, MarketRead } from "@/types/market";

type LoadState =
  | { status: "loading"; error?: undefined }
  | { status: "ready"; error?: undefined }
  | { status: "error"; error: string };

type InstrumentListProps = {
  accessToken: string | null;
  showIntro?: boolean;
};

type InstrumentSort = "market" | "-market" | "symbol" | "-symbol" | "name" | "-name";

const DEFAULT_PAGE_SIZE = 20;

function readInitialSearchParams() {
  if (typeof window === "undefined") {
    return {
      marketCode: "",
      query: "",
      offset: 0,
      pageSize: DEFAULT_PAGE_SIZE,
      sort: "market" as InstrumentSort,
    };
  }

  const params = new URLSearchParams(window.location.search);
  const sort = params.get("sort");
  const pageSize = Number(params.get("limit") ?? DEFAULT_PAGE_SIZE);
  const offset = Number(params.get("offset") ?? 0);

  return {
    marketCode: params.get("market") ?? "",
    query: params.get("q") ?? "",
    offset: Number.isFinite(offset) && offset > 0 ? offset : 0,
    pageSize: Number.isFinite(pageSize) && pageSize > 0 ? pageSize : DEFAULT_PAGE_SIZE,
    sort: isInstrumentSort(sort) ? sort : "market",
  };
}

function isInstrumentSort(value: string | null): value is InstrumentSort {
  return (
    value === "market" ||
    value === "-market" ||
    value === "symbol" ||
    value === "-symbol" ||
    value === "name" ||
    value === "-name"
  );
}

export function InstrumentList({ accessToken, showIntro = true }: InstrumentListProps) {
  const [initialSearchParams] = useState(() => readInitialSearchParams());
  const [markets, setMarkets] = useState<MarketRead[]>([]);
  const [instruments, setInstruments] = useState<InstrumentRead[]>([]);
  const [total, setTotal] = useState(0);
  const [hasNextPage, setHasNextPage] = useState(false);
  const [marketCode, setMarketCode] = useState(initialSearchParams.marketCode);
  const [query, setQuery] = useState(initialSearchParams.query);
  const [submittedQuery, setSubmittedQuery] = useState(initialSearchParams.query);
  const [offset, setOffset] = useState(initialSearchParams.offset);
  const [pageSize, setPageSize] = useState(initialSearchParams.pageSize);
  const [sort, setSort] = useState<InstrumentSort>(initialSearchParams.sort);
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
    if (typeof window === "undefined") {
      return;
    }

    const params = new URLSearchParams();
    if (marketCode) {
      params.set("market", marketCode);
    }
    if (submittedQuery) {
      params.set("q", submittedQuery);
    }
    if (sort !== "market") {
      params.set("sort", sort);
    }
    if (pageSize !== DEFAULT_PAGE_SIZE) {
      params.set("limit", String(pageSize));
    }
    if (offset > 0) {
      params.set("offset", String(offset));
    }

    const queryString = params.toString();
    window.history.replaceState(
      null,
      "",
      `${window.location.pathname}${queryString ? `?${queryString}` : ""}`,
    );
  }, [marketCode, offset, pageSize, sort, submittedQuery]);

  useEffect(() => {
    let mounted = true;

    async function loadInstruments() {
      if (!accessToken) {
        return;
      }

      setState({ status: "loading" });
      try {
        const nextPage = await fetchInstruments(accessToken, {
          ...(marketCode ? { market: marketCode } : {}),
          ...(submittedQuery ? { q: submittedQuery } : {}),
          limit: pageSize,
          offset,
          sort,
        });
        if (mounted) {
          setInstruments(nextPage.items);
          setTotal(nextPage.total);
          setHasNextPage(nextPage.has_next);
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
  }, [accessToken, marketCode, offset, pageSize, sort, submittedQuery]);

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setOffset(0);
    setSubmittedQuery(query.trim());
  }

  function handleMarketChange(nextMarketCode: string) {
    setOffset(0);
    setMarketCode(nextMarketCode);
  }

  function handleSortChange(nextSort: InstrumentSort) {
    setOffset(0);
    setSort(nextSort);
  }

  function handlePageSizeChange(nextPageSize: number) {
    setOffset(0);
    setPageSize(nextPageSize);
  }

  const pageNumber = Math.floor(offset / pageSize) + 1;
  const hasPreviousPage = offset > 0;

  return (
    <section className="space-y-6">
      {showIntro ? (
        <div className="rounded-lg border border-border bg-white/90 p-6 shadow-panel">
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div>
              <StatusPill tone="degraded">标的检索</StatusPill>
              <h1 className="mt-4 text-3xl font-semibold text-foreground">证券列表</h1>
              <p className="mt-3 max-w-3xl text-sm leading-6 text-muted-foreground">
                按市场和关键词查找可关注标的，进入详情后查看交易规则、近期行情、新闻和策略提示。
              </p>
            </div>
            <div className="text-right text-sm text-muted-foreground">
              <p className="font-medium text-foreground">当前结果</p>
              <p className="mt-1">
                {instruments.length} 条证券 · 第 {pageNumber} 页
              </p>
              <p className="mt-1">共 {total} 条</p>
            </div>
          </div>
        </div>
      ) : null}

      <form
        className="flex flex-col gap-3 rounded-lg border border-border bg-white p-4 shadow-sm md:flex-row md:items-end"
        onSubmit={handleSubmit}
      >
        <div className="flex min-w-44 flex-col gap-2">
          <Label>市场</Label>
          <Select
            onValueChange={(value) => handleMarketChange(value === "all" ? "" : value)}
            value={marketCode || "all"}
          >
            <SelectTrigger aria-label="市场">
              <SelectValue placeholder="选择市场" />
            </SelectTrigger>
            <SelectContent>
              <SelectGroup>
                <SelectItem value="all">全部市场</SelectItem>
                {markets.map((market) => (
                  <SelectItem key={market.id} value={market.code}>
                    {market.code} · {market.name}
                  </SelectItem>
                ))}
              </SelectGroup>
            </SelectContent>
          </Select>
        </div>
        <div className="flex flex-1 flex-col gap-2">
          <Label>关键词</Label>
          <Input
            onChange={(event) => setQuery(event.target.value)}
            placeholder="输入 symbol 或证券名称"
            value={query}
          />
        </div>
        <div className="flex min-w-44 flex-col gap-2">
          <Label>排序</Label>
          <Select
            onValueChange={(value) => handleSortChange(value as InstrumentSort)}
            value={sort}
          >
            <SelectTrigger aria-label="排序">
              <SelectValue placeholder="选择排序" />
            </SelectTrigger>
            <SelectContent>
              <SelectGroup>
                <SelectItem value="market">市场升序</SelectItem>
                <SelectItem value="-market">市场降序</SelectItem>
                <SelectItem value="symbol">代码升序</SelectItem>
                <SelectItem value="-symbol">代码降序</SelectItem>
                <SelectItem value="name">名称升序</SelectItem>
                <SelectItem value="-name">名称降序</SelectItem>
              </SelectGroup>
            </SelectContent>
          </Select>
        </div>
        <div className="flex min-w-32 flex-col gap-2">
          <Label>每页</Label>
          <Select
            onValueChange={(value) => handlePageSizeChange(Number(value))}
            value={String(pageSize)}
          >
            <SelectTrigger aria-label="每页">
              <SelectValue placeholder="每页条数" />
            </SelectTrigger>
            <SelectContent>
              <SelectGroup>
                <SelectItem value="20">20</SelectItem>
                <SelectItem value="50">50</SelectItem>
                <SelectItem value="100">100</SelectItem>
              </SelectGroup>
            </SelectContent>
          </Select>
        </div>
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

      <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-border bg-white p-4 text-sm text-muted-foreground shadow-sm">
        <span>第 {pageNumber} 页</span>
        <div className="flex items-center gap-2">
          <Button
            disabled={!hasPreviousPage || state.status === "loading"}
            onClick={() => setOffset(Math.max(0, offset - pageSize))}
            type="button"
            variant="outline"
          >
            上一页
          </Button>
          <Button
            disabled={!hasNextPage || state.status === "loading"}
            onClick={() => setOffset(offset + pageSize)}
            type="button"
            variant="outline"
          >
            下一页
          </Button>
        </div>
      </div>
    </section>
  );
}
