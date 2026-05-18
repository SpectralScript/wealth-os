import { FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { DatePicker } from "@/components/ui/date-picker";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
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
        description="按证券范围和日期区间批量准备 A 股基础资料、交易日历、行情和复权数据。"
        title="A 股数据初始化"
      >
        <div className="flex flex-col gap-4">
          <StatusPill tone={bootstrap?.tushare_token_configured ? "ok" : "failed"}>
            {bootstrap?.tushare_token_configured ? "数据源已就绪" : "需要完成数据源配置"}
          </StatusPill>
          <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
            {bootstrap?.steps.map((step, index) => (
              <article key={step.step_code} className="rounded-md border border-border bg-surface p-3">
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
              </article>
            ))}
          </div>

          <form
            className="grid gap-3 md:grid-cols-2 xl:grid-cols-[1.4fr_0.8fr_0.8fr_auto] xl:items-end"
            onSubmit={(event) => void onRunBootstrap(event)}
          >
            <Label className="flex flex-col gap-2">
              初始化证券代码
              <Input
                onChange={(event) => onBootstrapChange({ symbols: event.target.value })}
                placeholder="600000.SH,000001.SZ"
                value={bootstrapForm.symbols}
              />
            </Label>
            <Label className="flex flex-col gap-2">
              初始化开始日期
              <DatePicker
                aria-label="初始化开始日期"
                onChange={(value) => onBootstrapChange({ start: value })}
                value={bootstrapForm.start}
              />
            </Label>
            <Label className="flex flex-col gap-2">
              初始化结束日期
              <DatePicker
                aria-label="初始化结束日期"
                onChange={(value) => onBootstrapChange({ end: value })}
                value={bootstrapForm.end}
              />
            </Label>
            <Button disabled={isRunningBootstrap || !canRunBootstrap(bootstrapForm, bootstrap?.tushare_token_configured)} type="submit">
              {isRunningBootstrap ? "初始化中..." : "开始初始化"}
            </Button>
          </form>
          <p className="text-xs text-muted-foreground">
            初始化进度：{completedCount} / {bootstrap?.steps.length ?? 6} 个步骤已完成。
          </p>
        </div>
      </DataSection>

      <DataSection
        description="按同步数据、市场、证券和日期区间发起一次即时同步任务。"
        title="按需同步"
      >
        <form
          className="grid gap-3 md:grid-cols-2 xl:grid-cols-[1.1fr_0.7fr_1.2fr_0.8fr_0.8fr_auto] xl:items-end"
          onSubmit={(event) => void onRunDataJob(event)}
        >
          <div className="flex flex-col gap-2">
            <Label>同步数据</Label>
            <Select
              onValueChange={(value) => onManualSyncChange({ dataset: value })}
              value={manualSyncForm.dataset}
            >
              <SelectTrigger aria-label="同步数据">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {datasetOptions.map((option) => (
                  <SelectItem key={option.value} value={option.value}>
                    {option.label}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          <Label className="flex flex-col gap-2">
            市场代码
            <Input
              onChange={(event) => onManualSyncChange({ market: event.target.value })}
              value={manualSyncForm.market}
            />
          </Label>
          <Label className="flex flex-col gap-2">
            证券代码
            <Input
              onChange={(event) => onManualSyncChange({ symbols: event.target.value })}
              placeholder="600000.SH,000001.SZ"
              value={manualSyncForm.symbols}
            />
          </Label>
          <Label className="flex flex-col gap-2">
            开始日期
            <DatePicker
              aria-label="开始日期"
              onChange={(value) => onManualSyncChange({ start: value })}
              value={manualSyncForm.start}
            />
          </Label>
          <Label className="flex flex-col gap-2">
            结束日期
            <DatePicker
              aria-label="结束日期"
              onChange={(value) => onManualSyncChange({ end: value })}
              value={manualSyncForm.end}
            />
          </Label>
          <Button disabled={isRunningJob || !canRunManualSync(manualSyncForm)} type="submit">
            {isRunningJob ? "同步中..." : "执行同步"}
          </Button>
        </form>
      </DataSection>
    </>
  );
}
