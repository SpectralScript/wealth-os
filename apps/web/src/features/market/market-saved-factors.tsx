"use client";

import { useInfiniteQuery, useQuery } from "@tanstack/react-query";
import dynamic from "next/dynamic";
import { useId, useState } from "react";

import { Button } from "@/components/ui/button";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { DataPlatformErrorState } from "@/features/data-platform/data-platform-presenters";
import type { DataPlatformClient } from "@/lib/api/data-platform";
import type { OpenApiSchemas } from "@/types/openapi.generated";

const FactorValuePlot = dynamic(
  () => import("@/features/factors/factor-value-plot").then((module) => module.FactorValuePlot),
  { ssr: false, loading: () => <LoadingState>正在打开因子图…</LoadingState> },
);

const number = new Intl.NumberFormat("zh-CN", { maximumSignificantDigits: 8 });

type Props = { client: DataPlatformClient; cacheScope: string; symbol: string };

export function MarketSavedFactors({ client, cacheScope, symbol }: Props) {
  const id = useId();
  const [configuration, setConfiguration] = useState("");
  const configurations = useInfiniteQuery({
    queryKey: ["market-factor-configurations", cacheScope],
    queryFn: ({ pageParam, signal }) => client.listInputConfigurations(pageParam, signal),
    initialPageParam: null as string | null,
    getNextPageParam: (page) => page.next_cursor,
    retry: false,
  });
  const detail = useQuery({
    queryKey: ["market-factor-configuration", cacheScope, configuration],
    queryFn: ({ signal }) => client.getInputConfiguration(configuration, signal),
    enabled: Boolean(configuration),
    retry: false,
  });
  const entries = configurations.data?.pages.flatMap(({ items }) => items) ?? [];
  const includesSymbol = (detail.data?.dataset?.symbols ?? detail.data?.snapshot.selection.symbols)?.includes(symbol);

  return (
    <section className="flex flex-col gap-3 border-t border-border pt-4" aria-labelledby={`${id}-saved-factors`}>
      <div>
        <h3 id={`${id}-saved-factors`} className="font-medium">已保存的 Dataset 因子</h3>
        <p className="text-sm text-muted-foreground">因子值沿用原 Dataset 的价格口径、观测范围和可知时间。</p>
      </div>
      {configurations.isPending ? <LoadingState>正在读取固定输入配置…</LoadingState> : null}
      {configurations.isError ? <DataPlatformErrorState error={configurations.error} onRetry={() => void configurations.refetch()} /> : null}
      {configurations.isSuccess && !entries.length ? (
        <EmptyState title="暂无固定输入配置"
          actionItems={[{ href: "/data/assets?item=cn_a_daily_bars&feature=inputs", label: "查看输入配置" }]} />
      ) : null}
      {entries.length ? (
        <FieldGroup>
          <Field>
            <FieldLabel htmlFor={`${id}-config`}>固定输入配置</FieldLabel>
            <Select value={configuration} onValueChange={setConfiguration}>
              <SelectTrigger id={`${id}-config`} className="w-full"><SelectValue placeholder="选择包含当前标的的配置" /></SelectTrigger>
              <SelectContent><SelectGroup>{entries.map((item) =>
                <SelectItem value={item.id} key={item.id}>{item.name}</SelectItem>,
              )}</SelectGroup></SelectContent>
            </Select>
            {configurations.hasNextPage ? (
              <Button type="button" size="sm" variant="ghost" className="w-fit"
                disabled={configurations.isFetchingNextPage} onClick={() => void configurations.fetchNextPage()}>
                加载更多配置
              </Button>
            ) : null}
          </Field>
        </FieldGroup>
      ) : null}
      {configuration && detail.isPending ? <LoadingState>正在核对固定输入配置…</LoadingState> : null}
      {detail.isError ? <DataPlatformErrorState error={detail.error} onRetry={() => void detail.refetch()} /> : null}
      {detail.data ? !includesSymbol ? <EmptyState title={`所选配置未包含 ${symbol}`} />
        : detail.data.dataset_status !== "saved" ? <EmptyState title="所选配置尚无可读的 Dataset"
          actionItems={[{ href: "/data/assets?item=cn_a_daily_bars&feature=inputs", label: "查看输入配置" }]} />
        : <SavedFactorValues key={configuration} detail={detail.data} client={client} cacheScope={cacheScope} symbol={symbol} />
      : null}
    </section>
  );
}

function SavedFactorValues({ detail, client, cacheScope, symbol }: Props & { detail: OpenApiSchemas["InputConfigurationRead"] }) {
  const factorId = useId();
  const [name, setName] = useState("");
  const config = detail.snapshot.selection;
  const features = config.features ?? [];
  const factor = name || features[0];
  const values = useInfiniteQuery({
    queryKey: ["market-saved-factor-values", cacheScope, detail.id, symbol, factor],
    queryFn: ({ signal, pageParam }) => client.getFactorValues(detail.id, factor, signal,
      config.observation_profile ? { symbols: [symbol], cursor: pageParam } : undefined),
    initialPageParam: null as string | null,
    getNextPageParam: (page) => page.page?.next_cursor,
    enabled: Boolean(factor),
    retry: false,
  });
  const pages = values.data?.pages ?? [];
  const rows = pages.flatMap((page) => page.rows).filter((row) => row.entity_id === symbol);
  const report = pages[0];

  if (!features.length) return <EmptyState title="所选 Dataset 未包含因子" />;
  return (
    <>
      <Field>
        <FieldLabel htmlFor={factorId}>因子</FieldLabel>
        <Select value={factor} onValueChange={setName}>
          <SelectTrigger className="w-full" id={factorId}><SelectValue /></SelectTrigger>
          <SelectContent><SelectGroup>{features.map((item) =>
            <SelectItem value={item} key={item}>{item}</SelectItem>,
          )}</SelectGroup></SelectContent>
        </Select>
      </Field>
      {values.isPending ? <LoadingState>正在读取固定因子值…</LoadingState> : null}
      {values.isError ? <DataPlatformErrorState error={values.error} onRetry={() => void values.refetch()} /> : null}
      {report ? (
        <>
          <p className="text-sm text-muted-foreground">{report.start} 至 {report.end} · 单位 {report.unit ?? "未声明"}</p>
          {rows.some((row) => row.value !== null)
            ? <FactorValuePlot rows={rows} mode="time" unit={report.unit} lines={[{ name: factor, rows }]} />
            : <EmptyState title="当前样本没有可绘制的因子值" />}
          {rows.length ? <details className="text-sm">
            <summary className="cursor-pointer py-2 font-medium">查看因子观测</summary>
            <ul className="divide-y divide-border">
              {rows.map((row) => <li key={row.sample_date} className="flex flex-wrap justify-between gap-2 py-2">
                <span>{row.sample_date}</span>
                <span className="tabular-nums">{row.value == null ? "—" : number.format(row.value)}</span>
                <span className="text-muted-foreground">可知时间 {row.feature_known_at ?? "未提供"}</span>
              </li>)}
            </ul>
          </details> : null}
          {values.hasNextPage ? <Button className="w-fit" size="sm" variant="outline" type="button"
            disabled={values.isFetchingNextPage} onClick={() => void values.fetchNextPage()}>
            加载后续观测
          </Button> : null}
        </>
      ) : null}
    </>
  );
}
