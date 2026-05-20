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
import type { AshareBootstrapStatusRead } from "@/types/datahub";

import {
  bootstrapStepLabel,
  bootstrapStepMessage,
  canRunBootstrap,
  canRunManualSync,
  datasetOptions,
  jobStatusText,
  type BootstrapForm,
  type ManualSyncForm,
} from "./data-format";
import { DataSection } from "./data-workspace-frame";

type DataSyncPanelProps = {
  bootstrap: AshareBootstrapStatusRead | null;
  bootstrapForm: BootstrapForm;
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
  manualSyncForm,
  isRunningBootstrap,
  isRunningJob,
  onBootstrapChange,
  onManualSyncChange,
  onRunBootstrap,
  onRunDataJob,
}: DataSyncPanelProps) {
  const completedCount = bootstrap?.steps.filter((step) => step.status === "completed").length ?? 0;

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
            <Button disabled={isRunningBootstrap || !canRunBootstrap(bootstrapForm, bootstrap?.tushare_token_configured)} type="submit">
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
        description="按同步数据、市场、标的和日期区间发起一次即时同步任务。"
        title="按需同步"
      >
        <form onSubmit={(event) => void onRunDataJob(event)}>
          <FieldGroup className="grid gap-3 md:grid-cols-2 xl:grid-cols-[1.1fr_0.7fr_1.2fr_0.8fr_0.8fr_auto] xl:items-end">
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
                  {datasetOptions.map((option) => (
                    <SelectItem key={option.value} value={option.value}>
                      {option.label}
                    </SelectItem>
                  ))}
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
          <Button disabled={isRunningJob || !canRunManualSync(manualSyncForm)} type="submit">
            {isRunningJob ? "同步中..." : "执行同步"}
          </Button>
          </FieldGroup>
        </form>
      </DataSection>
    </>
  );
}
