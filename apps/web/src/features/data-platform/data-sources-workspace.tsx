"use client";

import { useMutation, useQuery } from "@tanstack/react-query";
import { ArrowLeft, ExternalLink, Power, RefreshCw, Settings2 } from "lucide-react";
import { useMemo, useRef, useState } from "react";
import type { ReactNode } from "react";

import { InlineGroup } from "@/components/layout/inline-group";
import { ListDetailButton } from "@/components/layout/list-detail-button";
import { WorkspaceSplit } from "@/components/layout/page-layout";
import { useListDetail } from "@/components/layout/use-list-detail";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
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
import { Fact } from "@/components/ui/fact-grid";
import { LoadingState } from "@/components/ui/feedback-state";
import { useNotifications } from "@/components/ui/notification";
import { Separator } from "@/components/ui/separator";
import { StatusPill } from "@/components/ui/status-pill";
import { LoginRequiredState } from "@/features/auth/login-required-state";
import { ConnectionTestDetails } from "@/features/data-platform/data-source-connection-test-details";
import {
  DataSourceConfigurationDialog,
} from "@/features/data-platform/data-source-configuration-dialog";
import {
  DataPlatformEmptyState,
  dataPlatformEnvironmentLabel,
  DataPlatformErrorState,
  DataPlatformStatus,
  formatDataPlatformDateTime,
} from "@/features/data-platform/data-platform-presenters";
import { DataPlatformWorkspaceFrame } from "@/features/data-platform/data-platform-workspace-frame";
import { FutuQuotesDialog } from "@/features/data-platform/futu-quotes-dialog";
import { SourceApiCatalogDialog } from "@/features/data-platform/source-api-catalog-dialog";
import { useDataPlatformClient } from "@/features/data-platform/use-data-platform-client";
import { dataPlatformQueryKeys } from "@/lib/data-platform-query-keys";
import { cn } from "@/lib/utils";
import type {
  DataSourceCatalogRead,
  SourceConnectorRead,
  SourceHealthCheckBatchRead,
} from "@/types/data-platform";

type HealthResultDialogState = {
  result: SourceHealthCheckBatchRead;
  source: DataSourceCatalogRead;
} | null;

export function DataSourcesWorkspace({ initialConnectorCode }: { initialConnectorCode?: string } = {}) {
  const { client, isAuthenticated } = useDataPlatformClient();
  const { notify } = useNotifications();
  const [selectedConnectorCode, setSelectedConnectorCode] = useState<string | null>(initialConnectorCode ?? null);
  const { pane, openPane, listRef, detailRef } = useListDetail(initialConnectorCode ? "detail" : "list");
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
      <Card className="overflow-hidden" density={!pending && !error && connectors.length > 0 ? "flush" : undefined}>
        {pending ? (
          <CardContent className="flex min-h-80 items-center justify-center p-6">
            <LoadingState>正在加载数据源…</LoadingState>
          </CardContent>
        ) : null}
        {error ? (
          <CardContent>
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
          <CardContent>
            <DataPlatformEmptyState title="暂无数据源">
              请检查量化环境后刷新。
            </DataPlatformEmptyState>
          </CardContent>
        ) : null}
        {!pending && !error && connectors.length > 0 ? (
          <CardContent className="p-0">
            <WorkspaceSplit sidebar="left" className="items-stretch gap-0 xl:h-[min(48rem,max(28rem,calc(100dvh-12rem)))] xl:grid-rows-[minmax(0,1fr)]">
              <nav ref={listRef} tabIndex={-1}
                aria-label="数据源列表"
                className={cn("min-h-0 scroll-mt-20 p-3 xl:overflow-y-auto xl:border-r", pane === "detail" && "hidden xl:block")}
              >
                <div className="flex flex-col gap-1">
                  {connectors.map((connector) => {
                    const source = sourceByConnector.get(connector.code) ?? null;
                    return (
                      <ListDetailButton
                        key={`${connector.code}:${connector.revision}`}
                        selected={selectedConnector?.code === connector.code}
                        onClick={() => { setSelectedConnectorCode(connector.code); openPane("detail"); }}
                      >
                        <span className="flex min-w-0 flex-1 items-center justify-between gap-2">
                          <span className="truncate font-medium">
                            {connector.package_name}
                          </span>
                          <StatusPill tone={source?.source.enabled ? "ok" : "neutral"}>
                            {source
                              ? source.source.enabled
                                ? "已启用"
                                : "已禁用"
                              : "待配置"}
                          </StatusPill>
                        </span>
                      </ListDetailButton>
                    );
                  })}
                </div>
              </nav>

              <section aria-label="数据源详情" ref={detailRef} tabIndex={-1}
                className={cn("min-h-0 scroll-mt-20 p-4 sm:p-5 lg:p-6 xl:overflow-y-auto", pane === "list" && "hidden xl:block")}>
                <Button className="-ml-2 mb-3 xl:hidden" variant="ghost" size="sm" type="button" onClick={() => openPane("list")}>
                  <ArrowLeft aria-hidden="true" data-icon="inline-start" />返回数据源列表
                </Button>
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
            </WorkspaceSplit>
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
        <DialogContent size="wide">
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
  const availabilityWarning = availability?.code === "dependency_missing" || availability?.code === "source_failed" ? availability : null;
  const isEnabled = source?.source.enabled;
  const canToggle = source?.allowed_actions.includes(isEnabled ? "disable" : "enable");
  return (
    <div className="flex flex-col gap-6">
      <InlineGroup align="start" justify="between" spacing="default">
        <div className="min-w-0">
          <h2 className="text-xl font-semibold tracking-tight">
            {connector.package_name}
          </h2>
          {availability?.dependency_installed !== false ? (
            <p className="mt-1 text-sm text-muted-foreground">{connector.connector_version}</p>
          ) : null}
        </div>
        <InlineGroup align="stretch">
          {connector.code === "futu_openapi" && isEnabled && availability?.code !== "not_integrated" ? <FutuQuotesDialog /> : null}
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
        </InlineGroup>
      </InlineGroup>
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

      {availabilityWarning ? (
        <Alert>
          <AlertTitle>{availabilityWarning.code === "dependency_missing" ? "缺少来源依赖" : "来源最近检查异常"}</AlertTitle>
          <AlertDescription>{availabilityWarning.message}</AlertDescription>
        </Alert>
      ) : null}

      {source ? (
        <DetailsBlock title="配置">
          <dl className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
            <Fact label="配置名称" value={source.source.name} />
            <Fact
              label="使用环境"
              value={dataPlatformEnvironmentLabel(source.source.environment)}
            />
            {connector.capability_schema.probe_supported === true || source.source.last_checked_at ? (
              <>
                <Fact label="健康状态" value={<DataPlatformStatus status={source.source.health_status} />} />
                <Fact
                  label="最近检查时间"
                  value={formatDataPlatformDateTime(source.source.last_checked_at)}
                />
              </>
            ) : null}
            {connector.capability_schema.probe_supported === true ? <Fact
              label="检查间隔"
              value={healthCheckIntervalLabel(source.source.health_check_interval_seconds)}
            /> : null}
            <Fact
              label="凭证"
              value={
                connector.credential_field_names.length === 0
                  ? "无需凭证"
                  : source.source.credential_configured
                    ? "已安全配置"
                    : "尚未配置"
              }
            />
            {typeof source.source.config.timeout_seconds === "number" ? <Fact
              label="连接超时"
              value={`${source.source.config.timeout_seconds} 秒`}
            /> : null}
          </dl>
        </DetailsBlock>
      ) : null}

      <DetailsBlock title="接口">
        {availability && !availability.execution_admitted && !availabilityWarning ? (
          <p className="mb-2 text-sm leading-6 text-muted-foreground">
            {availability.message}
          </p>
        ) : null}
        <InlineGroup align="stretch">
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
                查看来源说明
                <ExternalLink aria-hidden="true" className="size-4" />
              </a>
            </Button>
          ) : null}
        </InlineGroup>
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

function healthCheckIntervalLabel(seconds: number) {
  if (seconds % 86400 === 0) return `每 ${seconds / 86400} 天`;
  if (seconds % 3600 === 0) return `每 ${seconds / 3600} 小时`;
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
