import { FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { DatePicker } from "@/components/ui/date-picker";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { StatusPill } from "@/components/ui/status-pill";
import type {
  AshareBootstrapStatusRead,
  DataOverviewDatasetRead,
  DataOverviewRead,
  DataProviderCatalogRead,
  DataProviderWithHealthRead,
} from "@/types/datahub";

import {
  bootstrapStepLabel,
  bootstrapStepMessage,
  canRunBootstrap,
  canRunManualSync,
  datasetLabel,
  datasetOptions,
  defaultProviderCodeForDataset,
  formatDateTime,
  isExecuteNowSupported,
  jobStatusText,
  providerCodesForDataset,
  providerDisplayName,
  toneForDatasetStatus,
  type BootstrapForm,
  type ManualSyncForm,
  type SyncExecutionMode,
} from "./data-format";
import { DataSection } from "./data-workspace-frame";

type DataSyncPanelProps = {
  bootstrap: AshareBootstrapStatusRead | null;
  bootstrapForm: BootstrapForm;
  overview: DataOverviewRead | null;
  providerCatalog: DataProviderCatalogRead | null;
  providers: DataProviderWithHealthRead[];
  manualSyncForm: ManualSyncForm;
  isRunningBootstrap: boolean;
  isRunningJob: boolean;
  onBootstrapChange: (patch: Partial<BootstrapForm>) => void;
  onManualSyncChange: (patch: Partial<ManualSyncForm>) => void;
  onRunBootstrap: (event: FormEvent<HTMLFormElement>) => void;
  onRunDataJob: (event: FormEvent<HTMLFormElement>) => void;
};

export function DataSyncPanel({
  bootstrap,
  bootstrapForm,
  overview,
  providerCatalog,
  providers,
  manualSyncForm,
  isRunningBootstrap,
  isRunningJob,
  onBootstrapChange,
  onManualSyncChange,
  onRunBootstrap,
  onRunDataJob,
}: DataSyncPanelProps) {
  const completedCount = bootstrap?.steps.filter((step) => step.status === "completed").length ?? 0;
  const syncDatasets =
    overview?.datasets.map((dataset) => ({
      code: dataset.code,
      label: dataset.name,
    })) ??
    datasetOptions.map((option) => ({
      code: option.value,
      label: option.label,
    }));
  const selectedDataset = overview?.datasets.find((dataset) => dataset.code === manualSyncForm.dataset);
  const providerOptions = buildProviderOptions({
    catalog: providerCatalog,
    dataset: selectedDataset,
    providerCode: manualSyncForm.providerCode,
    providers,
  });
  const selectedProviderCode =
    manualSyncForm.providerCode || defaultProviderCodeForDataset(selectedDataset, providerCatalog);
  const executeNowSupported = isExecuteNowSupported(manualSyncForm.dataset, selectedProviderCode);
  const executionMode = executeNowSupported ? manualSyncForm.executionMode : "queued";
  const canSubmit = canRunManualSync({
    ...manualSyncForm,
    providerCode: selectedProviderCode,
    executionMode,
  });

  return (
    <>
      <DataSection
        description="按标的范围和日期区间批量准备 A 股基础资料、交易日历、行情和复权数据。"
        title="A 股数据初始化"
      >
        <div className="flex flex-col gap-4">
          <StatusPill tone={bootstrap?.tushare_token_configured ? "ok" : "failed"}>
            {bootstrap?.tushare_token_configured ? "数据源已就绪" : "需要完成数据源配置"}
          </StatusPill>
          <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
            {bootstrap?.steps.map((step, index) => (
              <Card className="bg-surface shadow-none" key={step.step_code}>
                <CardContent className="p-3">
                  <div className="flex items-center justify-between gap-3">
                    <p className="text-sm font-medium text-foreground">
                      {index + 1}. {bootstrapStepLabel(step.step_code, step.label)}
                    </p>
                    <StatusPill tone={step.status === "completed" ? "ok" : "neutral"}>
                      {jobStatusText(step.status)}
                    </StatusPill>
                  </div>
                  {step.dataset ? (
                    <p className="mt-2 text-xs text-muted-foreground">
                      {step.dataset} · 写入 {step.records_inserted} / 更新 {step.records_updated}
                    </p>
                  ) : null}
                  {bootstrapStepMessage(step.step_code, step.message) ? (
                    <p className="mt-2 text-xs text-muted-foreground">
                      {bootstrapStepMessage(step.step_code, step.message)}
                    </p>
                  ) : null}
                </CardContent>
              </Card>
            ))}
          </div>

          <form onSubmit={(event) => void onRunBootstrap(event)}>
            <FieldGroup className="grid gap-3 md:grid-cols-2 xl:grid-cols-[1.4fr_0.8fr_0.8fr_auto] xl:items-end">
              <Field>
                <FieldLabel htmlFor="bootstrap-symbols">初始化证券代码</FieldLabel>
                <Input
                  id="bootstrap-symbols"
                  onChange={(event) => onBootstrapChange({ symbols: event.target.value })}
                  placeholder="600000.SH,000001.SZ"
                  value={bootstrapForm.symbols}
                />
              </Field>
              <Field>
                <FieldLabel htmlFor="bootstrap-start">初始化开始日期</FieldLabel>
                <DatePicker
                  aria-label="初始化开始日期"
                  id="bootstrap-start"
                  onChange={(value) => onBootstrapChange({ start: value })}
                  value={bootstrapForm.start}
                />
              </Field>
              <Field>
                <FieldLabel htmlFor="bootstrap-end">初始化结束日期</FieldLabel>
                <DatePicker
                  aria-label="初始化结束日期"
                  id="bootstrap-end"
                  onChange={(value) => onBootstrapChange({ end: value })}
                  value={bootstrapForm.end}
                />
              </Field>
              <Button
                disabled={
                  isRunningBootstrap ||
                  !canRunBootstrap(bootstrapForm, bootstrap?.tushare_token_configured)
                }
                type="submit"
              >
                {isRunningBootstrap ? "初始化中..." : "开始初始化"}
              </Button>
            </FieldGroup>
          </form>
          <p className="text-xs text-muted-foreground">
            初始化进度：{completedCount} / {bootstrap?.steps.length ?? 6} 个步骤已完成。
          </p>
        </div>
      </DataSection>

      <DataSection
        description="基于数据项目、已配置数据源和后端执行能力创建真实 DataHub 同步任务。"
        title="同步任务编排"
      >
        <div className="flex flex-col gap-4">
          <div className="grid gap-3 md:grid-cols-3">
            <Card className="bg-surface shadow-none">
              <CardContent className="p-3">
                <p className="text-xs text-muted-foreground">数据项目状态</p>
                <div className="mt-2 flex items-center justify-between gap-3">
                  <p className="text-sm font-medium text-foreground">
                    {datasetLabel(manualSyncForm.dataset)}
                  </p>
                  <StatusPill tone={toneForDatasetStatus(selectedDataset?.status ?? "pending")}>
                    {jobStatusText(selectedDataset?.status ?? "pending")}
                  </StatusPill>
                </div>
                <p className="mt-1 text-xs text-muted-foreground">
                  {selectedDataset?.status_reason ?? "等待选择数据项目"}
                </p>
              </CardContent>
            </Card>
            <Card className="bg-surface shadow-none">
              <CardContent className="p-3">
                <p className="text-xs text-muted-foreground">最近成功</p>
                <p className="mt-2 text-sm font-medium text-foreground">
                  {formatDateTime(selectedDataset?.latest_success_at ?? null)}
                </p>
                <p className="mt-1 text-xs text-muted-foreground">
                  数据日期：{selectedDataset?.latest_data_at ?? "尚无记录"}
                </p>
              </CardContent>
            </Card>
            <Card className="bg-surface shadow-none">
              <CardContent className="p-3">
                <p className="text-xs text-muted-foreground">质量阻断</p>
                <p className="mt-2 text-sm font-medium text-foreground">
                  {selectedDataset?.open_quality_issue_count ?? 0} 个待处理问题
                </p>
                <p className="mt-1 text-xs text-muted-foreground">
                  {selectedDataset?.worst_quality_severity ?? "暂无严重级别"}
                </p>
              </CardContent>
            </Card>
          </div>

          <form onSubmit={(event) => void onRunDataJob(event)}>
            <FieldGroup className="grid gap-3 md:grid-cols-2 xl:grid-cols-[1.1fr_1fr_0.8fr_0.8fr_1.1fr_0.8fr_0.8fr_auto] xl:items-end">
              <Field>
                <FieldLabel htmlFor="manual-sync-dataset">同步数据</FieldLabel>
                <Select
                  onValueChange={(value) => onManualSyncChange({ dataset: value })}
                  value={manualSyncForm.dataset}
                >
                  <SelectTrigger aria-label="同步数据" id="manual-sync-dataset">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectGroup>
                      {syncDatasets.map((dataset) => (
                        <SelectItem key={dataset.code} value={dataset.code}>
                          {dataset.label}
                        </SelectItem>
                      ))}
                    </SelectGroup>
                  </SelectContent>
                </Select>
              </Field>
              <Field>
                <FieldLabel htmlFor="manual-sync-provider">执行数据源</FieldLabel>
                <Select
                  onValueChange={(value) => onManualSyncChange({ providerCode: value })}
                  value={selectedProviderCode}
                >
                  <SelectTrigger aria-label="执行数据源" id="manual-sync-provider">
                    <SelectValue placeholder="选择数据源" />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectGroup>
                      {providerOptions.map((provider) => (
                        <SelectItem key={provider.code} value={provider.code}>
                          {provider.label}
                        </SelectItem>
                      ))}
                    </SelectGroup>
                  </SelectContent>
                </Select>
              </Field>
              <Field>
                <FieldLabel htmlFor="manual-sync-execution">执行方式</FieldLabel>
                <Select
                  onValueChange={(value) =>
                    onManualSyncChange({ executionMode: value as SyncExecutionMode })
                  }
                  value={executionMode}
                >
                  <SelectTrigger aria-label="执行方式" id="manual-sync-execution">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectGroup>
                      <SelectItem disabled={!executeNowSupported} value="execute_now">
                        立即执行
                      </SelectItem>
                      <SelectItem value="queued">排队任务</SelectItem>
                    </SelectGroup>
                  </SelectContent>
                </Select>
              </Field>
              <Field>
                <FieldLabel htmlFor="manual-sync-market">市场代码</FieldLabel>
                <Input
                  id="manual-sync-market"
                  onChange={(event) => onManualSyncChange({ market: event.target.value })}
                  value={manualSyncForm.market}
                />
              </Field>
              <Field>
                <FieldLabel htmlFor="manual-sync-symbols">证券代码</FieldLabel>
                <Input
                  id="manual-sync-symbols"
                  onChange={(event) => onManualSyncChange({ symbols: event.target.value })}
                  placeholder="600000.SH,000001.SZ"
                  value={manualSyncForm.symbols}
                />
              </Field>
              <Field>
                <FieldLabel htmlFor="manual-sync-start">开始日期</FieldLabel>
                <DatePicker
                  aria-label="开始日期"
                  id="manual-sync-start"
                  onChange={(value) => onManualSyncChange({ start: value })}
                  value={manualSyncForm.start}
                />
              </Field>
              <Field>
                <FieldLabel htmlFor="manual-sync-end">结束日期</FieldLabel>
                <DatePicker
                  aria-label="结束日期"
                  id="manual-sync-end"
                  onChange={(value) => onManualSyncChange({ end: value })}
                  value={manualSyncForm.end}
                />
              </Field>
              <Button disabled={isRunningJob || !canSubmit} type="submit">
                {isRunningJob
                  ? "同步中..."
                  : executionMode === "execute_now"
                    ? "立即同步"
                    : "创建排队任务"}
              </Button>
            </FieldGroup>
          </form>
          <p className="text-xs text-muted-foreground">
            {executionMode === "execute_now"
              ? "立即执行：可写入当前数据仓库。"
              : "排队执行：等待后台 worker 消费任务。"}
          </p>
        </div>
      </DataSection>
    </>
  );
}

function buildProviderOptions({
  catalog,
  dataset,
  providerCode,
  providers,
}: {
  catalog: DataProviderCatalogRead | null;
  dataset: DataOverviewDatasetRead | undefined;
  providerCode: string;
  providers: DataProviderWithHealthRead[];
}) {
  const codes = providerCodesForDataset(dataset, catalog);
  const optionCodes = new Set([...codes, providerCode].filter(Boolean));

  return [...optionCodes].map((code) => {
    const provider = providers.find((item) => item.code === code);
    const status = provider
      ? provider.is_active
        ? jobStatusText((provider.health?.status ?? "ready").toLowerCase())
        : "已停用"
      : "未注册";
    const role = providerRoleText(dataset, code, codes);

    return {
      code,
      label: `${providerDisplayName(code, catalog, providers)}（${role} · ${status}）`,
    };
  });
}

function providerRoleText(
  dataset: DataOverviewDatasetRead | undefined,
  code: string,
  orderedCodes: string[],
) {
  if (dataset?.primary_provider_code === code) {
    return "主源";
  }
  if (dataset?.fallback_provider_codes.includes(code)) {
    return "备用源";
  }
  if (orderedCodes.includes(code)) {
    return "推荐源";
  }
  return "手动选择";
}
