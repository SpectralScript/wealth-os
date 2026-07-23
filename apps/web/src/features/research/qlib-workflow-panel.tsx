"use client";

import { FormEvent, useMemo, useState } from "react";
import { BrainCircuit, Database, ShieldCheck } from "lucide-react";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { DatePicker } from "@/components/ui/date-picker";
import {
  Field,
  FieldDescription,
  FieldGroup,
  FieldLabel,
  FieldLegend,
  FieldSet,
  FieldTitle,
} from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { StatusPill } from "@/components/ui/status-pill";
import type {
  QlibWorkflowCreate,
  QlibWorkflowRead,
} from "@/types/backtest";

import { ResearchMetric } from "./research-workspace-frame";

type QlibWorkflowPanelProps = {
  defaultEndDate: string;
  defaultMarket: string;
  defaultSymbols: string;
  disabled: boolean;
  externalError?: string | null;
  isRunning: boolean;
  onSubmit: (payload: QlibWorkflowCreate) => Promise<unknown>;
  result: QlibWorkflowRead | null;
};

type QlibModel = QlibWorkflowCreate["model"];

type WorkflowDates = {
  startDate: string;
  trainStart: string;
  trainEnd: string;
  validStart: string;
  validEnd: string;
  testStart: string;
  testEnd: string;
};

export function QlibWorkflowPanel({
  defaultEndDate,
  defaultMarket,
  defaultSymbols,
  disabled,
  externalError,
  isRunning,
  onSubmit,
  result,
}: QlibWorkflowPanelProps) {
  const initialDates = useMemo(
    () => createDefaultWorkflowDates(defaultEndDate),
    [defaultEndDate],
  );
  const [name, setName] = useState("Qlib 原生因子研究");
  const [market, setMarket] = useState(defaultMarket || "CN");
  const [symbols, setSymbols] = useState(defaultSymbols);
  const [model, setModel] = useState<QlibModel>("linear_ridge");
  const [ridgeAlpha, setRidgeAlpha] = useState("1");
  const [labelHorizon, setLabelHorizon] = useState("1");
  const [purgeSessions, setPurgeSessions] = useState("3");
  const [seed, setSeed] = useState("42");
  const [dates, setDates] = useState<WorkflowDates>(initialDates);
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const parsedSymbols = parseSymbols(symbols);
    if (parsedSymbols.length < 2) {
      setError("Qlib 横截面研究至少需要 2 个具有永久证券身份的标的。");
      return;
    }
    const horizon = Number(labelHorizon);
    const purge = Number(purgeSessions);
    const parsedSeed = Number(seed);
    const alpha = Number(ridgeAlpha);
    if (!Number.isInteger(horizon) || horizon < 1 || horizon > 20) {
      setError("预测期限必须是 1 到 20 之间的整数交易日。");
      return;
    }
    if (!Number.isInteger(purge) || purge < horizon || purge > 60) {
      setError("purge 必须是预测期限到 60 之间的整数交易日。");
      return;
    }
    if (!Number.isInteger(parsedSeed) || parsedSeed < 0) {
      setError("随机种子必须是非负整数。");
      return;
    }
    if (model === "linear_ridge" && (!Number.isFinite(alpha) || alpha < 0)) {
      setError("Ridge 正则强度必须是非负数。");
      return;
    }
    if (!isStrictlyOrdered(dates)) {
      setError(
        "日期必须满足：预热开始 ≤ train，且 train、valid、test 严格递增、互不重叠。",
      );
      return;
    }

    setError(null);
    try {
      await onSubmit({
        name: name.trim() || "Qlib 原生因子研究",
        market: market.trim().toUpperCase(),
        symbols: parsedSymbols,
        start_date: dates.startDate,
        end_date: dates.testEnd,
        train: {
          start_date: dates.trainStart,
          end_date: dates.trainEnd,
        },
        valid: {
          start_date: dates.validStart,
          end_date: dates.validEnd,
        },
        test: {
          start_date: dates.testStart,
          end_date: dates.testEnd,
        },
        model,
        model_parameters:
          model === "linear_ridge"
            ? { alpha, fit_intercept: false }
            : {},
        feature_set: "wealthquant_price_volume_v1",
        label_horizon_sessions: horizon,
        purge_sessions: purge,
        seed: parsedSeed,
        data_items: ["cn_a_daily_bars"],
      });
    } catch (submitError: unknown) {
      setError(
        submitError instanceof Error
          ? submitError.message
          : "Qlib 原生工作流提交失败。",
      );
    }
  }

  return (
    <div className="grid gap-4">
      <div className="grid gap-3 lg:grid-cols-3">
        <WorkflowBoundaryCard
          description="只从已冻结、已审计的日线快照生成特征与标签，不允许 Qlib 自行访问外部 provider_uri。"
          icon={<Database aria-hidden="true" className="size-4" />}
          label="1 · 冻结数据"
        />
        <WorkflowBoundaryCard
          description="由 DatasetH、受控模型、Recorder 与 SignalRecord 完成训练和测试集预测。"
          icon={<BrainCircuit aria-hidden="true" className="size-4" />}
          label="2 · 原生建模"
        />
        <WorkflowBoundaryCard
          description="系统重算下一交易日收益、行业与分类控制；人工复核后才可发布因子候选。"
          icon={<ShieldCheck aria-hidden="true" className="size-4" />}
          label="3 · 系统验收"
        />
      </div>

      <form
        className="rounded-lg border border-border/70 bg-muted/10 p-4 sm:p-5"
        onSubmit={handleSubmit}
      >
        <FieldGroup className="gap-5">
          <FieldGroup className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
            <Field className="xl:col-span-2">
              <FieldLabel htmlFor="qlib-workflow-name">研究名称</FieldLabel>
              <Input
                id="qlib-workflow-name"
                onChange={(event) => setName(event.target.value)}
                value={name}
              />
            </Field>
            <Field>
              <FieldLabel htmlFor="qlib-market">Qlib 市场</FieldLabel>
              <Input
                id="qlib-market"
                onChange={(event) => setMarket(event.target.value)}
                value={market}
              />
            </Field>
            <Field>
              <FieldLabel htmlFor="qlib-model">受控模型</FieldLabel>
              <Select
                onValueChange={(value) => setModel(value as QlibModel)}
                value={model}
              >
                <SelectTrigger aria-label="选择 Qlib 受控模型" id="qlib-model">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="linear_ridge">Ridge 线性模型</SelectItem>
                  <SelectItem value="lightgbm">LightGBM</SelectItem>
                </SelectContent>
              </Select>
            </Field>
          </FieldGroup>

          <Field>
            <FieldLabel htmlFor="qlib-symbols">研究标的</FieldLabel>
            <Input
              id="qlib-symbols"
              onChange={(event) => setSymbols(event.target.value)}
              placeholder="600000.SS, 000001.SZ, 600036.SS"
              value={symbols}
            />
            <FieldDescription>
              用逗号、空格或换行分隔，建议使用稳定且足够宽的横截面；系统要求至少 2 个标的并核验永久证券身份。
            </FieldDescription>
          </Field>

          <FieldGroup className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
            <Field>
              <FieldLabel htmlFor="qlib-feature-start">特征预热开始</FieldLabel>
              <DatePicker
                aria-label="选择 Qlib 特征预热开始日期"
                id="qlib-feature-start"
                onChange={(value) =>
                  setDates((current) => ({ ...current, startDate: value }))
                }
                value={dates.startDate}
              />
            </Field>
            <SegmentDateFields
              end={dates.trainEnd}
              label="训练集"
              name="train"
              onEndChange={(value) =>
                setDates((current) => ({ ...current, trainEnd: value }))
              }
              onStartChange={(value) =>
                setDates((current) => ({ ...current, trainStart: value }))
              }
              start={dates.trainStart}
            />
            <SegmentDateFields
              end={dates.validEnd}
              label="验证集"
              name="valid"
              onEndChange={(value) =>
                setDates((current) => ({ ...current, validEnd: value }))
              }
              onStartChange={(value) =>
                setDates((current) => ({ ...current, validStart: value }))
              }
              start={dates.validStart}
            />
            <SegmentDateFields
              end={dates.testEnd}
              label="测试集"
              name="test"
              onEndChange={(value) =>
                setDates((current) => ({ ...current, testEnd: value }))
              }
              onStartChange={(value) =>
                setDates((current) => ({ ...current, testStart: value }))
              }
              start={dates.testStart}
            />
          </FieldGroup>

          <FieldGroup className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
            {model === "linear_ridge" ? (
              <Field>
                <FieldLabel htmlFor="qlib-ridge-alpha">Ridge 正则强度</FieldLabel>
                <Input
                  id="qlib-ridge-alpha"
                  inputMode="decimal"
                  onChange={(event) => setRidgeAlpha(event.target.value)}
                  value={ridgeAlpha}
                />
              </Field>
            ) : (
              <Field>
                <FieldTitle>LightGBM 参数</FieldTitle>
                <div className="flex h-10 items-center rounded-md border border-input bg-background px-3 text-sm text-muted-foreground">
                  使用可复现的审计默认值
                </div>
              </Field>
            )}
            <Field>
              <FieldLabel htmlFor="qlib-label-horizon">预测期限（交易日）</FieldLabel>
              <Input
                id="qlib-label-horizon"
                inputMode="numeric"
                onChange={(event) => setLabelHorizon(event.target.value)}
                value={labelHorizon}
              />
            </Field>
            <Field>
              <FieldLabel htmlFor="qlib-purge-sessions">分段隔离（交易日）</FieldLabel>
              <Input
                id="qlib-purge-sessions"
                inputMode="numeric"
                onChange={(event) => setPurgeSessions(event.target.value)}
                value={purgeSessions}
              />
            </Field>
            <Field>
              <FieldLabel htmlFor="qlib-seed">随机种子</FieldLabel>
              <Input
                id="qlib-seed"
                inputMode="numeric"
                onChange={(event) => setSeed(event.target.value)}
                value={seed}
              />
            </Field>
          </FieldGroup>

          <FieldDescription>
            特征集固定为 9 个日频价量特征，依赖固定为{" "}
            <code>cn_a_daily_bars</code>。分段间的实际交易日隔离必须不小于预测期限，防止标签泄漏。
          </FieldDescription>

          {error || externalError ? (
            <Alert variant="destructive">
              <AlertDescription>{error ?? externalError}</AlertDescription>
            </Alert>
          ) : null}

          <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
            <div className="flex flex-wrap items-center gap-2">
              <Badge variant="outline">pyqlib 0.9.7</Badge>
              <Badge variant="outline">不可直接晋级策略</Badge>
              <Badge variant="outline">强制人工复核</Badge>
            </div>
            <Button disabled={disabled || isRunning} type="submit">
              {isRunning ? "Qlib 工作流运行中..." : "运行 Qlib 原生工作流"}
            </Button>
          </div>
        </FieldGroup>
      </form>

      {result ? <QlibWorkflowResult result={result} /> : null}
    </div>
  );
}

function WorkflowBoundaryCard({
  description,
  icon,
  label,
}: {
  description: string;
  icon: React.ReactNode;
  label: string;
}) {
  return (
    <Card className="shadow-none">
      <CardContent className="p-4">
        <div className="flex items-center gap-2 text-sm font-semibold text-foreground">
          <span className="flex size-8 items-center justify-center rounded-md bg-primary/10 text-primary">
            {icon}
          </span>
          {label}
        </div>
        <p className="mt-3 text-sm leading-6 text-muted-foreground">{description}</p>
      </CardContent>
    </Card>
  );
}

function SegmentDateFields({
  end,
  label,
  name,
  onEndChange,
  onStartChange,
  start,
}: {
  end: string;
  label: string;
  name: string;
  onEndChange: (value: string) => void;
  onStartChange: (value: string) => void;
  start: string;
}) {
  return (
    <FieldSet className="gap-2">
      <FieldLegend className="mb-0" variant="label">{label}</FieldLegend>
      <div className="grid gap-2">
        <DatePicker
          aria-label={`选择 Qlib ${label}开始日期`}
          id={`qlib-${name}-start`}
          onChange={onStartChange}
          value={start}
        />
        <DatePicker
          aria-label={`选择 Qlib ${label}结束日期`}
          id={`qlib-${name}-end`}
          onChange={onEndChange}
          value={end}
        />
      </div>
    </FieldSet>
  );
}

function QlibWorkflowResult({ result }: { result: QlibWorkflowRead }) {
  const actionableFindings = result.findings.filter(
    (finding) =>
      finding.status === "blocked" ||
      finding.status === "warning" ||
      finding.status === "review",
  );
  return (
    <Card className="border-primary/20 bg-primary/[0.02] shadow-none">
      <CardHeader className="gap-3 p-4 sm:p-5">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
          <div>
            <CardTitle className="text-base">{result.name}</CardTitle>
            <p className="mt-2 text-sm leading-6 text-muted-foreground">
              {result.summary}
            </p>
          </div>
          <StatusPill tone="degraded">仅供研究复核</StatusPill>
        </div>
      </CardHeader>
      <CardContent className="grid gap-5 p-4 pt-0 sm:p-5 sm:pt-0">
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
          <ResearchMetric
            detail={`${metricNumber(result.metrics.prediction_date_count)} 个测试日`}
            label="预测记录"
            value={metricNumber(result.metrics.prediction_count)}
          />
          <ResearchMetric
            detail="Pearson 横截面相关"
            label="测试集 IC"
            value={formatMetric(result.metrics.test_ic_mean)}
          />
          <ResearchMetric
            detail="Spearman 横截面相关"
            label="测试集 Rank IC"
            value={formatMetric(result.metrics.test_rank_ic_mean)}
          />
          <ResearchMetric
            detail={`${metricNumber(result.metrics.label_ready_count)} 条训练标签可用`}
            label="特征数量"
            value={metricNumber(result.metrics.feature_count)}
          />
        </div>

        <div className="grid gap-3 md:grid-cols-3">
          {(["train", "valid", "test"] as const).map((segment) => (
            <div
              className="rounded-lg border border-border/60 bg-background/70 p-4"
              key={segment}
            >
              <div className="flex items-center justify-between gap-3">
                <span className="text-sm font-semibold text-foreground">
                  {segment === "train"
                    ? "训练集"
                    : segment === "valid"
                      ? "验证集"
                      : "测试集"}
                </span>
                <Badge variant="secondary">
                  {metricNumber(result.segments[segment]?.row_count)} 行
                </Badge>
              </div>
              <p className="mt-2 text-xs leading-5 text-muted-foreground">
                {result.segments[segment]?.observed_start ?? "-"} 至{" "}
                {result.segments[segment]?.observed_end ?? "-"} ·{" "}
                {metricNumber(result.segments[segment]?.trading_date_count)} 个交易日
              </p>
            </div>
          ))}
        </div>

        <div className="grid gap-3 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
          <div className="rounded-lg border border-border/60 bg-background/70 p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h4 className="text-sm font-semibold text-foreground">
                Qlib Recorder 证据
              </h4>
              <Badge variant="outline">
                v{result.qlib_recorder.qlib_version ?? "0.9.7"}
              </Badge>
            </div>
            <p className="mt-2 text-xs leading-5 text-muted-foreground">
              {result.qlib_recorder.workflow_components?.join(" → ") ||
                "DatasetH → Model → QlibRecorder → SignalRecord"}
            </p>
            <div className="mt-3 flex flex-wrap gap-2">
              {(result.qlib_recorder.artifacts ?? []).map((artifact) => (
                <Badge key={artifact} variant="secondary">
                  {artifact}
                </Badge>
              ))}
            </div>
          </div>
          <div className="rounded-lg border border-border/60 bg-background/70 p-4">
            <h4 className="text-sm font-semibold text-foreground">模型与因子口径</h4>
            <p className="mt-2 text-xs leading-5 text-muted-foreground">
              {result.model === "linear_ridge" ? "Ridge 线性模型" : "LightGBM"} ·{" "}
              {result.feature_definitions.length} 个价量特征 · 测试分数按交易日横截面
              z-score 标准化。
            </p>
            <p className="mt-2 text-xs leading-5 text-muted-foreground">
              {result.disclosure}
            </p>
          </div>
        </div>

        {actionableFindings.length > 0 ? (
          <Alert>
            <AlertDescription>
              <div className="font-medium text-foreground">复核事项</div>
              <ul className="mt-2 grid list-disc gap-1 pl-5 text-sm">
                {actionableFindings.map((finding) => (
                  <li key={finding.rule_code}>{finding.message}</li>
                ))}
              </ul>
            </AlertDescription>
          </Alert>
        ) : null}
      </CardContent>
    </Card>
  );
}

function createDefaultWorkflowDates(defaultEndDate: string): WorkflowDates {
  const testEnd = normalizeDate(defaultEndDate) ?? todayIsoDate();
  const startDate = shiftDate(testEnd, { months: -30 });
  const trainStart = shiftDate(startDate, { months: 3 });
  const trainEnd = shiftDate(testEnd, { months: -12, days: -10 });
  const validStart = shiftDate(trainEnd, { days: 10 });
  const validEnd = shiftDate(testEnd, { months: -6, days: -10 });
  const testStart = shiftDate(validEnd, { days: 10 });
  return {
    startDate,
    trainStart,
    trainEnd,
    validStart,
    validEnd,
    testStart,
    testEnd,
  };
}

function shiftDate(
  value: string,
  offsets: { months?: number; days?: number },
): string {
  const date = new Date(`${value}T00:00:00Z`);
  if (offsets.months) {
    date.setUTCMonth(date.getUTCMonth() + offsets.months);
  }
  if (offsets.days) {
    date.setUTCDate(date.getUTCDate() + offsets.days);
  }
  return date.toISOString().slice(0, 10);
}

function normalizeDate(value: string): string | null {
  return /^\d{4}-\d{2}-\d{2}$/.test(value) ? value : null;
}

function todayIsoDate(): string {
  return new Date().toISOString().slice(0, 10);
}

function parseSymbols(value: string): string[] {
  return Array.from(
    new Set(
      value
        .split(/[\s,，;；]+/)
        .map((symbol) => symbol.trim())
        .filter(Boolean),
    ),
  );
}

function isStrictlyOrdered(dates: WorkflowDates): boolean {
  return (
    dates.startDate <= dates.trainStart &&
    dates.trainStart <= dates.trainEnd &&
    dates.trainEnd < dates.validStart &&
    dates.validStart <= dates.validEnd &&
    dates.validEnd < dates.testStart &&
    dates.testStart <= dates.testEnd
  );
}

function metricNumber(value: unknown): string {
  return typeof value === "number" && Number.isFinite(value)
    ? value.toLocaleString("zh-CN")
    : "-";
}

function formatMetric(value: unknown): string {
  if (typeof value !== "number" || !Number.isFinite(value)) {
    return "-";
  }
  return value.toLocaleString("zh-CN", {
    minimumFractionDigits: 4,
    maximumFractionDigits: 4,
  });
}
