"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { FormEvent, useState } from "react";

import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { LoadingState } from "@/components/ui/feedback-state";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { LoginRequiredState } from "@/features/auth/login-required-state";
import { DataPlatformWorkspaceFrame } from "@/features/data-platform/data-platform-workspace-frame";
import {
  DataPlatformEmptyState,
  DataPlatformErrorState,
  DataPlatformStatus,
  formatDataPlatformDateTime,
} from "@/features/data-platform/data-platform-presenters";
import { useDataPlatformClient } from "@/features/data-platform/use-data-platform-client";
import type { AssetListQuery } from "@/lib/api/data-platform";
import { dataPlatformQueryKeys } from "@/lib/data-platform-query-keys";

export function DataAssetsWorkspace() {
  const pathname = usePathname();
  const router = useRouter();
  const searchParams = useSearchParams();
  const { client, isAuthenticated } = useDataPlatformClient();
  const [search, setSearch] = useState(searchParams.get("q") ?? "");
  const [assetKind, setAssetKind] = useState(searchParams.get("kind") ?? "all");
  const query: AssetListQuery = {
    assetKind: searchParams.get("kind"),
    cursor: searchParams.get("cursor"),
    domain: searchParams.get("domain"),
    lifecycleStatus: searchParams.get("status"),
    limit: 50,
    search: searchParams.get("q"),
  };
  const assetsQuery = useQuery({
    enabled: Boolean(client),
    queryFn: ({ signal }) => client!.listAssets(query, signal),
    queryKey: dataPlatformQueryKeys.assets.list(query),
  });

  if (!isAuthenticated || !client) {
    return <LoginRequiredState>登录后才能查看目标数据资产目录。</LoginRequiredState>;
  }

  function applyFilters(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const next = new URLSearchParams(searchParams.toString());
    setOrDelete(next, "q", search.trim());
    setOrDelete(next, "kind", assetKind === "all" ? "" : assetKind);
    next.delete("cursor");
    router.replace(`${pathname}?${next.toString()}`);
  }

  function showNextPage() {
    const nextCursor = assetsQuery.data?.next_cursor;
    if (!nextCursor) {
      return;
    }
    const next = new URLSearchParams(searchParams.toString());
    next.set("cursor", nextCursor);
    router.replace(`${pathname}?${next.toString()}`);
  }

  return (
    <DataPlatformWorkspaceFrame
      description="从资产角度查看稳定身份、契约定义、目录健康和可执行动作。"
      title="数据资产"
    >
      <Card>
        <CardHeader>
          <CardTitle>筛选资产目录</CardTitle>
          <CardDescription>筛选和分页参数保存在 URL，刷新或分享页面不会丢失上下文。</CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={applyFilters}>
            <FieldGroup className="grid gap-4 md:grid-cols-[minmax(0,1fr)_14rem_auto] md:items-end">
              <Field>
                <FieldLabel htmlFor="asset-search">名称或资产 key</FieldLabel>
                <Input
                  id="asset-search"
                  onChange={(event) => setSearch(event.target.value)}
                  placeholder="例如 cn_a_daily_bars"
                  value={search}
                />
              </Field>
              <Field>
                <FieldLabel htmlFor="asset-kind">资产类型</FieldLabel>
                <Select onValueChange={setAssetKind} value={assetKind}>
                  <SelectTrigger id="asset-kind">
                    <SelectValue placeholder="全部类型" />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectGroup>
                      <SelectItem value="all">全部类型</SelectItem>
                      <SelectItem value="fact">事实</SelectItem>
                      <SelectItem value="dimension">维度</SelectItem>
                      <SelectItem value="event">事件</SelectItem>
                    </SelectGroup>
                  </SelectContent>
                </Select>
              </Field>
              <Button type="submit">应用筛选</Button>
            </FieldGroup>
          </form>
        </CardContent>
      </Card>

      {assetsQuery.isPending ? <LoadingState>正在加载目标资产目录…</LoadingState> : null}
      {assetsQuery.isError ? (
        <DataPlatformErrorState
          error={assetsQuery.error}
          onRetry={() => void assetsQuery.refetch()}
        />
      ) : null}
      {assetsQuery.data && assetsQuery.data.items.length === 0 ? (
        <DataPlatformEmptyState
          action={
            <Button onClick={() => void assetsQuery.refetch()} size="sm" type="button">
              重新检查目录
            </Button>
          }
          title="没有匹配的数据资产"
        >
          调整筛选条件，或确认目标 catalog 已完成部署。
        </DataPlatformEmptyState>
      ) : null}
      {assetsQuery.data && assetsQuery.data.items.length > 0 ? (
        <Card>
          <CardHeader>
            <CardTitle>资产目录</CardTitle>
            <CardDescription>
              共 {assetsQuery.data.total} 项；健康与用途适用性在详情中分别评估。
            </CardDescription>
          </CardHeader>
          <CardContent className="flex flex-col gap-4">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>数据资产</TableHead>
                  <TableHead>领域 / 类型</TableHead>
                  <TableHead>生命周期</TableHead>
                  <TableHead>负责人</TableHead>
                  <TableHead>创建时间</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {assetsQuery.data.items.map((asset) => (
                  <TableRow key={asset.id}>
                    <TableCell>
                      <Button asChild className="h-auto justify-start p-0" variant="link">
                        <Link href={`/data/assets/${encodeURIComponent(asset.asset_key)}`}>
                          {asset.name}
                        </Link>
                      </Button>
                      <p className="font-mono text-xs text-muted-foreground">{asset.asset_key}</p>
                    </TableCell>
                    <TableCell>
                      {asset.domain} / {asset.asset_kind}
                    </TableCell>
                    <TableCell>
                      <DataPlatformStatus status={asset.lifecycle_status} />
                    </TableCell>
                    <TableCell>{asset.owner}</TableCell>
                    <TableCell>{formatDataPlatformDateTime(asset.created_at)}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
            {assetsQuery.data.next_cursor ? (
              <Button className="self-start" onClick={showNextPage} type="button" variant="outline">
                下一页
              </Button>
            ) : null}
          </CardContent>
        </Card>
      ) : null}
    </DataPlatformWorkspaceFrame>
  );
}

function setOrDelete(params: URLSearchParams, key: string, value: string) {
  if (value) {
    params.set(key, value);
  } else {
    params.delete(key);
  }
}
