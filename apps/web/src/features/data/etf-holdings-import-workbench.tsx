"use client";

import { type FormEvent, useEffect, useMemo, useState } from "react";
import { DatabaseZap, ExternalLink, History, Upload } from "lucide-react";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { DatePicker } from "@/components/ui/date-picker";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldDescription, FieldError, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { useNotifications } from "@/components/ui/notification";
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { StatusPill } from "@/components/ui/status-pill";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import {
  fetchEtfHoldingSnapshots,
  importEtfHoldingSnapshot,
} from "@/lib/api-client";
import { nowChinaIsoString, todayChinaIsoDate } from "@/lib/time";
import type {
  DataProviderWithHealthRead,
  EtfHoldingSnapshotRead,
  EtfHoldingSourceType,
} from "@/types/datahub";

import { formatDateTime } from "./data-format";

const MAX_FILE_BYTES = 10 * 1024 * 1024;

type ImportForm = {
  sourceType: EtfHoldingSourceType;
  etfMarketCode: string;
  etfSymbol: string;
  sourceReference: string;
  sourceDocumentId: string;
  sourceFileName: string;
  asOf: string;
  publishedAt: string;
  officialSourceAttested: boolean;
  csvContent: string;
};

const SOURCE_TYPE_LABELS: Record<EtfHoldingSourceType, string> = {
  daily_portfolio_holdings: "发行人每日组合持仓",
  periodic_portfolio_report: "基金定期报告持仓",
  creation_redemption_basket: "PCF 申购赎回篮子",
};

function defaultImportForm(): ImportForm {
  const now = new Date();
  return {
    sourceType: "daily_portfolio_holdings",
    etfMarketCode: "CN",
    etfSymbol: "",
    sourceReference: "",
    sourceDocumentId: "",
    sourceFileName: "",
    asOf: todayChinaIsoDate(now),
    publishedAt: nowChinaIsoString(now),
    officialSourceAttested: false,
    csvContent: "",
  };
}

function readFileText(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onerror = () => reject(new Error("ETF 披露 CSV 文件读取失败。"));
    reader.onload = () => resolve(typeof reader.result === "string" ? reader.result : "");
    reader.readAsText(file, "UTF-8");
  });
}

function snapshotTone(item: EtfHoldingSnapshotRead) {
  if (item.status === "rejected") {
    return "failed" as const;
  }
  return item.lookthrough_eligible ? ("ok" as const) : ("degraded" as const);
}

function snapshotStatusText(item: EtfHoldingSnapshotRead) {
  if (item.status === "rejected") {
    return "整批拒绝";
  }
  return item.lookthrough_eligible ? "可用于穿透" : "仅保留证据";
}

function formatPercent(value: string | null) {
  if (value === null) {
    return "—";
  }
  return `${(Number(value) * 100).toFixed(2)}%`;
}

export function EtfHoldingsImportWorkbench({
  accessToken,
  providerRecord,
}: {
  accessToken: string | null;
  providerRecord: DataProviderWithHealthRead | undefined;
}) {
  const { notify } = useNotifications();
  const [form, setForm] = useState<ImportForm>(defaultImportForm);
  const [snapshots, setSnapshots] = useState<EtfHoldingSnapshotRead[]>([]);
  const [isLoading, setIsLoading] = useState(false);
  const [isImporting, setIsImporting] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const [fileInputKey, setFileInputKey] = useState(0);

  useEffect(() => {
    if (!accessToken) {
      return;
    }
    let cancelled = false;
    setIsLoading(true);
    setLoadError(null);
    fetchEtfHoldingSnapshots(accessToken, 10)
      .then((items) => {
        if (!cancelled) {
          setSnapshots(items);
        }
      })
      .catch((error: unknown) => {
        if (!cancelled) {
          setLoadError(error instanceof Error ? error.message : "ETF 持仓导入记录加载失败。");
        }
      })
      .finally(() => {
        if (!cancelled) {
          setIsLoading(false);
        }
      });
    return () => {
      cancelled = true;
    };
  }, [accessToken]);

  const canImport = useMemo(
    () =>
      Boolean(
        accessToken &&
          providerRecord?.operational_status === "ready" &&
          form.etfMarketCode.trim() &&
          form.etfSymbol.trim() &&
          form.sourceReference.trim().startsWith("https://") &&
          form.sourceDocumentId.trim() &&
          form.sourceFileName &&
          form.csvContent &&
          form.asOf &&
          form.publishedAt &&
          form.officialSourceAttested,
      ),
    [accessToken, form, providerRecord?.operational_status],
  );

  async function handleFileChange(file: File | undefined) {
    setFormError(null);
    if (!file) {
      setForm((current) => ({ ...current, sourceFileName: "", csvContent: "" }));
      return;
    }
    if (file.size > MAX_FILE_BYTES) {
      setFormError("文件不能超过 10 MiB。");
      setFileInputKey((current) => current + 1);
      return;
    }
    if (!file.name.toLowerCase().endsWith(".csv")) {
      setFormError("请选择 CSV 文件。");
      setFileInputKey((current) => current + 1);
      return;
    }
    try {
      const csvContent = await readFileText(file);
      setForm((current) => ({
        ...current,
        sourceFileName: file.name,
        csvContent,
      }));
    } catch (error: unknown) {
      setFormError(error instanceof Error ? error.message : "CSV 文件读取失败。");
      setFileInputKey((current) => current + 1);
    }
  }

  async function handleImport(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!accessToken || !canImport) {
      setFormError("请完成 ETF、来源、日期、文件和正式来源声明后再导入。");
      return;
    }
    setIsImporting(true);
    setFormError(null);
    try {
      const result = await importEtfHoldingSnapshot(accessToken, {
        etf_identifier_type: "ticker",
        etf_identifier_value: form.etfSymbol.trim().toUpperCase(),
        etf_market_code: form.etfMarketCode.trim().toUpperCase(),
        source_type: form.sourceType,
        source_reference: form.sourceReference.trim(),
        source_document_id: form.sourceDocumentId.trim(),
        source_file_name: form.sourceFileName,
        as_of: form.asOf,
        published_at: form.publishedAt,
        official_source_attested: true,
        csv_content: form.csvContent,
      });
      setSnapshots((current) => [
        result,
        ...current.filter((item) => item.id !== result.id),
      ].slice(0, 10));
      setForm((current) => ({
        ...current,
        sourceFileName: "",
        csvContent: "",
        officialSourceAttested: false,
      }));
      setFileInputKey((current) => current + 1);
      notify({
        message:
          result.status === "rejected"
            ? `ETF 披露整批拒绝：发现 ${result.findings.length} 个阻断问题。`
            : result.lookthrough_eligible
              ? `ETF 正式持仓已导入，可用于 ${result.resolved_component_count} 个成分的实际穿透。`
              : "ETF 披露已保存为证据，但不会作为实际持仓进入风险穿透。",
        variant:
          result.status === "rejected"
            ? "error"
            : result.lookthrough_eligible
              ? "success"
              : "info",
      });
    } catch (error: unknown) {
      const message = error instanceof Error ? error.message : "ETF 披露导入失败。";
      setFormError(message);
      notify({ message, variant: "error" });
    } finally {
      setIsImporting(false);
    }
  }

  const latestSnapshot = snapshots[0] ?? null;

  return (
    <section aria-labelledby="etf-holdings-import-heading" className="flex min-w-0 flex-col gap-4">
      <Card className="shadow-none">
        <CardHeader>
          <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
            <div className="min-w-0">
              <CardTitle id="etf-holdings-import-heading">ETF 披露导入</CardTitle>
              <CardDescription className="mt-1 leading-6">
                导入发行人实际组合、基金定期报告或 PCF。系统按披露时间冻结证据，
                并明确区分投资组合与申赎对价。
              </CardDescription>
            </div>
            <Badge className="shrink-0 whitespace-nowrap" variant="outline">
              正式来源 · 整批校验
            </Badge>
          </div>
        </CardHeader>
        <CardContent>
          <form className="flex flex-col gap-4" noValidate onSubmit={(event) => void handleImport(event)}>
            <FieldGroup className="grid gap-4 md:grid-cols-2">
              <Field>
                <FieldLabel htmlFor="etf-holdings-source-type">披露口径</FieldLabel>
                <Select
                  onValueChange={(value) =>
                    setForm((current) => ({
                      ...current,
                      sourceType: value as EtfHoldingSourceType,
                    }))
                  }
                  value={form.sourceType}
                >
                  <SelectTrigger id="etf-holdings-source-type">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectGroup>
                      <SelectItem value="daily_portfolio_holdings">发行人每日组合持仓</SelectItem>
                      <SelectItem value="periodic_portfolio_report">基金定期报告持仓</SelectItem>
                      <SelectItem value="creation_redemption_basket">PCF 申购赎回篮子</SelectItem>
                    </SelectGroup>
                  </SelectContent>
                </Select>
                <FieldDescription>
                  PCF 只描述申购赎回对价，永远不会被标记为基金实际持仓。
                </FieldDescription>
              </Field>
              <FieldGroup className="grid grid-cols-[minmax(0,0.7fr)_minmax(0,1.3fr)] gap-3">
                <Field>
                  <FieldLabel htmlFor="etf-holdings-market">市场代码</FieldLabel>
                  <Input
                    id="etf-holdings-market"
                    onChange={(event) =>
                      setForm((current) => ({ ...current, etfMarketCode: event.target.value }))
                    }
                    placeholder="CN / US"
                    value={form.etfMarketCode}
                  />
                </Field>
                <Field>
                  <FieldLabel htmlFor="etf-holdings-symbol">ETF 代码</FieldLabel>
                  <Input
                    id="etf-holdings-symbol"
                    onChange={(event) =>
                      setForm((current) => ({ ...current, etfSymbol: event.target.value }))
                    }
                    placeholder="510300.SH / SPY"
                    value={form.etfSymbol}
                  />
                </Field>
              </FieldGroup>
              <Field>
                <FieldLabel htmlFor="etf-holdings-source-reference">原始披露地址</FieldLabel>
                <Input
                  aria-invalid={
                    Boolean(form.sourceReference) && !form.sourceReference.startsWith("https://")
                  }
                  id="etf-holdings-source-reference"
                  onChange={(event) =>
                    setForm((current) => ({ ...current, sourceReference: event.target.value }))
                  }
                  placeholder="https://发行人、交易所或监管机构/..."
                  value={form.sourceReference}
                />
                <FieldDescription>必须是披露机构的 HTTPS 原始页面或文件地址。</FieldDescription>
              </Field>
              <Field>
                <FieldLabel htmlFor="etf-holdings-document-id">来源文档 ID</FieldLabel>
                <Input
                  id="etf-holdings-document-id"
                  onChange={(event) =>
                    setForm((current) => ({ ...current, sourceDocumentId: event.target.value }))
                  }
                  placeholder="发行人文件名、公告编号或 SEC accession"
                  value={form.sourceDocumentId}
                />
              </Field>
              <Field>
                <FieldLabel htmlFor="etf-holdings-as-of">持仓 / PCF 日期</FieldLabel>
                <DatePicker
                  aria-label="ETF 持仓或 PCF 日期"
                  id="etf-holdings-as-of"
                  onChange={(value) => setForm((current) => ({ ...current, asOf: value }))}
                  value={form.asOf}
                />
              </Field>
              <Field>
                <FieldLabel htmlFor="etf-holdings-published-at">实际公开时间</FieldLabel>
                <Input
                  id="etf-holdings-published-at"
                  onChange={(event) =>
                    setForm((current) => ({ ...current, publishedAt: event.target.value }))
                  }
                  placeholder="2026-07-20T08:00:00+08:00"
                  value={form.publishedAt}
                />
                <FieldDescription>该时间决定历史计算何时可以使用这份披露。</FieldDescription>
              </Field>
              <Field>
                <FieldLabel htmlFor="etf-holdings-file">标准化 CSV 文件</FieldLabel>
                <Input
                  accept=".csv,text/csv"
                  id="etf-holdings-file"
                  key={fileInputKey}
                  onChange={(event) => void handleFileChange(event.target.files?.[0])}
                  type="file"
                />
                <FieldDescription>
                  权重使用小数；必须包含成分类型、永久标识、市场、数量、权重、币种和来源记录 ID。
                </FieldDescription>
              </Field>
            </FieldGroup>

            <Field orientation="horizontal">
              <Checkbox
                checked={form.officialSourceAttested}
                id="etf-holdings-source-attested"
                onCheckedChange={(checked) =>
                  setForm((current) => ({
                    ...current,
                    officialSourceAttested: checked === true,
                  }))
                }
              />
              <div className="flex flex-col gap-1">
                <FieldLabel htmlFor="etf-holdings-source-attested">
                  确认文件来自发行人、交易所或监管机构正式披露
                </FieldLabel>
                <FieldDescription>
                  不导入聚合网站估算、网页二次加工或无法复核公开时间的数据。
                </FieldDescription>
              </div>
            </Field>

            {providerRecord?.operational_status !== "ready" ? (
              <Alert>
                <AlertDescription>请先启用并测试 ETF 正式披露数据源。</AlertDescription>
              </Alert>
            ) : null}
            {formError ? (
              <Field data-invalid>
                <FieldError>{formError}</FieldError>
              </Field>
            ) : null}
            <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
              <p className="text-xs leading-5 text-muted-foreground">
                {form.sourceFileName ? `待导入：${form.sourceFileName}` : "尚未选择文件。"}
              </p>
              <Button className="self-start sm:self-auto" disabled={!canImport || isImporting} type="submit">
                <Upload data-icon="inline-start" />
                {isImporting ? "校验并导入中..." : "校验并导入"}
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>

      <Card className="shadow-none">
        <CardHeader>
          <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
            <div>
              <CardTitle className="flex items-center gap-2">
                <History className="size-4" />
                最近证据
              </CardTitle>
              <CardDescription className="mt-1">
                优先使用七日内每日实际组合；指数代理优先于陈旧定期报告，PCF 只供运营核验。
              </CardDescription>
            </div>
            {latestSnapshot ? (
              <StatusPill tone={snapshotTone(latestSnapshot)}>
                {snapshotStatusText(latestSnapshot)}
              </StatusPill>
            ) : null}
          </div>
        </CardHeader>
        <CardContent>
          {isLoading ? (
            <LoadingState>正在加载 ETF 正式披露记录...</LoadingState>
          ) : loadError ? (
            <Alert>
              <AlertDescription>{loadError}</AlertDescription>
            </Alert>
          ) : snapshots.length === 0 ? (
            <EmptyState title="暂无 ETF 正式披露记录">
              从基金管理人、交易所或监管机构下载原始文件，标准化后使用上方入口导入。
            </EmptyState>
          ) : (
            <div className="overflow-x-auto">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>状态</TableHead>
                    <TableHead>ETF / 口径</TableHead>
                    <TableHead>日期</TableHead>
                    <TableHead>质量</TableHead>
                    <TableHead>来源证据</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {snapshots.map((item) => (
                    <TableRow key={item.id}>
                      <TableCell>
                        <StatusPill tone={snapshotTone(item)}>
                          {snapshotStatusText(item)}
                        </StatusPill>
                      </TableCell>
                      <TableCell>
                        <div className="flex min-w-[180px] flex-col gap-1">
                          <span className="font-medium text-foreground">
                            {item.etf_market}:{item.etf_symbol}
                          </span>
                          <span className="text-xs text-muted-foreground">
                            {SOURCE_TYPE_LABELS[item.source_type]}
                          </span>
                        </div>
                      </TableCell>
                      <TableCell>
                        <div className="flex min-w-[150px] flex-col gap-1">
                          <span>{item.as_of}</span>
                          <span className="text-xs text-muted-foreground">
                            公开 {formatDateTime(item.published_at)}
                          </span>
                        </div>
                      </TableCell>
                      <TableCell>
                        <div className="flex min-w-[150px] flex-col gap-1">
                          <span>
                            {item.row_count} 行 / {item.resolved_component_count} 个已映射
                          </span>
                          <span className="text-xs text-muted-foreground">
                            证券权重覆盖 {formatPercent(item.resolved_weight_coverage)}
                          </span>
                        </div>
                      </TableCell>
                      <TableCell>
                        <div className="flex min-w-[180px] flex-col gap-1">
                          <span className="truncate">{item.source_document_id}</span>
                          <span className="font-mono text-xs text-muted-foreground">
                            SHA-256 {item.file_hash.slice(0, 12)}…
                          </span>
                          <Button asChild size="sm" variant="link">
                            <a href={item.source_reference} rel="noreferrer" target="_blank">
                              <ExternalLink data-icon="inline-start" />
                              核对原始披露
                            </a>
                          </Button>
                        </div>
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
          )}
          {latestSnapshot?.lookthrough_eligible ? (
            <div className="mt-4 flex items-start gap-2 text-xs leading-5 text-muted-foreground">
              <DatabaseZap className="mt-0.5 size-4 shrink-0" />
              当前最近快照已通过权重合计与 99.5% 永久证券身份覆盖门槛。
            </div>
          ) : null}
        </CardContent>
      </Card>
    </section>
  );
}
