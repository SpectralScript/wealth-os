"use client";

import { useMutation, useQuery } from "@tanstack/react-query";
import { ExternalLink, Power, RefreshCw, Settings2 } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import type { ReactNode } from "react";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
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
  const configurationTrigger = useRef<HTMLButtonElement>(null);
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
          ? "数据源已启用。"
          : "数据源已禁用。后续读取和检查已停止，已有数据仍可使用。",
        variant: "success",
      });
      await Promise.all([sourcesQuery.refetch(), connectorsQuery.refetch()]);
    },
  });

  if (!isAuthenticated || !client) {
    return <LoginRequiredState>登录后才能查看数据源。</LoginRequiredState>;
  }

  const pending = sourcesQuery.isPending || connectorsQuery.isPending;
  const error = sourcesQuery.error ?? connectorsQuery.error;

  return (
    <DataPlatformWorkspaceFrame
      actions={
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
      }
      description="管理来源配置，核对连接状态和支持的接口。"
      title="数据源"
    >
      <Card className="overflow-hidden">
        {pending ? (
          <CardContent className="flex min-h-80 items-center justify-center p-6">
            <LoadingState>正在加载数据源…</LoadingState>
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
            <DataPlatformEmptyState title="暂无数据源">
              请检查量化环境后刷新。
            </DataPlatformEmptyState>
          </CardContent>
        ) : null}
        {!pending && !error && connectors.length > 0 ? (
          <CardContent className="grid p-0 lg:min-h-[32rem] lg:grid-cols-[minmax(12rem,1fr)_minmax(0,3fr)]">
            <nav
              aria-label="数据源列表"
              className="max-h-64 overflow-y-auto border-b p-3 lg:max-h-none lg:border-b-0 lg:border-r"
            >
              <div className="flex flex-col gap-1">
                {connectors.map((connector) => {
                  const source = sourceByConnector.get(connector.code) ?? null;
                  return (
                    <Button
                      aria-pressed={selectedConnector?.code === connector.code}
                      className="h-auto min-w-0 justify-start whitespace-normal px-3 py-3 text-left"
                      key={`${connector.code}:${connector.revision}`}
                      onClick={() => setSelectedConnectorCode(connector.code)}
                      type="button"
                      variant={selectedConnector?.code === connector.code ? "secondary" : "ghost"}
                    >
                      <span className="flex min-w-0 flex-1 items-center justify-between gap-2">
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
                    </Button>
                  );
                })}
              </div>
            </nav>

            <section aria-label="数据源详情" className="min-w-0 p-4 sm:p-5 lg:p-6">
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
                  configurationTrigger={configurationTrigger}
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
        returnFocusRef={configurationTrigger}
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
            <DialogDescription>{healthResultDialog?.source.source.name}</DialogDescription>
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
  configurationTrigger,
  connector,
  healthPending,
  onConfigure,
  onHealthCheck,
  onToggleEnabled,
  source,
  togglePending,
}: {
  configurationTrigger: React.RefObject<HTMLButtonElement | null>;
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
  const availability = connector.availability;
  const isEnabled = source?.source.enabled;
  const canToggle = source?.allowed_actions.includes(isEnabled ? "disable" : "enable");
  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-col gap-4 xl:flex-row xl:items-start xl:justify-between">
        <div className="min-w-0">
          <h2 className="text-xl font-semibold tracking-tight">
            {sourceConnectorName(connector.code)}
          </h2>
          {availability?.dependency_installed !== false ? (
            <p className="mt-1 text-sm text-muted-foreground">{connector.connector_version}</p>
          ) : null}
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
          {canToggle ? (
            <Button
              aria-describedby={isEnabled ? "source-disable-impact" : undefined}
              disabled={togglePending}
              onClick={onToggleEnabled}
              size="sm"
              type="button"
              variant="outline"
            >
              <Power aria-hidden="true" className="size-4" />
              {togglePending ? "正在更新" : isEnabled ? "禁用" : "启用"}
            </Button>
          ) : null}
          {canConfigure ? <Button onClick={onConfigure} ref={configurationTrigger} size="sm" type="button">
            <Settings2 aria-hidden="true" className="size-4" />
            配置
          </Button> : null}
        </div>
      </div>
      {canToggle && isEnabled ? (
        <p className="-mt-3 text-sm leading-6 text-muted-foreground" id="source-disable-impact">
          禁用后会停止新的读取授权与连接检查，已保存的数据仍可查看。
        </p>
      ) : null}

      {!canConfigure ? (
        <Alert>
          <AlertTitle>当前账号只能查看</AlertTitle>
          <AlertDescription>配置此连接器需要数据源管理员权限。</AlertDescription>
        </Alert>
      ) : null}

      {availability && (availability.code === "dependency_missing" || availability.code === "source_failed") ? (
        <Alert>
          <AlertTitle>{availability.code === "dependency_missing" ? "缺少来源依赖" : "来源最近检查异常"}</AlertTitle>
          <AlertDescription>{availability.message}</AlertDescription>
        </Alert>
      ) : null}

      {source ? (
        <DetailsBlock title="配置">
          <dl className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
            <Definition label="配置名称" value={source.source.name} />
            <Definition
              label="使用环境"
              value={dataPlatformEnvironmentLabel(source.source.environment)}
            />
            {availability?.execution_admitted || source.source.last_checked_at ? (
              <>
                <Definition label="健康状态" value={<DataPlatformStatus status={source.source.health_status} />} />
                <Definition
                  label="最近检查时间"
                  value={formatDataPlatformDateTime(source.source.last_checked_at)}
                />
              </>
            ) : null}
            <Definition
              label="检查间隔"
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
          </dl>
        </DetailsBlock>
      ) : null}

      <DetailsBlock title="接口">
        {availability && !availability.execution_admitted ? (
          <p className="mb-2 text-sm leading-6 text-muted-foreground">
            {availability.code === "not_integrated" ? availability.message : "在线执行尚未接通。"}
          </p>
        ) : null}
        <div className="flex flex-wrap gap-2">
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
  value,
}: {
  label: string;
  value: ReactNode;
}) {
  return (
    <div className="flex min-w-0 flex-col gap-1">
      <dt className="text-xs text-muted-foreground">{label}</dt>
      <dd className="break-words text-sm">
        {value}
      </dd>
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
