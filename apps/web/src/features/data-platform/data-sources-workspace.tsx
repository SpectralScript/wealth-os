"use client";

import { useMutation, useQuery } from "@tanstack/react-query";
import { Database, ExternalLink, Power, RefreshCw, Settings2 } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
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
    onSuccess: async (result, source) => {
      setHealthResultDialog({ result, source });
      const passed = result.results.filter((item) => item.status === "healthy").length;
      notify({
        message:
          passed === result.results.length
            ? `连接测试通过，共检查 ${passed} 项。`
            : `连接测试完成，${passed}/${result.results.length} 项通过。请根据详情排查。`,
        variant: passed === result.results.length ? "success" : "info",
      });
      await Promise.all([sourcesQuery.refetch(), connectorsQuery.refetch()]);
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
    onSuccess: async (updated) => {
      notify({
        message: updated.source.enabled
          ? "来源授权已启用，实际读取和检查仍以已接通能力为准。"
          : "数据源已禁用，不再读取数据或执行定期健康检查。",
        variant: "success",
      });
      await Promise.all([sourcesQuery.refetch(), connectorsQuery.refetch()]);
    },
  });

  if (!isAuthenticated || !client) {
    return <LoginRequiredState>登录后才能查看外部数据源。</LoginRequiredState>;
  }

  const pending = sourcesQuery.isPending || connectorsQuery.isPending;
  const error = sourcesQuery.error ?? connectorsQuery.error;

  return (
    <DataPlatformWorkspaceFrame
      description="查看当前源码公开的来源、数据类型与字段，管理平台配置和授权。"
      title="外部数据源"
    >
      <Alert>
        <Database aria-hidden="true" />
        <AlertTitle>WealthOS 管配置，WealthQuant 管数据</AlertTitle>
        <AlertDescription>
          每类来源只保留一份受控配置。禁用后 WealthOS 不再授权新的来源读取或健康检查；已有 WealthQuant Snapshot 不受影响。
        </AlertDescription>
      </Alert>

      <Card className="overflow-hidden">
        <CardHeader className="gap-3 border-b sm:flex-row sm:items-center sm:justify-between">
          <div className="flex min-w-0 flex-col gap-1.5">
            <CardTitle>数据源连接器</CardTitle>
            <CardDescription>
              从左侧选择来源，查看能力目录、依赖与配置状态；目录不代表数据已经就绪。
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
              当前源码未返回来源目录，请核对环境与公共契约后刷新。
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
  const apiCatalogTrigger = useRef<HTMLButtonElement>(null);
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
            {connector.package_name} · {connector.version_label} · WealthQuant 来源适配器
          </p>
          <p className="mt-1 font-mono text-xs text-muted-foreground">{connector.code}</p>
        </div>
        <div className="flex flex-wrap gap-2">
          {source?.allowed_actions.includes("health_check") ? (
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
          {source && source.allowed_actions.includes(source.source.enabled ? "disable" : "enable") ? (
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
          {canConfigure ? <Button onClick={onConfigure} size="sm" type="button">
            <Settings2 aria-hidden="true" className="size-4" />
            配置
          </Button> : null}
        </div>
      </div>

      {!canConfigure ? (
        <Alert>
          <AlertTitle>当前账号只能查看</AlertTitle>
          <AlertDescription>配置此连接器需要数据源管理员权限。</AlertDescription>
        </Alert>
      ) : null}

      {connector.availability ? (
        <Alert>
          <AlertTitle>{sourceAvailabilityLabel(connector.availability.code)}</AlertTitle>
          <AlertDescription>
            {connector.availability.message}
            {" "}来源依赖：{connector.availability.dependency_installed ? "已安装" : "未安装"}；
            在线执行：{connector.availability.execution_admitted ? "已接通" : "尚未接通"}。
          </AlertDescription>
        </Alert>
      ) : null}

      <DetailsBlock title="配置规则">
        <p className="text-sm leading-6">
          {source
            ? "该来源能力始终使用这一份平台配置。禁用会撤销新的来源读取授权并停止健康检查，但不会删除 WealthQuant 已有数据。"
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
            尚无连接配置。可以浏览能力与标准字段；固定数据浏览、在线测试和数据准备按各自接入状态开放。
          </p>
        )}
      </DetailsBlock>

      <DetailsBlock title="来源与数据能力目录">
        <p className="text-sm leading-6 text-muted-foreground">
          当前源码声明 {connector.api_count} 项标准数据定义与原始只读接口。
          目录不证明账号权限、在线连接或已有数据版本；未声明的字段与单位保留未知。
        </p>
        <div className="mt-3 flex flex-wrap gap-2">
          <Button
            disabled={connector.api_count === 0}
            onClick={() => setApiCatalogOpen(true)}
            ref={apiCatalogTrigger}
            size="sm"
            type="button"
            variant="outline"
          >
            查看能力与字段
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
        returnFocusRef={apiCatalogTrigger}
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

function sourceAvailabilityLabel(code: string) {
  return ({
    dependency_missing: "缺少来源依赖",
    not_configured: "来源尚未配置",
    disabled: "来源已禁用",
    not_integrated: "宿主调用尚未接通",
    source_failed: "来源最近检查异常",
    available: "可执行连接测试",
  } as Record<string, string>)[code] ?? "来源状态未知";
}
