"use client";

import { type FormEvent, useEffect, useMemo, useState } from "react";
import { FileCheck2, History, Upload } from "lucide-react";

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
  fetchGicsClassificationImports,
  importGicsClassifications,
} from "@/lib/api-client";
import type {
  DataProviderWithHealthRead,
  GicsClassificationImportRead,
} from "@/types/datahub";

import { formatDateTime } from "./data-format";

const MAX_FILE_BYTES = 10 * 1024 * 1024;

function readFileText(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onerror = () => reject(new Error("CSV 文件读取失败。"));
    reader.onload = () => resolve(typeof reader.result === "string" ? reader.result : "");
    reader.readAsText(file, "UTF-8");
  });
}

type ImportForm = {
  sourcePackage: "gics_direct" | "gics_history";
  schemeVersion: string;
  sourceReference: string;
  sourceFileName: string;
  asOf: string;
  deliveryAt: string;
  licenseAttested: boolean;
  csvContent: string;
};

function defaultImportForm(providerRecord: DataProviderWithHealthRead | undefined): ImportForm {
  const now = new Date();
  const today = now.toISOString().slice(0, 10);
  const configuredReference = providerRecord?.config.license_reference;
  return {
    sourcePackage: "gics_direct",
    schemeVersion: today.slice(0, 7),
    sourceReference: typeof configuredReference === "string" ? configuredReference : "",
    sourceFileName: "",
    asOf: today,
    deliveryAt: now.toISOString(),
    licenseAttested: false,
    csvContent: "",
  };
}

export function GicsImportWorkbench({
  accessToken,
  providerRecord,
}: {
  accessToken: string | null;
  providerRecord: DataProviderWithHealthRead | undefined;
}) {
  const { notify } = useNotifications();
  const [form, setForm] = useState<ImportForm>(() => defaultImportForm(providerRecord));
  const [imports, setImports] = useState<GicsClassificationImportRead[]>([]);
  const [isLoading, setIsLoading] = useState(false);
  const [isImporting, setIsImporting] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const [fileInputKey, setFileInputKey] = useState(0);

  useEffect(() => {
    const configuredReference = providerRecord?.config.license_reference;
    if (typeof configuredReference === "string") {
      setForm((current) => ({ ...current, sourceReference: configuredReference }));
    }
  }, [providerRecord?.config.license_reference]);

  useEffect(() => {
    if (!accessToken) {
      return;
    }
    let cancelled = false;
    setIsLoading(true);
    setLoadError(null);
    fetchGicsClassificationImports(accessToken, 10)
      .then((items) => {
        if (!cancelled) {
          setImports(items);
        }
      })
      .catch((error: unknown) => {
        if (!cancelled) {
          setLoadError(error instanceof Error ? error.message : "GICS 导入记录加载失败。");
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

  const latestImport = imports[0] ?? null;
  const canImport = useMemo(
    () =>
      Boolean(
        accessToken &&
          providerRecord?.operational_status === "ready" &&
          form.sourceReference.trim() &&
          form.sourceFileName &&
          form.csvContent &&
          form.asOf &&
          form.deliveryAt &&
          /^\d{4}-(0[1-9]|1[0-2])$/.test(form.schemeVersion) &&
          form.licenseAttested,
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
      setFormError("请完成授权配置、版本、日期、文件与授权声明后再导入。");
      return;
    }
    setIsImporting(true);
    setFormError(null);
    try {
      const result = await importGicsClassifications(accessToken, {
        source_package: form.sourcePackage,
        scheme_version: form.schemeVersion,
        source_reference: form.sourceReference.trim(),
        source_file_name: form.sourceFileName,
        as_of: form.asOf,
        delivery_at: form.deliveryAt,
        license_attested: true,
        csv_content: form.csvContent,
      });
      setImports((current) => [result, ...current.filter((item) => item.id !== result.id)].slice(0, 10));
      setForm((current) => ({ ...current, sourceFileName: "", csvContent: "", licenseAttested: false }));
      setFileInputKey((current) => current + 1);
      notify({
        message:
          result.status === "completed"
            ? `GICS 导入完成：解析 ${result.row_count} 行，写入 ${result.inserted_record_count} 条分类版本。`
            : `GICS 整批拒绝：发现 ${result.findings.length} 个阻断问题，未写入分类。`,
        variant: result.status === "completed" ? "success" : "error",
      });
    } catch (error: unknown) {
      const message = error instanceof Error ? error.message : "GICS 导入失败。";
      setFormError(message);
      notify({ message, variant: "error" });
    } finally {
      setIsImporting(false);
    }
  }

  return (
    <section aria-labelledby="gics-import-heading" className="flex min-w-0 flex-col gap-4">
      <Card className="shadow-none">
        <CardHeader>
          <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
            <div className="min-w-0">
              <CardTitle id="gics-import-heading">授权文件导入</CardTitle>
              <CardDescription className="mt-1 leading-6">
                接收 GICS Direct / History 正式交付。系统只保存哈希、批次证据与标准化分类，
                不长期保存原始授权文件。
              </CardDescription>
            </div>
            <Badge className="shrink-0 whitespace-nowrap" variant="outline">
              整批原子校验
            </Badge>
          </div>
        </CardHeader>
        <CardContent>
          <form className="flex flex-col gap-4" noValidate onSubmit={(event) => void handleImport(event)}>
            <FieldGroup className="grid gap-4 md:grid-cols-2">
              <Field>
                <FieldLabel htmlFor="gics-source-package">数据包</FieldLabel>
                <Select
                  onValueChange={(value) =>
                    setForm((current) => ({
                      ...current,
                      sourcePackage: value as ImportForm["sourcePackage"],
                    }))
                  }
                  value={form.sourcePackage}
                >
                  <SelectTrigger id="gics-source-package">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectGroup>
                      <SelectItem value="gics_direct">GICS Direct 当前分类</SelectItem>
                      <SelectItem value="gics_history">GICS History 历史分类</SelectItem>
                    </SelectGroup>
                  </SelectContent>
                </Select>
              </Field>
              <Field>
                <FieldLabel htmlFor="gics-scheme-version">分类版本</FieldLabel>
                <Input
                  aria-invalid={!/^\d{4}-(0[1-9]|1[0-2])$/.test(form.schemeVersion)}
                  id="gics-scheme-version"
                  onChange={(event) =>
                    setForm((current) => ({ ...current, schemeVersion: event.target.value }))
                  }
                  placeholder="2025-02"
                  value={form.schemeVersion}
                />
                <FieldDescription>使用供应商交付说明中的版本月份，格式 YYYY-MM。</FieldDescription>
              </Field>
              <Field>
                <FieldLabel htmlFor="gics-source-reference">授权参考</FieldLabel>
                <Input
                  id="gics-source-reference"
                  onChange={(event) =>
                    setForm((current) => ({ ...current, sourceReference: event.target.value }))
                  }
                  value={form.sourceReference}
                />
                <FieldDescription>必须与上方数据源配置完全一致。</FieldDescription>
              </Field>
              <Field>
                <FieldLabel htmlFor="gics-as-of">数据包日期</FieldLabel>
                <DatePicker
                  aria-label="GICS 数据包日期"
                  id="gics-as-of"
                  onChange={(value) => setForm((current) => ({ ...current, asOf: value }))}
                  value={form.asOf}
                />
              </Field>
              <Field>
                <FieldLabel htmlFor="gics-delivery-at">实际收到时间</FieldLabel>
                <Input
                  id="gics-delivery-at"
                  onChange={(event) =>
                    setForm((current) => ({ ...current, deliveryAt: event.target.value }))
                  }
                  placeholder="2025-07-02T09:30:00+08:00"
                  value={form.deliveryAt}
                />
                <FieldDescription>该时间会成为 known_at，避免历史回测前视偏差。</FieldDescription>
              </Field>
              <Field>
                <FieldLabel htmlFor="gics-csv-file">授权 CSV 文件</FieldLabel>
                <Input
                  accept=".csv,text/csv"
                  id="gics-csv-file"
                  key={fileInputKey}
                  onChange={(event) => void handleFileChange(event.target.files?.[0])}
                  type="file"
                />
                <FieldDescription>
                  上限 10 MiB、5,000 行；必须含永久标识、8 位代码、四级名称和来源记录 ID。
                </FieldDescription>
              </Field>
            </FieldGroup>

            <Field orientation="horizontal">
              <Checkbox
                checked={form.licenseAttested}
                id="gics-license-attested"
                onCheckedChange={(checked) =>
                  setForm((current) => ({ ...current, licenseAttested: checked === true }))
                }
              />
              <div className="flex flex-col gap-1">
                <FieldLabel htmlFor="gics-license-attested">确认本次数据具备有效使用授权</FieldLabel>
                <FieldDescription>
                  仅用于本系统内部投资研究、风控与归因，不上传无权使用或再分发的数据。
                </FieldDescription>
              </div>
            </Field>

            {providerRecord?.operational_status !== "ready" ? (
              <Alert>
                <AlertDescription>请先保存授权参考并完成数据源测试，再执行文件导入。</AlertDescription>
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
                最近导入
              </CardTitle>
              <CardDescription className="mt-1">
                可追溯批次、版本、文件哈希与质量结论，不展示原始文件内容。
              </CardDescription>
            </div>
            {latestImport ? (
              <StatusPill tone={latestImport.status === "completed" ? "ok" : "failed"}>
                {latestImport.status === "completed" ? "最近成功" : "最近被拒绝"}
              </StatusPill>
            ) : null}
          </div>
        </CardHeader>
        <CardContent>
          {isLoading ? (
            <LoadingState>正在加载 GICS 导入记录...</LoadingState>
          ) : loadError ? (
            <Alert>
              <AlertDescription>{loadError}</AlertDescription>
            </Alert>
          ) : imports.length === 0 ? (
            <EmptyState title="暂无 GICS 导入记录">
              保存授权配置后，使用上方工作台导入供应商正式交付文件。
            </EmptyState>
          ) : (
            <div className="overflow-x-auto">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>状态</TableHead>
                    <TableHead>数据包 / 版本</TableHead>
                    <TableHead>收到时间</TableHead>
                    <TableHead>结果</TableHead>
                    <TableHead>文件证据</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {imports.map((item) => (
                    <TableRow key={item.id}>
                      <TableCell>
                        <StatusPill tone={item.status === "completed" ? "ok" : "failed"}>
                          {item.status === "completed" ? "已完成" : "整批拒绝"}
                        </StatusPill>
                      </TableCell>
                      <TableCell>
                        <div className="flex min-w-[150px] flex-col gap-1">
                          <span className="font-medium text-foreground">
                            {item.source_package === "gics_direct" ? "GICS Direct" : "GICS History"}
                          </span>
                          <span className="text-xs text-muted-foreground">{item.scheme_version}</span>
                        </div>
                      </TableCell>
                      <TableCell className="whitespace-nowrap">{formatDateTime(item.delivery_at)}</TableCell>
                      <TableCell>
                        <div className="flex min-w-[150px] flex-col gap-1">
                          <span>{item.row_count} 行 / {item.resolved_instrument_count} 只证券</span>
                          <span className="text-xs text-muted-foreground">
                            {item.status === "completed"
                              ? `写入 ${item.inserted_record_count}，复用 ${item.reused_record_count}`
                              : `${item.findings.length} 个阻断问题`}
                          </span>
                        </div>
                      </TableCell>
                      <TableCell>
                        <div className="flex min-w-[160px] flex-col gap-1">
                          <span className="truncate">{item.source_file_name}</span>
                          <span className="font-mono text-xs text-muted-foreground">
                            SHA-256 {item.file_hash.slice(0, 12)}…
                          </span>
                        </div>
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
          )}
          {latestImport?.status === "completed" ? (
            <div className="mt-4 flex items-start gap-2 text-xs leading-5 text-muted-foreground">
              <FileCheck2 className="mt-0.5 size-4 shrink-0" />
              当前最近批次已通过永久标识、日期区间与整批原子校验。
            </div>
          ) : null}
        </CardContent>
      </Card>
    </section>
  );
}
