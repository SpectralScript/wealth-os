"use client";

import { useQuery } from "@tanstack/react-query";
import { useMemo, useState } from "react";

import { Button } from "@/components/ui/button";
import { CardContent } from "@/components/ui/card";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { FieldGroup } from "@/components/ui/field";
import { SelectField } from "@/components/ui/select-field";
import { StockList } from "@/features/market/stock-list";
import { useSession } from "@/features/auth/session-context";

import { useInstrumentMarketDialog } from "./instrument-market-dialog";
import { MarketBoardControls } from "./market-board-controls";
import { MarketBoardName } from "./market-board-layout";
import { type MarketBoardColumn } from "./market-board-table";
import { readMarketIndustryDirectory, readMarketStockThemeDirectory } from "./market-monitor-client";
import { MarketPageQuoteReadout, MarketPageQuotes, marketPageQuoteKey, pageQuoteTarget, type MarketPageQuote } from "./market-page-quotes";

export function MarketStockIndustryDirectory({ active }: { active: boolean }) {
  const { accessToken, user } = useSession();
  const details = useInstrumentMarketDialog();
  const [keyword, setKeyword] = useState("");
  const [parent, setParent] = useState("all");
  const [child, setChild] = useState("all");
  const search = keyword.trim().toUpperCase();
  const query = useQuery({
    queryKey: ["market-industry-directory", user?.id],
    queryFn: ({ signal }) => readMarketIndustryDirectory(accessToken!, signal),
    enabled: active && !!accessToken,
    retry: false,
    refetchInterval: ({ state }) => state.data?.status === "loading" ? 4_000
      : state.data?.status === "partial" ? 30_000 : 300_000,
  });
  const themes = useQuery({
    queryKey: ["market-stock-theme-directory", user?.id],
    queryFn: ({ signal }) => readMarketStockThemeDirectory(accessToken!, signal),
    enabled: active && !!accessToken,
    staleTime: 60_000,
    retry: false,
    refetchInterval: ({ state }) => state.data?.status === "loading" ? 20_000 : 300_000,
  });
  const data = query.data;
  const themeDirectory = themes.data;
  const entries = useMemo(() => Object.entries(data?.stocks ?? {}).map(([code, row]) => ({
    code, name: row.name, levelOne: row.level_one, levelTwo: row.level_two,
    first: data?.level_one?.[row.level_one ?? ""], second: data?.level_two?.[row.level_two ?? ""]?.name,
    themes: (themeDirectory?.by_stock?.[code] ?? []).flatMap(themeCode => {
      const theme = themeDirectory?.themes?.[themeCode];
      return theme ? [theme] : [];
    }),
  })), [data, themeDirectory]);
  const matched = useMemo(() => entries.filter(row =>
    (parent === "all" || row.levelOne === parent) && (child === "all" || row.levelTwo === child) &&
    (!search || [row.code, row.name, row.first, row.second].some(value => value?.toUpperCase().includes(search)) ||
      row.themes.some(theme => theme.name.toUpperCase().includes(search) || theme.symbol.includes(search))),
  ), [entries, parent, child, search]);
  const classified = entries.filter(row => row.levelOne && row.levelTwo).length;
  const children = Object.values(data?.level_two ?? {}).filter(row => parent === "all" || row.parent_code === parent);
  const missing = data?.status === "partial" ? "待核对" : "未分类";
  const errorTitle = data?.status === "unconfigured" ? "TuShare 数据源尚未启用"
    : data?.status === "permission" ? "当前数据源凭据缺少申万行业权限" : "暂时无法读取股票行业归属";
  const reset = () => { setKeyword(""); setParent("all"); setChild("all"); };
  const openStock = (code: string, name: string) => details?.open({ kind: "stock", symbol: code, name }, "profile");
  const themeCoverage = themeDirectory?.configured_themes
    ? `题材 ${themeDirectory.as_of ?? ""} 已核对 ${themeDirectory.checked_themes ?? 0} / ${themeDirectory.configured_themes}`
    : themeDirectory?.status === "unconfigured" ? "题材来源未启用" : "题材待核对";

  if (query.isPending || data?.status === "loading") return <CardContent>
    <LoadingState>正在核对 A 股的申万行业归属…</LoadingState>
  </CardContent>;
  if (query.isError || data?.status === "unconfigured" || data?.status === "unavailable" || data?.status === "permission") {
    return <CardContent><EmptyState title={errorTitle} action={query.isError || data?.status === "unavailable"
      ? <Button variant="outline" size="sm" onClick={() => void query.refetch()}>重试</Button> : undefined} /></CardContent>;
  }

  type DirectoryRow = (typeof entries)[number] & { quote?: MarketPageQuote };
  const columns: MarketBoardColumn<DirectoryRow>[] = [
    { id: "name", label: "股票名称", value: row => row.name, render: (row) => <MarketBoardName name={row.name}
      context={row.code} onOpen={() => openStock(row.code, row.name)} /> },
    { id: "first", label: "申万一级行业", value: row => row.first, render: (row) => row.first ?? missing },
    { id: "second", label: "申万二级行业", value: row => row.second, render: (row) => row.second ?? missing },
    { id: "quote", label: "最新价 / 涨跌幅", numeric: true, render: (row) => <MarketPageQuoteReadout quote={row.quote} /> },
    { id: "themes", label: "关联题材", detail: true, value: row => row.themes.length, cellClassName: "min-w-36",
      render: (row) => row.themes.length ? <>
        <span className="block">{row.themes.slice(0, 2).map(theme => theme.name).join("、")}</span>
        <Button variant="outline" size="sm" className="h-auto min-h-9 max-w-full whitespace-normal" onClick={() => openStock(row.code, row.name)}>
          查看 {row.themes.length} 个题材
        </Button>
      </> : themeDirectory?.status === "ok" ? "暂无关联" : "待核对" },
    { id: "code", label: "股票代码", detail: true, value: row => row.code, render: (row) => row.code, cellClassName: "whitespace-nowrap tabular-nums" },
  ];
  const clearIndustries = () => { setParent("all"); setChild("all"); };
  const summary = <>
    {data?.as_of ? <span>{data.as_of} 观察日</span> : null}
    <span>显示 {matched.length.toLocaleString("zh-CN")} / {entries.length.toLocaleString("zh-CN")} 只 A 股</span>
    <span>两级均已确认 {classified.toLocaleString("zh-CN")} 只</span>
    {data?.status === "partial" ? <span>部分行业成分待核对</span> : null}
    <span>{themeCoverage}</span>
  </>;
  return <>
      <MarketBoardControls status={!matched.length ? summary : undefined}
        search={{ label: "搜索股票", placeholder: "代码、名称、行业或题材", value: keyword, onChange: setKeyword }}
        filters={{
          active: [
            ...(parent === "all" ? [] : [{ id: "parent", label: data?.level_one?.[parent] ?? parent, remove: clearIndustries }]),
            ...(child === "all" ? [] : [{ id: "child", label: data?.level_two?.[child]?.name ?? child, remove: () => setChild("all") }]),
          ],
          clear: clearIndustries,
          content: <FieldGroup layout="filters">
            <SelectField label="一级行业" value={parent} onChange={(value) => { setParent(value); setChild("all"); }} options={[
              { value: "all", label: "全部一级行业" },
              ...Object.entries(data?.level_one ?? {}).map(([value, label]) => ({ value, label })),
            ]} />
            <SelectField label="二级行业" value={child} onChange={setChild} options={[
              { value: "all", label: "全部二级行业" }, ...children.map(row => ({ value: row.code, label: row.name })),
            ]} />
          </FieldGroup>,
        }} />
        {matched.length ? <StockList<DirectoryRow> scope="industry-directory" symbol={row => row.code} label="A 股申万行业归属" rows={matched} columns={columns}
          summary={summary} rowKey={(row) => row.code} pageSize={25} resetKey={`${search}:${parent}:${child}`}
          renderPage={(rows, renderRow) => <MarketPageQuotes targets={active ? rows.map(row => pageQuoteTarget("stock", row.code)) : []}>
            {quotes => rows.map(row => renderRow({ ...row, quote: quotes[marketPageQuoteKey("stock", row.code)] }))}
          </MarketPageQuotes>} /> : <CardContent><EmptyState title={entries.length ? "没有匹配的股票" : "暂无股票归属"}
          action={entries.length ? <Button variant="outline" size="sm" onClick={reset}>清除筛选</Button> : undefined} /></CardContent>}
  </>;
}
