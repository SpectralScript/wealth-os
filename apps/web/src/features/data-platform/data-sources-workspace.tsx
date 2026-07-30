"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useSearchParams } from "next/navigation";

import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { LoadingState } from "@/components/ui/feedback-state";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { LoginRequiredState } from "@/features/auth/login-required-state";
import {
  DataPlatformEmptyState,
  DataPlatformErrorState,
  DataPlatformStatus,
  formatDataPlatformDateTime,
} from "@/features/data-platform/data-platform-presenters";
import { DataPlatformWorkspaceFrame } from "@/features/data-platform/data-platform-workspace-frame";
import { useDataPlatformClient } from "@/features/data-platform/use-data-platform-client";
import type { SourceListQuery } from "@/lib/api/data-platform";
import { dataPlatformQueryKeys } from "@/lib/data-platform-query-keys";

export function DataSourcesWorkspace() {
  const searchParams = useSearchParams();
  const { client, isAuthenticated } = useDataPlatformClient();
  const query: SourceListQuery = {
    connectorCode: searchParams.get("connector"),
    enabled:
      searchParams.get("enabled") === null
        ? null
        : searchParams.get("enabled") === "true",
    environment: searchParams.get("environment"),
    healthStatus: searchParams.get("health"),
    limit: 100,
    search: searchParams.get("q"),
  };
  const sourcesQuery = useQuery({
    enabled: Boolean(client),
    queryFn: ({ signal }) => client!.listSources(query, signal),
    queryKey: dataPlatformQueryKeys.sources.list(query),
  });

  if (!isAuthenticated || !client) {
    return <LoginRequiredState>登录后才能查看目标数据来源。</LoginRequiredState>;
  }

  return (
    <DataPlatformWorkspaceFrame
      description="查看已配置 Source、运行环境、健康与凭证配置状态；来源角色由资产政策决定。"
      title="数据来源"
    >
      <Card>
        <CardHeader>
          <CardTitle>Source 目录</CardTitle>
          <CardDescription>
            Source 只代表连接配置，不在全局声明 primary、fallback 或 cross-check 角色。
          </CardDescription>
        </CardHeader>
        <CardContent>
          {sourcesQuery.isPending ? <LoadingState>正在加载 Source 目录…</LoadingState> : null}
          {sourcesQuery.isError ? (
            <DataPlatformErrorState
              error={sourcesQuery.error}
              onRetry={() => void sourcesQuery.refetch()}
            />
          ) : null}
          {sourcesQuery.data?.items.length === 0 ? (
            <DataPlatformEmptyState
              action={
                <Button onClick={() => void sourcesQuery.refetch()} size="sm" type="button">
                  重新检查来源
                </Button>
              }
              title="尚未配置 Source"
            >
              请由管理员先在目标数据平台登记连接器凭证引用和非敏感配置。
            </DataPlatformEmptyState>
          ) : null}
          {sourcesQuery.data && sourcesQuery.data.items.length > 0 ? (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Source</TableHead>
                  <TableHead>Connector</TableHead>
                  <TableHead>环境</TableHead>
                  <TableHead>健康</TableHead>
                  <TableHead>凭证</TableHead>
                  <TableHead>最近检查</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {sourcesQuery.data.items.map(({ source }) => (
                  <TableRow key={source.id}>
                    <TableCell>
                      <Button asChild className="h-auto justify-start p-0" variant="link">
                        <Link href={`/data/sources/${encodeURIComponent(source.id)}`}>
                          {source.name}
                        </Link>
                      </Button>
                      <p className="font-mono text-xs text-muted-foreground">
                        {source.source_key}
                      </p>
                    </TableCell>
                    <TableCell>
                      {source.connector_code} r{source.connector_revision}
                    </TableCell>
                    <TableCell>{source.environment}</TableCell>
                    <TableCell>
                      <DataPlatformStatus status={source.health_status} />
                    </TableCell>
                    <TableCell>{source.credential_configured ? "已配置" : "未配置"}</TableCell>
                    <TableCell>{formatDataPlatformDateTime(source.last_checked_at)}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          ) : null}
        </CardContent>
      </Card>
    </DataPlatformWorkspaceFrame>
  );
}
