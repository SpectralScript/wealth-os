"use client";

import { useMutation, useQuery, type UseQueryResult } from "@tanstack/react-query";
import { useSearchParams } from "next/navigation";
import { useMemo, useState } from "react";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { LoadingState } from "@/components/ui/feedback-state";
import { useNotifications } from "@/components/ui/notification";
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
  dataPlatformEnvironmentLabel,
  DataPlatformErrorState,
  DataPlatformStatus,
  formatDataPlatformDateTime,
} from "@/features/data-platform/data-platform-presenters";
import {
  DataSourceConnectorPickerDialog,
  DataSourceCreateDialog,
  sourceConnectorName,
} from "@/features/data-platform/data-source-create-dialog";
import { ConnectionTestDetails } from "@/features/data-platform/data-source-connection-test-details";
import {
  DataSourceDeleteDialog,
  DataSourceManageDialog,
  type DataSourceDialogMode,
} from "@/features/data-platform/data-source-manage-dialog";
import { DataPlatformWorkspaceFrame } from "@/features/data-platform/data-platform-workspace-frame";
import { useDataPlatformClient } from "@/features/data-platform/use-data-platform-client";
import type { SourceListQuery } from "@/lib/api/data-platform";
import { dataPlatformQueryKeys } from "@/lib/data-platform-query-keys";
import type {
  DataSourceCatalogRead,
  DataSourcePageRead,
  SourceConnectorRead,
  SourceHealthCheckBatchRead,
} from "@/types/data-platform";

type ManageDialogState = {
  mode: DataSourceDialogMode;
  source: DataSourceCatalogRead;
} | null;

type HealthResultDialogState = {
  result: SourceHealthCheckBatchRead;
  source: DataSourceCatalogRead;
} | null;

export function DataSourcesWorkspace() {
  const searchParams = useSearchParams();
  const { client, isAuthenticated } = useDataPlatformClient();
  const [connectorPickerOpen, setConnectorPickerOpen] = useState(false);
  const [createConnector, setCreateConnector] = useState<SourceConnectorRead | null>(null);
  const [manageDialog, setManageDialog] = useState<ManageDialogState>(null);
  const [deleteSource, setDeleteSource] = useState<DataSourceCatalogRead | null>(null);
  const [healthResultDialog, setHealthResultDialog] =
    useState<HealthResultDialogState>(null);
  const query: SourceListQuery = {
    connectorCode: searchParams.get("connector"),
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
  const connectorsQuery = useQuery({
    enabled: Boolean(client),
    queryFn: ({ signal }) => client!.listSourceConnectors(signal),
    queryKey: dataPlatformQueryKeys.sources.connectors(),
  });
  const connectors = useMemo(
    () => sortSourceConnectors(connectorsQuery.data ?? []),
    [connectorsQuery.data],
  );

  if (!isAuthenticated || !client) {
    return <LoginRequiredState>登录后才能查看外部数据源。</LoginRequiredState>;
  }

  return (
    <DataPlatformWorkspaceFrame
      description="管理 AKShare、TuShare 等外部来源的连接配置、凭证、健康检查和原始 API 目录。标准数据按照各自固定的来源与转换规则调用这些连接；外部返回值只在转换过程中短暂使用，平台仅保存转换后的标准数据。"
      title="外部数据源"
    >
      <ConfiguredSources
        connectorsError={connectorsQuery.error}
        connectorsPending={connectorsQuery.isPending}
        connectors={connectors}
        onConfigure={(source) => setManageDialog({ mode: "configure", source })}
        onDelete={setDeleteSource}
        onDetails={(source) => setManageDialog({ mode: "details", source })}
        onHealthResult={(source, result) => setHealthResultDialog({ result, source })}
        onRefresh={() => void sourcesQuery.refetch()}
        onRetryConnectors={() => void connectorsQuery.refetch()}
        onStartCreate={() => setConnectorPickerOpen(true)}
        sourcesQuery={sourcesQuery}
      />

      <DataSourceCreateDialog
        connector={createConnector}
        key={
          createConnector
            ? `${createConnector.code}:${createConnector.revision}`
            : "source-create-closed"
        }
        onOpenChange={(open) => {
          if (!open) {
            setCreateConnector(null);
          }
        }}
        open={createConnector !== null}
      />
      <DataSourceConnectorPickerDialog
        connectors={connectors}
        onOpenChange={setConnectorPickerOpen}
        onSelect={(connector) => {
          setConnectorPickerOpen(false);
          setCreateConnector(connector);
        }}
        open={connectorPickerOpen}
      />
      <DataSourceManageDialog
        connector={
          connectors.find(
            (item) =>
              item.code === manageDialog?.source.source.connector_code &&
              item.revision === manageDialog?.source.source.connector_revision,
          ) ?? null
        }
        mode={manageDialog?.mode ?? null}
        onOpenChange={(open) => {
          if (!open) {
            setManageDialog(null);
          }
        }}
        source={manageDialog?.source ?? null}
      />
      <DataSourceDeleteDialog
        onOpenChange={(open) => {
          if (!open) {
            setDeleteSource(null);
          }
        }}
        open={deleteSource !== null}
        source={deleteSource}
      />
      <Dialog
        onOpenChange={(open) => {
          if (!open) {
            setHealthResultDialog(null);
          }
        }}
        open={healthResultDialog !== null}
      >
        <DialogContent className="max-h-[calc(100dvh-2rem)] w-[calc(100%-2rem)] overflow-x-hidden overflow-y-auto overscroll-contain sm:max-w-3xl">
          <DialogHeader>
            <DialogTitle>连接测试详情</DialogTitle>
            <DialogDescription>
              {healthResultDialog?.source.source.name} 的连接测试结果已保存，并已同步更新健康状态。
            </DialogDescription>
          </DialogHeader>
          <ConnectionTestDetails
            connector={
              connectors.find(
                (item) =>
                  item.code === healthResultDialog?.source.source.connector_code &&
                  item.revision === healthResultDialog?.source.source.connector_revision,
              ) ?? null
            }
            healthResult={healthResultDialog?.result}
            pending={false}
          />
          <DialogFooter>
            <Button onClick={() => setHealthResultDialog(null)} type="button" variant="outline">
              关闭
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </DataPlatformWorkspaceFrame>
  );
}

function ConfiguredSources({
  connectors,
  connectorsError,
  connectorsPending,
  onConfigure,
  onDelete,
  onDetails,
  onHealthResult,
  onRefresh,
  onRetryConnectors,
  onStartCreate,
  sourcesQuery,
}: {
  connectors: SourceConnectorRead[];
  connectorsError: Error | null;
  connectorsPending: boolean;
  onConfigure: (source: DataSourceCatalogRead) => void;
  onDelete: (source: DataSourceCatalogRead) => void;
  onDetails: (source: DataSourceCatalogRead) => void;
  onHealthResult: (
    source: DataSourceCatalogRead,
    result: SourceHealthCheckBatchRead,
  ) => void;
  onRefresh: () => void;
  onRetryConnectors: () => void;
  onStartCreate: () => void;
  sourcesQuery: UseQueryResult<DataSourcePageRead, Error>;
}) {
  const { client } = useDataPlatformClient();
  const { notify } = useNotifications();
  const items = sourcesQuery.data?.items ?? [];
  const canCreateSource = Boolean(firstConfigurableConnector(connectors));
  const canManageAnySource = items.some((item) =>
    item.allowed_actions.some((action) =>
      ["health_check", "update", "delete"].includes(action),
    ),
  );
  const healthMutation = useMutation({
    mutationFn: (source: DataSourceCatalogRead) =>
      client!.runSourceHealthCheck(source.source.id, {}),
    onSuccess: (result, source) => {
      onHealthResult(source, result);
      const passed = result.results.filter((item) => item.status === "healthy").length;
      notify({
        message:
          passed === result.results.length
            ? `连接测试通过，共检查 ${passed} 项。`
            : `连接测试完成，${passed}/${result.results.length} 项通过。请根据测试详情排查。`,
        variant: passed === result.results.length ? "success" : "info",
      });
      onRefresh();
    },
    onError: (error) => {
      notify({
        message: error instanceof Error ? error.message : "连接测试未完成，请稍后重试。",
        variant: "error",
      });
    },
  });
  return (
    <Card>
      <CardHeader>
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="flex flex-col gap-1.5">
            <CardTitle>已配置的数据源</CardTitle>
            <CardDescription>
              健康状态以最近一次连接测试或定期健康检查的结果为准；系统会按照各数据源设置的间隔自动检查。
            </CardDescription>
          </div>
          <div className="flex flex-wrap gap-2">
            <Button onClick={onRefresh} size="sm" type="button" variant="outline">
              刷新列表
            </Button>
            <Button
              disabled={connectorsPending || !canCreateSource}
              onClick={onStartCreate}
              size="sm"
              type="button"
            >
              {connectorsPending ? "正在加载连接器" : "添加数据源"}
            </Button>
          </div>
        </div>
      </CardHeader>
      <CardContent>
        {sourcesQuery.isPending ? <LoadingState>正在加载外部数据源…</LoadingState> : null}
        {sourcesQuery.isError ? (
          <DataPlatformErrorState error={sourcesQuery.error} onRetry={onRefresh} />
        ) : null}
        {connectorsError ? (
          <DataPlatformErrorState error={connectorsError} onRetry={onRetryConnectors} />
        ) : null}
        {!sourcesQuery.isPending &&
        !sourcesQuery.isError &&
        !connectorsPending &&
        !canCreateSource &&
        items.length > 0 &&
        !canManageAnySource ? (
          <Alert className="mb-4">
            <AlertTitle>当前账号为只读访问</AlertTitle>
            <AlertDescription>
              可以查看连接状态、配置摘要和原始 API 目录；测试连接、修改配置、添加或删除数据源需要数据源管理权限。
            </AlertDescription>
          </Alert>
        ) : null}
        {!sourcesQuery.isPending && !sourcesQuery.isError && items.length === 0 ? (
          <DataPlatformEmptyState
            action={
              <Button
                disabled={!canCreateSource}
                onClick={onStartCreate}
                size="sm"
                type="button"
              >
                配置第一个数据源
              </Button>
            }
            title="还没有外部数据源"
          >
            选择本机已安装的来源包并填写连接参数。保存前可以先测试连接是否可用。
          </DataPlatformEmptyState>
        ) : null}
        {items.length > 0 ? (
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>外部数据源</TableHead>
                <TableHead>连接器</TableHead>
                <TableHead>环境</TableHead>
                <TableHead>健康状态</TableHead>
                <TableHead>最近检查时间</TableHead>
                <TableHead>健康检查间隔</TableHead>
                <TableHead className="text-right">操作</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {items.map((item) => (
                <TableRow key={item.source.id}>
                  <TableCell>
                    <p className="font-medium">{item.source.name}</p>
                    <p className="font-mono text-xs text-muted-foreground">
                      {item.source.source_key}
                    </p>
                  </TableCell>
                  <TableCell>
                    {connectorVersionLabel(item, connectors)}
                  </TableCell>
                  <TableCell>{dataPlatformEnvironmentLabel(item.source.environment)}</TableCell>
                  <TableCell>
                    <DataPlatformStatus status={item.source.health_status} />
                  </TableCell>
                  <TableCell>
                    {formatDataPlatformDateTime(item.source.last_checked_at)}
                  </TableCell>
                  <TableCell>
                    {healthCheckIntervalLabel(item.source.health_check_interval_seconds)}
                  </TableCell>
                  <TableCell>
                    <div className="flex justify-end gap-1">
                      <Button
                        disabled={
                          !item.allowed_actions.includes("health_check") ||
                          healthMutation.isPending
                        }
                        onClick={() => healthMutation.mutate(item)}
                        size="sm"
                        type="button"
                        variant="ghost"
                      >
                        {healthMutation.isPending &&
                        healthMutation.variables?.source.id === item.source.id
                          ? "正在测试"
                          : "测试连接"}
                      </Button>
                      <Button
                        disabled={!item.allowed_actions.includes("update")}
                        onClick={() => onConfigure(item)}
                        size="sm"
                        type="button"
                        variant="ghost"
                      >
                        配置
                      </Button>
                      <Button
                        onClick={() => onDetails(item)}
                        size="sm"
                        type="button"
                        variant="ghost"
                      >
                        详情
                      </Button>
                      <Button
                        className="text-destructive hover:text-destructive"
                        disabled={!item.allowed_actions.includes("delete")}
                        onClick={() => onDelete(item)}
                        size="sm"
                        type="button"
                        variant="ghost"
                      >
                        删除
                      </Button>
                    </div>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        ) : null}
      </CardContent>
    </Card>
  );
}

function healthCheckIntervalLabel(seconds: number) {
  if (seconds % 86400 === 0) {
    return `每 ${seconds / 86400} 天`;
  }
  if (seconds % 3600 === 0) {
    return `每 ${seconds / 3600} 小时`;
  }
  return `每 ${Math.round(seconds / 60)} 分钟`;
}

function sortSourceConnectors(connectors: SourceConnectorRead[]) {
  const order = new Map([
    ["akshare", 0],
    ["tushare", 1],
  ]);
  return [...connectors].sort(
    (left, right) =>
      (order.get(left.code) ?? 99) - (order.get(right.code) ?? 99) ||
      left.code.localeCompare(right.code),
  );
}

function firstConfigurableConnector(connectors: SourceConnectorRead[]) {
  return connectors.find((item) => item.allowed_actions.includes("create_source")) ?? null;
}

function connectorVersionLabel(
  source: DataSourceCatalogRead,
  connectors: SourceConnectorRead[],
) {
  const connector = connectors.find(
    (item) =>
      item.code === source.source.connector_code &&
      item.revision === source.source.connector_revision,
  );
  return connector?.version_label ?? sourceConnectorName(source.source.connector_code);
}
