"use client";

import { useStockLabel } from "@/features/market/stock-label";
import { useQuery } from "@tanstack/react-query";
import { ChartCandlestick, Search } from "lucide-react";
import { useEffect, useId, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { Command, CommandGroup, CommandInput, CommandItem, CommandList } from "@/components/ui/command";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { useSession } from "@/features/auth/session-context";
import { cn } from "@/lib/utils";

import { useInstrumentMarketDialog } from "./instrument-market-dialog";
import { MarketStockGroupActions } from "./market-add-to-stock-group";
import {
  searchMarketInstruments,
  type MarketInstrumentMatch, type MarketSearchScope,
} from "./market-monitor-client";
import { isBeijingExchangeIndex, isBeijingStock, marketVenueLabel, stockListingLabel } from "./stock-listing";

const scopes = { all: "全部标的", stock: "沪深 A 股", index: "指数", fund: "场内基金" } as const;
const exchange = "SH|SS|SZ|BJ|CSI|SI|WI";
const suffix = new RegExp(`^(\\d{4,8})\\.?(${exchange})$`);
const prefix = new RegExp(`^(${exchange})\\.?(\\d{4,8})$`);

function manualSymbol(input: string, scope: MarketSearchScope) {
  if (scope === "all") return undefined;
  const text = input.normalize("NFKC").toUpperCase().replace(/[\s\-_·]+/g, "");
  const direct = suffix.exec(text);
  const reverse = direct ? null : prefix.exec(text);
  const number = direct?.[1] ?? reverse?.[2];
  const venue = direct?.[2] ?? reverse?.[1];
  if (!number || !venue) return undefined;
  if (scope === "stock" && (number.length !== 6 || !["SH", "SS", "SZ"].includes(venue))) return undefined;
  if (scope === "fund" && (number.length !== 6 || !["SH", "SS", "SZ"].includes(venue))) return undefined;
  const symbol = `${number}.${venue === "SS" ? "SH" : venue}`;
  return scope === "index" && isBeijingExchangeIndex(symbol) ? undefined : symbol;
}

export function MarketInstrumentSearch({ scope, onSelect, label = "搜索标的", descriptionId, initialValue = "",
  autoFocus = false, searchOnMount = false, keepQuery = false, allowManual = "always", showLabel = false, isOptionDisabled,
  stockGroupActions = false, onGroupNavigate }: {
  scope: MarketSearchScope;
  onSelect: (item: MarketInstrumentMatch) => void;
  label?: string;
  descriptionId?: string;
  initialValue?: string;
  autoFocus?: boolean;
  searchOnMount?: boolean;
  keepQuery?: boolean;
  allowManual?: "always" | "unavailable";
  showLabel?: boolean;
  isOptionDisabled?: (item: MarketInstrumentMatch) => boolean;
  stockGroupActions?: boolean;
  onGroupNavigate?: () => void;
}) {
  const stockLabel = useStockLabel();
  const { accessToken, user } = useSession();
  const id = useId();
  const inputRef = useRef<HTMLInputElement>(null);
  const resultsRef = useRef<HTMLUListElement>(null);
  const [draft, setDraft] = useState<{ initial: string; value: string }>();
  const [engaged, setEngaged] = useState(searchOnMount);
  const [composing, setComposing] = useState(false);
  const [keyword, setKeyword] = useState("");
  const value = draft?.initial === initialValue ? draft.value : initialValue;
  const queryText = engaged ? value.trim() : "";

  useEffect(() => {
    if (composing) return;
    const timer = window.setTimeout(() => setKeyword(queryText), 200);
    return () => window.clearTimeout(timer);
  }, [queryText, composing]);

  const query = useQuery({
    queryKey: ["market-instrument-search", user?.id, scope, keyword],
    queryFn: ({ signal }) => searchMarketInstruments(accessToken!, keyword, scope, signal),
    enabled: Boolean(accessToken && keyword && queryText === keyword && !composing),
    staleTime: 300_000,
    retry: false,
  });
  const loading = Boolean(queryText && (queryText !== keyword || query.isPending));
  const data = !loading && !composing ? query.data : undefined;
  const items = data?.items?.filter((item) =>
    item.kind === "stock" ? !isBeijingStock(item.symbol, item.listing_board)
      : item.kind !== "index" || !isBeijingExchangeIndex(item.symbol)) ?? [];
  const unavailable = query.isError || data?.status === "unconfigured" || data?.status === "unavailable";
  const code = scope !== "all" && !loading && !composing && !items.length && (allowManual === "always" || unavailable)
    ? manualSymbol(queryText, scope) : undefined;
  const fallback = code && scope !== "all" ? { kind: scope, symbol: code, name: code } : undefined;
  const results = fallback ? [fallback] : items;
  const showActions = stockGroupActions && (scope === "stock" || scope === "all");

  function select(item: MarketInstrumentMatch) {
    if (!keepQuery) {
      setDraft(undefined);
      setEngaged(false);
    }
    onSelect(item);
  }

  function changeValue(text: string) {
    setDraft({ initial: initialValue, value: text });
    setEngaged(true);
  }

  function resultButtons() {
    return [...resultsRef.current?.querySelectorAll<HTMLButtonElement>("button[data-search-result]:not(:disabled)") ?? []];
  }

  const searching = queryText && !composing;
  const feedback = !searching ? null : loading ? <p role="status" className="px-3 py-3 text-sm text-muted-foreground">正在搜索…</p> :
    !results.length ? <div className="flex flex-wrap items-center justify-between gap-2 px-3 py-3">
      <p role="status" className="text-sm text-muted-foreground">{unavailable ? "标的名录暂不可用" : "没有匹配的标的"}</p>
      {(query.isError || data?.status === "unavailable") ? <Button type="button" size="sm" variant="outline"
        onClick={() => void query.refetch()}>重试</Button> : null}
    </div> : null;

  return <FieldGroup><Field className="min-w-0 gap-1.5">
    <FieldLabel htmlFor={id} className={showLabel ? undefined : "sr-only"}>{label}</FieldLabel>
    {showActions ? <div className="grid min-w-0 gap-1.5">
      <div className="relative">
        <Search aria-hidden="true" className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" />
        <Input ref={inputRef} id={id} type="search" aria-describedby={descriptionId} autoFocus={autoFocus} autoComplete="off"
          className="h-10 pl-9" maxLength={64} value={value} placeholder="名称、代码或拼音首字母"
          onChange={(event) => changeValue(event.target.value)}
          onCompositionStart={() => setComposing(true)} onCompositionEnd={() => setComposing(false)}
          onKeyDown={(event) => {
            if (event.nativeEvent.isComposing || composing) return;
            if (event.key === "Enter") {
              event.preventDefault();
              resultButtons()[0]?.click();
            } else if (event.key === "ArrowDown") {
              event.preventDefault();
              if (!engaged && value) setEngaged(true);
              resultButtons()[0]?.focus();
            }
          }} />
      </div>
      {searching && results.length ? <ul ref={resultsRef} aria-label="标的搜索结果"
        className="grid max-h-72 min-w-0 gap-0.5 overflow-y-auto rounded-md border bg-background p-1"
        onKeyDown={(event) => {
          if (!(event.target instanceof HTMLButtonElement) || !event.target.hasAttribute("data-search-result") ||
            (event.key !== "ArrowDown" && event.key !== "ArrowUp")) return;
          event.preventDefault();
          const buttons = resultButtons();
          const next = buttons.indexOf(event.target) + (event.key === "ArrowDown" ? 1 : -1);
          (next < 0 ? inputRef.current : buttons[next])?.focus();
        }}>
        {results.map((item) => <li key={`${item.kind}:${item.symbol}`} className="flex min-w-0 items-center gap-1 pr-1">
          <Button type="button" variant="ghost" data-search-result="" disabled={isOptionDisabled?.(item)}
            className="h-auto min-h-11 min-w-0 flex-1 justify-start gap-2 px-2 py-1.5 text-left"
            onClick={() => select(item)}>{item === fallback ? `按代码选择 ${item.kind === "stock" ? stockLabel(item.symbol) : item.symbol}` : <MarketSearchMatch item={item} />}</Button>
          {item.kind === "stock" ? <MarketStockGroupActions symbol={item.symbol} name={item.name} iconOnly
            onNavigate={onGroupNavigate} /> : null}
        </li>)}
      </ul> : feedback}
    </div> : <div onKeyDown={(event) => {
      if (event.key === "Enter" && event.target instanceof HTMLInputElement && !event.nativeEvent.isComposing) event.preventDefault();
    }}>
      <Command label={label} shouldFilter={false} className={cn("border border-input bg-background focus-within:border-ring focus-within:ring-2 focus-within:ring-ring/50",
        !searching && "[&_[cmdk-input-wrapper]]:border-b-0")}>
        <CommandInput id={id} aria-describedby={descriptionId} autoFocus={autoFocus} autoComplete="off" className="h-[2.375rem]"
          maxLength={64} value={value} placeholder="名称、代码或拼音首字母" onValueChange={changeValue}
          onCompositionStart={() => setComposing(true)} onCompositionEnd={() => setComposing(false)}
          onKeyDown={(event) => {
            if (event.key === "ArrowDown" && !engaged && value) setEngaged(true);
          }} />
        <CommandList label="标的搜索结果" className="max-h-72 [&:empty]:hidden">
          {searching && results.length ? <CommandGroup>
            {results.map((item) => <CommandItem key={`${item.kind}:${item.symbol}`} value={`${item.kind}:${item.symbol}`}
              disabled={isOptionDisabled?.(item)} onSelect={() => select(item)} className="items-center gap-3 px-2.5 py-2">
              {item === fallback ? `按代码选择 ${item.kind === "stock" ? stockLabel(item.symbol) : item.symbol}` : <MarketSearchMatch item={item} />}
            </CommandItem>)}
          </CommandGroup> : feedback}
        </CommandList>
      </Command>
    </div>}
    {!loading && engaged && (data?.status === "partial" || (items.length > 0 && unavailable)) ?
      <p role="status" className="text-xs text-muted-foreground">部分名录暂不可用。</p> : null}
  </Field></FieldGroup>;
}

function MarketSearchMatch({ item }: { item: MarketInstrumentMatch }) {
  return <>
    <span className="grid min-w-0 flex-1 gap-0.5">
      <span className="truncate font-medium" title={item.name}>{item.name}</span>
      <span className="text-xs tabular-nums text-muted-foreground">{item.symbol}</span>
    </span>
    <span className="flex shrink-0 flex-col items-end gap-0.5 whitespace-normal text-right text-xs text-muted-foreground">
      {item.kind === "stock" ? <span>{stockListingLabel(item.symbol, item.listing_board) || scopes.stock}</span> : <>
        <span>{item.kind === "fund" && /ETF/i.test(item.name) ? "ETF" : scopes[item.kind]}</span>
        <span>{marketVenueLabel(item.symbol) ?? item.category}</span>
      </>}
    </span>
  </>;
}

export function MarketInstrumentSearchButton({ initialScope = "all", globalSearch = false }: { initialScope?: MarketSearchScope; globalSearch?: boolean }) {
  const details = useInstrumentMarketDialog();
  const [open, setOpen] = useState(false);
  const [scope, setScope] = useState(initialScope);
  const selection = useRef<MarketInstrumentMatch | undefined>(undefined);
  const scopeId = useId();

  useEffect(() => {
    if (!details || !globalSearch) return;
    function shortcut(event: KeyboardEvent) {
      if (!(event.ctrlKey || event.metaKey) || !event.shiftKey || event.altKey ||
        event.key.toLowerCase() !== "k" || event.repeat || event.isComposing || event.defaultPrevented) return;
      if (document.querySelector('[role="dialog"][data-state="open"]')) return;
      event.preventDefault();
      setOpen(true);
    }
    window.addEventListener("keydown", shortcut);
    return () => window.removeEventListener("keydown", shortcut);
  }, [details, globalSearch]);

  if (!details) return null;
  return <Dialog open={open} onOpenChange={setOpen}>
    <DialogTrigger asChild>
      {globalSearch ? (
        <Button variant="outline" size="sm" aria-label="标的搜索" title="标的搜索（Ctrl / ⌘ + Shift + K）" className="px-3 hover:text-primary max-lg:size-10" aria-keyshortcuts="Meta+Shift+K Control+Shift+K">
          <ChartCandlestick aria-hidden /><span className="hidden lg:inline">标的搜索</span>
        </Button>
      ) : (
        <Button variant="outline"><Search aria-hidden />搜索{scopes[initialScope]}</Button>
      )}
    </DialogTrigger>
    <DialogContent bodyClassName="gap-3" onCloseAutoFocus={() => {
      const chosen = selection.current;
      selection.current = undefined;
      if (chosen) requestAnimationFrame(() => details.open(chosen));
    }}>
      <DialogHeader>
        <DialogTitle>标的搜索</DialogTitle>
        <DialogDescription className="sr-only">输入名称或代码，选择标的以打开行情详情。</DialogDescription>
      </DialogHeader>
      <FieldGroup className="w-auto justify-self-start"><Field orientation="horizontal" className="items-center gap-2">
        <FieldLabel className="sr-only" htmlFor={scopeId}>搜索范围</FieldLabel>
        <Select value={scope} onValueChange={(kind) => setScope(kind as MarketSearchScope)}>
          <SelectTrigger id={scopeId} className="h-8 w-auto"><SelectValue /></SelectTrigger>
          <SelectContent><SelectGroup>{Object.entries(scopes).map(([kind, name]) =>
            <SelectItem key={kind} value={kind}>{name}</SelectItem>,
          )}</SelectGroup></SelectContent>
        </Select>
      </Field></FieldGroup>
      <MarketInstrumentSearch scope={scope} autoFocus stockGroupActions onGroupNavigate={() => setOpen(false)} onSelect={(item) => {
        selection.current = item;
        setOpen(false);
      }} />
    </DialogContent>
  </Dialog>;
}
