"use client";

import { useMutation, useQuery } from "@tanstack/react-query";
import { Database, ExternalLink, Power, RefreshCw, Settings2 } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import type { ReactNode } from "react";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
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
import { Separator } from "@/components/ui/separator";
import { LoginRequiredState } from "@/features/auth/login-required-state";
import { ConnectionTestDetails } from "@/features/data-platform/data-source-connection-test-details";
import {
  DataSourceConfigurationDialog,
  sourceConnectorName,
} from "@/features/data-platform/data-source-configuration-dialog";
import {
  DataPlatformEmptyState,
  dataPlatformEnvironmentLabel,
  DataPlatformErrorState,
  DataPlatformStatus,
  formatDataPlatformDateTime,
} from "@/features/data-platform/data-platform-presenters";
import { DataPlatformWorkspaceFrame } from "@/features/data-platform/data-platform-workspace-frame";
import { SourceApiCatalogDialog } from "@/features/data-platform/source-api-catalog-dialog";
import { useDataPlatformClient } from "@/features/data-platform/use-data-platform-client";
import { dataPlatformQueryKeys } from "@/lib/data-platform-query-keys";
import type {
  DataSourceCatalogRead,
  SourceConnectorRead,
  SourceHealthCheckBatchRead,
} from "@/types/data-platform";

type HealthResultDialogState = {
  result: SourceHealthCheckBatchRead;
  source: DataSourceCatalogRead;
} | null;

export function DataSourcesWorkspace() {
  const { client, isAuthenticated } = useDataPlatformClient();
  const { notify } = useNotifications();
  const [selectedConnectorCode, setSelectedConnectorCode] = useState<string | null>(null);
  const [configurationConnector, setConfigurationConnector] =
    useState<SourceConnectorRead | null>(null);
  const [healthResultDialog, setHealthResultDialog] =
    useState<HealthResultDialogState>(null);
  const sourcesQuery = useQuery({
    enabled: Boolean(client),
    queryFn: ({ signal }) => client!.listSources({ limit: 100 }, signal),
    queryKey: dataPlatformQueryKeys.sources.list({ limit: 100 }),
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
  const sources = useMemo(() => sourcesQuery.data?.items ?? [], [sourcesQuery.data]);
  const sourceByConnector = useMemo(
    () => new Map(sources.map((item) => [item.source.connector_code, item])),
    [sources],
  );

  useEffect(() => {
    if (connectors.length === 0) return;
    if (connectors.some((item) => item.code === selectedConnectorCode)) return;
    setSelectedConnectorCode(connectors[0].code);
  }, [connectors, selectedConnectorCode]);

  const selectedConnector =
    connectors.find((item) => item.code === selectedConnectorCode) ?? connectors[0] ?? null;
  const selectedSource = selectedConnector
    ? sourceByConnector.get(selectedConnector.code) ?? null
    : null;
  const healthMutation = useMutation({
    mutationFn: (source: DataSourceCatalogRead) =>
      client!.runSourceHealthCheck(source.source.id, {}),
    onSuccess: (result, source) => {
      setHealthResultDialog({ result, source });
      const passed = result.results.filter((item) => item.status === "healthy").length;
      notify({
        message:
          passed === result.results.length
            ? `连接测试通过，共检查 ${passed} 项。`
            : `连接测试完成，${passed}/${result.results.length} 项通过。请根据详情排查。`,
        variant: passed === result.results.length ? "success" : "info",
      });
      void sourcesQuery.refetch();
    },
    onError: (error) => {
      notify({
        message: error instanceof Error ? error.message : "连接测试未完成，请稍后重试。",
        variant: "error",
      });
    },
  });
  const enabledMutation = useMutation({
    mutationFn: (source: DataSourceCatalogRead) =>
      client!.setSourceEnabled(source.source.id, {
        enabled: !source.source.enabled,
        expected_lock_version: source.source.lock_version,
      }),
    onError: (error) => {
      notify({
        message: error instanceof Error ? error.message : "无法更新数据源状态。",
        variant: "error",
      });
    },
    onSuccess: (updated) => {
      notify({
        message: updated.source.enabled
          ? "数据源已启用，将按配置周期检查连接健康。"
          : "数据源已禁用，不再读取数据或执行定期健康检查。",
        variant: "success",
      });
      void sourcesQuery.refetch();
    },
  });

  if (!isAuthenticated || !client) {
    return <LoginRequiredState>登录后才能查看外部数据源。</LoginRequiredState>;
  }

  const pending = sourcesQuery.isPending || connectorsQuery.isPending;
  const error = sourcesQuery.error ?? connectorsQuery.error;

  return (
    <DataPlatformWorkspaceFrame
      description="数据源是平台内置连接器的固定配置。左侧选择来源，右侧完成配置、启用或禁用，并查看连接健康和标准数据引用 API。"
      title="外部数据源"
    >
      <Alert>
        <Database aria-hidden="true" />
        <AlertTitle>一个连接器，一份固定配置</AlertTitle>
        <AlertDescription>
          每类连接器永久只有一份配置。禁用不会改变标准数据的固定来源，也不会触发切源；已有 L2 分区和 L1 来源副本仍可读取，只有需要访问外部来源的新拉取及健康检查会停止。
        </AlertDescription>
      </Alert>

      <Card className="overflow-hidden">
        <CardHeader className="gap-3 border-b sm:flex-row sm:items-center sm:justify-between">
          <div className="flex min-w-0 flex-col gap-1.5">
            <CardTitle>数据源连接器</CardTitle>
            <CardDescription>
              选择左侧数据源，在右侧完成配置、连接测试和 API 能力查看。
            </CardDescription>
          </div>
          <Button
            disabled={pending}
            onClick={() => {
              void sourcesQuery.refetch();
              void connectorsQuery.refetch();
            }}
            size="sm"
            type="button"
            variant="outline"
          >
            <RefreshCw aria-hidden="true" className="size-4" />
            刷新
          </Button>
        </CardHeader>

        {pending ? (
          <CardContent className="flex min-h-80 items-center justify-center p-6">
            <LoadingState>正在加载数据源连接器…</LoadingState>
          </CardContent>
        ) : null}
        {error ? (
          <CardContent className="p-6">
            <DataPlatformErrorState
              error={error}
              onRetry={() => {
                void sourcesQuery.refetch();
                void connectorsQuery.refetch();
              }}
            />
          </CardContent>
        ) : null}
        {!pending && !error && connectors.length === 0 ? (
          <CardContent className="p-6">
            <DataPlatformEmptyState title="没有可用的数据源连接器">
              请先安装并发布受支持的来源包连接器。
            </DataPlatformEmptyState>
          </CardContent>
        ) : null}
        {!pending && !error && connectors.length > 0 ? (
          <CardContent className="grid min-h-[620px] p-0 lg:grid-cols-[300px_minmax(0,1fr)]">
            <nav
              aria-label="数据源列表"
              className="max-h-80 overflow-y-auto border-b p-3 lg:max-h-none lg:border-b-0 lg:border-r"
            >
              <p className="px-2 pb-2 text-xs font-medium text-muted-foreground">
                已配置 {sources.length} / {connectors.length}
              </p>
              <div className="flex flex-col gap-1">
                {connectors.map((connector) => {
                  const source = sourceByConnector.get(connector.code) ?? null;
                  return (
                    <Button
                      className="h-auto min-w-0 justify-start whitespace-normal px-3 py-3 text-left"
                      key={`${connector.code}:${connector.revision}`}
                      onClick={() => setSelectedConnectorCode(connector.code)}
                      type="button"
                      variant={selectedConnector?.code === connector.code ? "secondary" : "ghost"}
                    >
                      <span className="flex min-w-0 flex-1 flex-col gap-1.5">
                        <span className="flex min-w-0 items-center justify-between gap-2">
                          <span className="truncate font-medium">
                            {sourceConnectorName(connector.code)}
                          </span>
                          <Badge variant={source ? "secondary" : "outline"}>
                            {source
                              ? source.source.enabled
                                ? "已启用"
                                : "已禁用"
                              : "待配置"}
                          </Badge>
                        </span>
                        <span className="flex items-center justify-between gap-2 text-xs font-normal text-muted-foreground">
                          <span className="truncate">{connector.version_label}</span>
                          {source ? <DataPlatformStatus status={source.source.health_status} /> : null}
                        </span>
                      </span>
                    </Button>
                  );
                })}
              </div>
            </nav>

            <section aria-label="数据源详情" className="min-w-0 overflow-y-auto p-5 lg:p-6">
              {selectedConnector ? (
                <ConnectorDetails
                  connector={selectedConnector}
                  healthPending={healthMutation.isPending}
                  onConfigure={() => setConfigurationConnector(selectedConnector)}
                  onHealthCheck={() => {
                    if (selectedSource) healthMutation.mutate(selectedSource);
                  }}
                  onToggleEnabled={() => {
                    if (selectedSource) enabledMutation.mutate(selectedSource);
                  }}
                  source={selectedSource}
                  togglePending={enabledMutation.isPending}
                />
              ) : null}
            </section>
          </CardContent>
        ) : null}
      </Card>

      <DataSourceConfigurationDialog
        connector={configurationConnector}
        onOpenChange={(open) => {
          if (!open) setConfigurationConnector(null);
        }}
        open={configurationConnector !== null}
        source={
          configurationConnector
            ? sourceByConnector.get(configurationConnector.code) ?? null
            : null
        }
      />
      <Dialog
        onOpenChange={(open) => {
          if (!open) setHealthResultDialog(null);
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

function ConnectorDetails({
  connector,
  healthPending,
  onConfigure,
  onHealthCheck,
  onToggleEnabled,
  source,
  togglePending,
}: {
  connector: SourceConnectorRead;
  healthPending: boolean;
  onConfigure: () => void;
  onHealthCheck: () => void;
  onToggleEnabled: () => void;
  source: DataSourceCatalogRead | null;
  togglePending: boolean;
}) {
  const [apiCatalogOpen, setApiCatalogOpen] = useState(false);
  const canConfigure = connector.allowed_actions.includes("configure");
  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-col gap-4 xl:flex-row xl:items-start xl:justify-between">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-xl font-semibold tracking-tight">
              {sourceConnectorName(connector.code)}
            </h2>
            <Badge variant={source?.source.enabled ? "secondary" : "outline"}>
              {source ? (source.source.enabled ? "已启用" : "已禁用") : "待配置"}
            </Badge>
          </div>
          <p className="mt-2 text-sm leading-6 text-muted-foreground">
            {connector.package_name} · {connector.version_label} · 原生来源包连接
          </p>
          <p className="mt-1 font-mono text-xs text-muted-foreground">{connector.code}</p>
        </div>
        <div className="flex flex-wrap gap-2">
          {source ? (
            <Button
              disabled={
                !source.source.enabled ||
                !source.allowed_actions.includes("health_check") ||
                healthPending
              }
              onClick={onHealthCheck}
              size="sm"
              type="button"
              variant="outline"
            >
              {healthPending ? "正在测试" : "测试连接"}
            </Button>
          ) : null}
          {source ? (
            <Button
              disabled={
                togglePending ||
                !source.allowed_actions.includes(source.source.enabled ? "disable" : "enable")
              }
              onClick={onToggleEnabled}
              size="sm"
              type="button"
              variant="outline"
            >
              <Power aria-hidden="true" className="size-4" />
              {togglePending ? "正在更新" : source.source.enabled ? "禁用" : "启用"}
            </Button>
          ) : null}
          <Button disabled={!canConfigure} onClick={onConfigure} size="sm" type="button">
            <Settings2 aria-hidden="true" className="size-4" />
            配置
          </Button>
        </div>
      </div>

      {!canConfigure ? (
        <Alert>
          <AlertTitle>当前账号只能查看</AlertTitle>
          <AlertDescription>配置此连接器需要数据源管理员权限。</AlertDescription>
        </Alert>
      ) : null}

      <DetailsBlock title="配置规则">
        <p className="text-sm leading-6">
          {source
            ? "该连接器始终使用这一份配置。禁用只会阻止新的外部拉取并停止健康检查，不会删除配置，也不会产生第二份配置。"
            : "该连接器尚未完成配置。保存后仍保持禁用；确认配置无误后可在此页显式启用。"}
        </p>
      </DetailsBlock>

      <DetailsBlock title="连接状态与配置">
        {source ? (
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
            <Definition label="数据源名称" value={source.source.name} />
            <Definition
              label="运行状态"
              value={source.source.enabled ? "已启用" : "已禁用"}
            />
            <Definition
              label="使用环境"
              value={dataPlatformEnvironmentLabel(source.source.environment)}
            />
            <div className="flex min-w-0 flex-col gap-1">
              <span className="text-xs text-muted-foreground">健康状态</span>
              <DataPlatformStatus status={source.source.health_status} />
            </div>
            <Definition
              label="最近检查时间"
              value={formatDataPlatformDateTime(source.source.last_checked_at)}
            />
            <Definition
              label="定期健康检查"
              value={healthCheckIntervalLabel(
                source.source.health_check_interval_seconds,
              )}
            />
            <Definition
              label="凭证"
              value={
                connector.credential_field_names.length === 0
                  ? "无需凭证"
                  : source.source.credential_configured
                    ? "已安全配置"
                    : "尚未配置"
              }
            />
            <Definition
              label="连接超时"
              value={`${numberConfig(source.source.config.timeout_seconds, 30)} 秒`}
            />
          </div>
        ) : (
          <p className="text-sm text-muted-foreground">
            尚无连接配置。标准数据目录及已有 L1/L2 分区仍可读取；需要获取缺失数据时会明确提示先完成配置并启用，定期健康检查也不会运行。
          </p>
        )}
      </DetailsBlock>

      <DetailsBlock title="标准数据引用 API">
        <p className="text-sm leading-6 text-muted-foreground">
          当前有 {connector.api_count} 个 {sourceConnectorName(connector.code)} API
          被标准数据项引用。目录会标明引用关系，以及是否已经建立对应的 L1 来源副本契约。
        </p>
        <div className="mt-3 flex flex-wrap gap-2">
          <Button
            disabled={connector.api_count === 0}
            onClick={() => setApiCatalogOpen(true)}
            size="sm"
            type="button"
            variant="outline"
          >
            查看引用 API
          </Button>
          {connector.package_documentation_url ? (
            <Button asChild size="sm" variant="outline">
              <a
                href={connector.package_documentation_url}
                rel="noreferrer"
                target="_blank"
              >
                查看全部官方 API
                <ExternalLink aria-hidden="true" className="size-4" />
              </a>
            </Button>
          ) : null}
        </div>
      </DetailsBlock>

      <SourceApiCatalogDialog
        connector={connector}
        onOpenChange={setApiCatalogOpen}
        open={apiCatalogOpen}
      />
    </div>
  );
}

function DetailsBlock({ children, title }: { children: ReactNode; title: string }) {
  return (
    <section className="flex flex-col gap-3">
      <Separator />
      <h3 className="text-sm font-semibold">{title}</h3>
      <div>{children}</div>
    </section>
  );
}

function Definition({
  label,
  mono = false,
  value,
}: {
  label: string;
  mono?: boolean;
  value: string;
}) {
  return (
    <div className="flex min-w-0 flex-col gap-1">
      <span className="text-xs text-muted-foreground">{label}</span>
      <span className={mono ? "break-all font-mono text-xs" : "break-words text-sm"}>
        {value}
      </span>
    </div>
  );
}

function healthCheckIntervalLabel(seconds: number) {
  if (seconds % 86400 === 0) return `每 ${seconds / 86400} 天`;
  if (seconds % 3600 === 0) return `每 ${seconds / 3600} 小时`;
  return `每 ${Math.round(seconds / 60)} 分钟`;
}

function numberConfig(value: unknown, fallback: number) {
  return typeof value === "number" && Number.isFinite(value) ? value : fallback;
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
