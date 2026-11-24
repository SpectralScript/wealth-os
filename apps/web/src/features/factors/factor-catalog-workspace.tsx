"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";

import { useState } from "react";

import { PageStack } from "@/components/layout/page-layout";
import { Badge } from "@/components/ui/badge";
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
      <header className="flex flex-col gap-2">
        <h1 className="text-3xl font-semibold tracking-tight">因子目录</h1>
        <p className="text-sm text-muted-foreground">
          查阅 WealthQuant 的计算定义和数据要求。评估能力以公共声明为准，实际样本须另在固定输入中检查就绪。
        </p>
        <Button asChild variant="outline" className="mt-1 w-fit"><Link href={factorComparisonHref()}>比较已保存评估</Link></Button>
      </header>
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
      <FieldGroup className="grid gap-4 sm:grid-cols-[minmax(0,1fr)_13rem]">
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
      <p className="text-sm text-muted-foreground" role="status">显示 {matching.length} 项，共 {items.length} 项</p>
      {visible.length ? (
        <>
          <Card>
            <CardContent className="px-4 sm:px-6">
              <ul className="divide-y divide-border" aria-label="因子列表">
                {visible.map((factor) => (
                  <li key={factor.name} className="grid gap-2 py-3 sm:grid-cols-[minmax(0,1fr)_auto] sm:items-start">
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
            <div className="flex flex-wrap items-center gap-2" role="group" aria-label="因子列表分页">
              <Button type="button" size="sm" variant="outline" disabled={currentPage === 0} onClick={() => setPage(currentPage - 1)}>上一页</Button>
              <span className="text-sm text-muted-foreground">{currentPage + 1} / {pageCount}</span>
              <Button type="button" size="sm" variant="outline" disabled={currentPage + 1 === pageCount} onClick={() => setPage(currentPage + 1)}>下一页</Button>
            </div>
          ) : null}
        </>
      ) : items.length ? (
        <EmptyState
          action={<Button type="button" variant="outline" onClick={clearFilters}>清除筛选</Button>}
          title="没有符合条件的因子"
        >
          可以调整关键词或自动评估支持条件。
        </EmptyState>
      ) : (
        <EmptyState title="当前源码未登记因子">请核对当前 WealthQuant 公共因子目录。</EmptyState>
      )}
    </>
  );
}

export function FactorAvailability({ supported }: { supported: boolean }) {
  return <Badge variant={supported ? "secondary" : "outline"}>{supported ? "支持自动评估" : "自动评估受限"}</Badge>;
}
