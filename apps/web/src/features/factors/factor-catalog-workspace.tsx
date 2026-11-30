"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";

import { useState } from "react";

import { PageStack } from "@/components/layout/page-layout";

import { MetricChartButton } from "@/features/metrics/metric-history";
import { PageHeader } from "@/components/layout/page-header";
import { Badge } from "@/components/ui/badge";
import { PagePagination } from "@/components/ui/table-pagination";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { useSession } from "@/features/auth/session-context";
import { fetchFactorCatalog } from "@/lib/api/factor-catalog";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import { factorComparisonHref } from "@/lib/api/factor-comparisons";

import { FactorReadError } from "./factor-read-error";

const PAGE_SIZE = 16;

export function FactorCatalogWorkspace() {
  const { accessToken, user } = useSession();
  const catalog = useQuery({
    queryKey: ["factor-catalog", user?.id],
    queryFn: ({ signal }) => fetchFactorCatalog(accessToken!, signal),
    enabled: Boolean(accessToken),
    retry: false,
  });

  return (
    <PageStack>
      <PageHeader
        actions={<>
          <MetricChartButton title="因子与指标图表">打开指标图表</MetricChartButton>
          <Button asChild size="sm" variant="outline"><Link href="/quant/factors/research">因子研究卡片</Link></Button>
          <Button asChild size="sm" variant="outline"><Link href={factorComparisonHref()}>比较已保存评估</Link></Button>
        </>}
        title="因子目录"
        description="两种策略共用这里的因子和指标。在因子详情查看定义、数据覆盖和远期收益评估。"
      />
      {!accessToken || catalog.isPending ? (
        <LoadingState>正在读取因子目录</LoadingState>
      ) : catalog.isError ? (
        <FactorReadError error={catalog.error} retry={() => void catalog.refetch()} />
      ) : (
        <CatalogResults items={catalog.data.items} key={user?.id} />
      )}
    </PageStack>
  );
}

function CatalogResults({ items }: { items: OpenApiSchemas["FactorSummaryRead"][] }) {
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("all");
  const [page, setPage] = useState(0);
  const term = search.trim().toLowerCase();
  const matching = items.filter((item) => (
    (status === "all" || (status === "supported") === (item.availability_reason === null)) &&
    (item.name.includes(term) || item.description.toLowerCase().includes(term))
  ));
  const pageCount = Math.max(1, Math.ceil(matching.length / PAGE_SIZE));
  const currentPage = Math.min(page, pageCount - 1);
  const visible = matching.slice(currentPage * PAGE_SIZE, (currentPage + 1) * PAGE_SIZE);

  function clearFilters() {
    setSearch("");
    setStatus("all");
    setPage(0);
  }

  return (
    <>
      <Card variant="flat">
        <CardContent className="flex flex-col gap-3">
          <FieldGroup layout="search">
            <Field>
              <FieldLabel htmlFor="factor-search">搜索因子</FieldLabel>
              <Input
                id="factor-search"
                type="search"
                placeholder="输入因子标识或定义关键词"
                value={search}
                onChange={(event) => { setSearch(event.target.value); setPage(0); }}
              />
            </Field>
            <Field>
              <FieldLabel htmlFor="factor-availability">自动评估支持</FieldLabel>
              <Select value={status} onValueChange={(value) => { setStatus(value); setPage(0); }}>
                <SelectTrigger id="factor-availability"><SelectValue /></SelectTrigger>
                <SelectContent><SelectGroup>
                  <SelectItem value="all">全部因子</SelectItem>
                  <SelectItem value="supported">支持自动评估</SelectItem>
                  <SelectItem value="limited">自动评估受限</SelectItem>
                </SelectGroup></SelectContent>
              </Select>
            </Field>
          </FieldGroup>
          <p className="border-t pt-3 text-xs tabular-nums text-muted-foreground" role="status">显示 {matching.length} 项，共 {items.length} 项</p>
        </CardContent>
      </Card>
      {visible.length ? (
        <>
          <Card>
            <CardContent className="px-4 py-1 sm:px-5">
              <ul className="divide-y divide-border" aria-label="因子列表">
                {visible.map((factor) => (
                  <li key={factor.name} className="grid grid-cols-[minmax(0,1fr)_auto] items-start gap-3 py-3.5 sm:py-4">
                    <div className="flex min-w-0 flex-col gap-1">
                      <Link className="w-fit break-all font-medium text-primary underline-offset-4 hover:underline" href={`/quant/factors/${factor.name}`}>
                        {factor.name}
                      </Link>
                      <p className="text-sm text-muted-foreground">{factor.description}</p>
                      {factor.availability_reason ? <p className="break-words text-sm text-muted-foreground">{factor.availability_reason}</p> : null}
                    </div>
                    <FactorAvailability supported={factor.availability_reason === null} />
                  </li>
                ))}
              </ul>
            </CardContent>
          </Card>
          {pageCount > 1 ? (
            <PagePagination label="因子列表" page={currentPage} hasNext={currentPage + 1 < pageCount}
              description={`第 ${currentPage + 1} 页，共 ${pageCount} 页`} onPageChange={setPage} />
          ) : null}
        </>
      ) : items.length ? (
        <EmptyState
          action={<Button type="button" variant="outline" onClick={clearFilters}>清除筛选</Button>}
          title="没有符合条件的因子"
        />
      ) : (
        <EmptyState title="当前源码未登记因子">请核对当前 WealthQuant 公共因子目录。</EmptyState>
      )}
    </>
  );
}

export function FactorAvailability({ supported }: { supported: boolean }) {
  return <Badge variant={supported ? "secondary" : "outline"}>{supported ? "支持自动评估" : "自动评估受限"}</Badge>;
}
