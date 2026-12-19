"use client";

import { useStockLabel } from "@/features/market/stock-label";
import { PagedItems } from "@/components/ui/paged-items";
import { ContentLayout } from "@/components/ui/content-layout";
import { ChangeEvent, FormEvent, useEffect, useMemo, useState } from "react";
import { Download, FileCheck2, Upload } from "lucide-react";

import { InlineGroup } from "@/components/layout/inline-group";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import {
  Field,
  FieldDescription,
  FieldGroup,
  FieldLabel,
} from "@/components/ui/field";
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
import { StatusPill, type StatusTone } from "@/components/ui/status-pill";
import { Table, TableBody, TableCell, TableColumns, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Textarea } from "@/components/ui/textarea";
import {
  applyBrokerStatementImport,
  createBrokerStatementImport,
  createFutuOpenDCashDividendImport,
  createIbkrFlexCorporateActionImport,
  fetchBrokerStatementImport,
  fetchBrokerStatementImports,
  fetchBrokerStatementTemplate,
  previewFutuOpenDCashFlow,
  rejectBrokerStatementImport,
} from "@/lib/api/broker-statements";
import { fetchCorporateActionEntitlements } from "@/lib/api/corporate-actions";
import type {
  BrokerStatementEntryRead,
  BrokerStatementImportDetailRead,
  BrokerStatementImportRead,
  FutuOpenDCashFlowPreviewRowRead,
} from "@/types/broker-statement";
import type { CorporateActionEntitlementRead } from "@/types/corporate-action";
import type { SettingsAccountRead } from "@/types/settings";

import { formatDateTime } from "./settings-format";

type SettingsBrokerStatementPanelProps = {
  accessToken: string;
  accounts: SettingsAccountRead[];
  canManage: boolean;
};

type StatementImportFormat =
  | "standard_csv"
  | "ibkr_flex_xml"
  | "ibkr_flex_csv"
  | "futu_opend_csv";

type IbkrEnvironment = "paper" | "live" | "historical_import";
type FutuEnvironment = "live" | "historical_import";
type FutuCashFlowRole = "ignore" | "gross_dividend" | "withholding_tax";

const FUTU_CASH_FLOW_ROLE_OPTIONS: Array<{
  value: FutuCashFlowRole;
  label: string;
}> = [
  { value: "ignore", label: "忽略" },
  { value: "gross_dividend", label: "税前股息" },
  { value: "withholding_tax", label: "预扣税" },
];

function importTone(status: BrokerStatementImportRead["status"]): StatusTone {
  if (status === "applied") {
    return "ok";
  }
  if (status === "blocked") {
    return "failed";
  }
  if (status === "rejected") {
    return "degraded";
  }
  return "neutral";
}

function importStatusText(status: BrokerStatementImportRead["status"]): string {
  return {
    applied: "已应用",
    blocked: "校验阻断",
    rejected: "已驳回",
    review: "待审查",
  }[status];
}

function recordTypeText(recordType: BrokerStatementEntryRead["record_type"]) {
  return {
    balance: "日终余额",
    cash_flow: "外部资金流",
    corporate_action: "公司行动结算",
    position: "日终持仓",
    trade: "券商成交",
  }[recordType];
}

function entrySubject(entry: BrokerStatementEntryRead, stockLabel: (value: string) => string): string {
  const data = entry.normalized_data;
  if (entry.record_type === "balance") {
    return `现金 ${String(data.cash_balance ?? "—")}`;
  }
  if (entry.record_type === "position") {
    return `${stockLabel(String(data.symbol ?? "—"))} · 数量 ${String(data.quantity ?? "—")}`;
  }
  if (entry.record_type === "trade") {
    return `${data.side === "buy" ? "买入" : "卖出"} ${String(
      stockLabel(String(data.symbol ?? "—")),
    )} · ${String(data.quantity ?? "—")}`;
  }
  if (entry.record_type === "corporate_action") {
    return `${stockLabel(String(data.symbol ?? "—"))} · 现金 ${String(
      data.actual_net_cash ?? "0",
    )} · 股份 ${String(data.actual_share_quantity ?? "0")}`;
  }
  return `${String(data.cash_flow_type ?? "—")} · ${String(data.amount ?? "—")}`;
}

async function readFileAsText(file: File): Promise<string> {
  return await new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onerror = () => reject(new Error("账单文件读取失败。"));
    reader.onload = () => resolve(String(reader.result ?? ""));
    reader.readAsText(file, "UTF-8");
  });
}

function pastedFileName(format: StatementImportFormat): string {
  if (format === "ibkr_flex_xml") {
    return "手工粘贴 IBKR Flex.xml";
  }
  if (format === "ibkr_flex_csv") {
    return "手工粘贴 IBKR Flex.csv";
  }
  if (format === "futu_opend_csv") {
    return "手工粘贴富途 OpenD 资金流水.csv";
  }
  return "手工粘贴历史账单.csv";
}

function sourceFormatText(
  sourceFormat: string,
  summary?: Record<string, unknown>,
): string {
  if (sourceFormat === "ibkr-flex-corporate-actions-v1") {
    const sourceAdapter = summary?.source_adapter;
    const contentFormat =
      sourceAdapter &&
      typeof sourceAdapter === "object" &&
      "content_format" in sourceAdapter
        ? sourceAdapter.content_format
        : null;
    return contentFormat === "xml"
      ? "IBKR Flex XML"
      : contentFormat === "csv"
        ? "IBKR Flex CSV"
        : "IBKR Flex 原生";
  }
  if (sourceFormat === "futu-opend-cash-flow-v1") {
    return "富途 OpenD 资金流水";
  }
  return sourceFormat === "wealthquant-broker-history-csv-v1"
    ? "标准历史 CSV"
    : sourceFormat;
}

function corporateActionValidationText(sourceFormat: string): string {
  if (sourceFormat === "ibkr-flex-corporate-actions-v1") {
    return "证券身份、币种、ActionID、金额与股份变动均已标准化；仍需人工核对原始券商报表。";
  }
  if (sourceFormat === "futu-opend-cash-flow-v1") {
    return "证券身份、币种、cashflow_id、金额与流水角色均已标准化；仍需人工核对原始券商报表。";
  }
  return "证券身份、币种、外部事件 ID、金额与股份变动均已标准化；仍需人工核对原始券商报表。";
}

export function SettingsBrokerStatementPanel({
  accessToken,
  accounts,
  canManage,
}: SettingsBrokerStatementPanelProps) {
  const stockLabel = useStockLabel();
  const { notify } = useNotifications();
  const [imports, setImports] = useState<BrokerStatementImportRead[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [loadError, setLoadError] = useState("");
  const [uploadOpen, setUploadOpen] = useState(false);
  const [detailOpen, setDetailOpen] = useState(false);
  const [selectedDetail, setSelectedDetail] =
    useState<BrokerStatementImportDetailRead | null>(null);
  const [importFormat, setImportFormat] =
    useState<StatementImportFormat>("standard_csv");
  const [accountId, setAccountId] = useState(accounts[0]?.id ?? "");
  const [brokerType, setBrokerType] = useState("historical");
  const [market, setMarket] = useState("US");
  const [ibkrEnvironment, setIbkrEnvironment] =
    useState<IbkrEnvironment>("historical_import");
  const [futuEnvironment, setFutuEnvironment] =
    useState<FutuEnvironment>("historical_import");
  const [externalAccountId, setExternalAccountId] = useState("");
  const [futuEntitlements, setFutuEntitlements] = useState<
    CorporateActionEntitlementRead[]
  >([]);
  const [futuEntitlementId, setFutuEntitlementId] = useState("");
  const [futuEntitlementsLoading, setFutuEntitlementsLoading] = useState(false);
  const [futuEntitlementError, setFutuEntitlementError] = useState("");
  const [futuPreviewRows, setFutuPreviewRows] = useState<
    FutuOpenDCashFlowPreviewRowRead[]
  >([]);
  const [futuCashFlowRoles, setFutuCashFlowRoles] = useState<
    Record<string, FutuCashFlowRole>
  >({});
  const [fileName, setFileName] = useState("");
  const [csvContent, setCsvContent] = useState("");
  const [reason, setReason] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const selectedAccount = useMemo(
    () => accounts.find((account) => account.id === accountId) ?? null,
    [accountId, accounts],
  );

  useEffect(() => {
    if (importFormat !== "futu_opend_csv" || !selectedAccount) {
      setFutuEntitlements([]);
      setFutuEntitlementId("");
      setFutuEntitlementsLoading(false);
      setFutuEntitlementError("");
      return;
    }
    let cancelled = false;
    setFutuEntitlementsLoading(true);
    setFutuEntitlementError("");
    void fetchCorporateActionEntitlements(
      accessToken,
      selectedAccount.portfolio_id,
      {
        accountId: selectedAccount.id,
        status: "awaiting_broker",
        limit: 100,
      },
    )
      .then((items) => {
        if (cancelled) {
          return;
        }
        const eligible = items.filter(
          (item) =>
            item.execution_mode === "broker_expected" &&
            Number(item.gross_cash_amount) > 0 &&
            Number(item.share_quantity) === 0,
        );
        setFutuEntitlements(eligible);
        setFutuEntitlementsLoading(false);
        setFutuEntitlementId((current) =>
          eligible.some((item) => item.id === current) ? current : "",
        );
      })
      .catch((error: unknown) => {
        if (!cancelled) {
          setFutuEntitlements([]);
          setFutuEntitlementId("");
          setFutuEntitlementsLoading(false);
          setFutuEntitlementError(
            error instanceof Error
              ? error.message
              : "待结算公司行动加载失败。",
          );
        }
      });
    return () => {
      cancelled = true;
    };
  }, [accessToken, importFormat, selectedAccount]);

  async function loadImports() {
    setIsLoading(true);
    setLoadError("");
    try {
      setImports(await fetchBrokerStatementImports(accessToken));
    } catch (error: unknown) {
      setLoadError(
        error instanceof Error ? error.message : "历史账单导入记录加载失败。",
      );
    } finally {
      setIsLoading(false);
    }
  }

  useEffect(() => {
    void loadImports();
    // loadImports 只依赖登录令牌，避免对话框局部状态触发重复请求。
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [accessToken]);

  async function handleFileChange(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    if (!file) {
      setFileName("");
      setCsvContent("");
      return;
    }
    const expectedExtension =
      importFormat === "ibkr_flex_xml" ? ".xml" : ".csv";
    if (!file.name.toLowerCase().endsWith(expectedExtension)) {
      notify({
        message: `当前导入格式需要 ${expectedExtension.toUpperCase()} 文件。`,
        variant: "error",
      });
      event.target.value = "";
      return;
    }
    try {
      const content = await readFileAsText(file);
      setFileName(file.name);
      setCsvContent(content);
      setFutuPreviewRows([]);
      setFutuCashFlowRoles({});
    } catch (error: unknown) {
      notify({
        message: error instanceof Error ? error.message : "账单文件读取失败。",
        variant: "error",
      });
    }
  }

  async function handleDownloadTemplate() {
    try {
      const template = await fetchBrokerStatementTemplate(accessToken);
      const url = URL.createObjectURL(
        new Blob(["\uFEFF", template.csv_content], {
          type: "text/csv;charset=utf-8",
        }),
      );
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = template.file_name;
      anchor.click();
      URL.revokeObjectURL(url);
    } catch (error: unknown) {
      notify({
        message: error instanceof Error ? error.message : "账单模板下载失败。",
        variant: "error",
      });
    }
  }

  async function handleUpload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedAccount || !fileName || !csvContent) {
      notify({ message: "请选择账户并提供账单内容。", variant: "error" });
      return;
    }
    if (importFormat === "standard_csv" && !brokerType.trim()) {
      notify({ message: "请填写券商类型。", variant: "error" });
      return;
    }
    if (
      (importFormat === "ibkr_flex_xml" ||
        importFormat === "ibkr_flex_csv") &&
      !market
    ) {
      notify({ message: "请选择 IBKR 公司行动所属市场。", variant: "error" });
      return;
    }
    if (
      importFormat === "futu_opend_csv" &&
      (!externalAccountId.trim() || !futuEntitlementId)
    ) {
      notify({
        message: "请选择待结算现金股息并填写富途交易业务账户 ID。",
        variant: "error",
      });
      return;
    }
    const futuGrossIds = Object.entries(futuCashFlowRoles)
      .filter(([, role]) => role === "gross_dividend")
      .map(([cashflowId]) => cashflowId);
    const futuTaxIds = Object.entries(futuCashFlowRoles)
      .filter(([, role]) => role === "withholding_tax")
      .map(([cashflowId]) => cashflowId);
    if (
      importFormat === "futu_opend_csv" &&
      futuPreviewRows.length > 0 &&
      futuGrossIds.length === 0
    ) {
      notify({
        message: "请至少把一条正向 IN 流水标记为税前股息。",
        variant: "error",
      });
      return;
    }
    setIsSubmitting(true);
    try {
      if (importFormat === "futu_opend_csv" && futuPreviewRows.length === 0) {
        const preview = await previewFutuOpenDCashFlow(accessToken, {
          content: csvContent,
        });
        setFutuPreviewRows(preview.rows);
        setFutuCashFlowRoles(
          Object.fromEntries(
            preview.rows.map((row) => [row.cashflow_id, "ignore"]),
          ),
        );
        notify({
          message: `已读取 ${preview.source_row_count} 条原始流水，请显式标记税前股息和预扣税。`,
          variant: "info",
        });
        return;
      }
      const nonce =
        globalThis.crypto?.randomUUID?.() ??
        `${Date.now()}-${Math.random().toString(16).slice(2)}`;
      const detail =
        importFormat === "standard_csv"
          ? await createBrokerStatementImport(accessToken, {
              portfolio_id: selectedAccount.portfolio_id,
              account_id: selectedAccount.id,
              broker_type: brokerType.trim(),
              environment: "historical_import",
              external_account_id: externalAccountId.trim() || null,
              source_file_name: fileName,
              csv_content: csvContent,
              idempotency_key: `broker-history-${nonce}`,
            })
          : importFormat === "futu_opend_csv"
            ? await createFutuOpenDCashDividendImport(accessToken, {
                portfolio_id: selectedAccount.portfolio_id,
                account_id: selectedAccount.id,
                environment: futuEnvironment,
                external_account_id: externalAccountId.trim(),
                entitlement_id: futuEntitlementId,
                source_file_name: fileName,
                content: csvContent,
                gross_cashflow_ids: futuGrossIds,
                tax_cashflow_ids: futuTaxIds,
                idempotency_key: `futu-opend-${nonce}`,
              })
            : await createIbkrFlexCorporateActionImport(accessToken, {
                portfolio_id: selectedAccount.portfolio_id,
                account_id: selectedAccount.id,
                market,
                environment: ibkrEnvironment,
                external_account_id: externalAccountId.trim() || null,
                entitlement_id: null,
                content_format:
                  importFormat === "ibkr_flex_xml" ? "xml" : "csv",
                source_file_name: fileName,
                content: csvContent,
                idempotency_key: `ibkr-flex-${nonce}`,
              });
      setImports((current) => [
        detail,
        ...current.filter((item) => item.id !== detail.id),
      ]);
      setSelectedDetail(detail);
      setReason("");
      setUploadOpen(false);
      setDetailOpen(true);
      notify({
        message:
          detail.status === "review"
            ? "账单校验通过，请核对日期、金额、股份和原始行后再应用。"
            : "账单存在阻断项，当前不能写入历史账本。",
        variant: detail.status === "review" ? "success" : "error",
      });
    } catch (error: unknown) {
      notify({
        message: error instanceof Error ? error.message : "历史账单解析失败。",
        variant: "error",
      });
    } finally {
      setIsSubmitting(false);
    }
  }

  async function handleOpenDetail(item: BrokerStatementImportRead) {
    setIsSubmitting(true);
    try {
      setSelectedDetail(await fetchBrokerStatementImport(accessToken, item.id));
      setReason("");
      setDetailOpen(true);
    } catch (error: unknown) {
      notify({
        message: error instanceof Error ? error.message : "账单证据加载失败。",
        variant: "error",
      });
    } finally {
      setIsSubmitting(false);
    }
  }

  async function handleDecision(action: "apply" | "reject") {
    if (!selectedDetail || reason.trim().length < 10) {
      notify({ message: "请填写至少 10 个字的审查理由。", variant: "error" });
      return;
    }
    setIsSubmitting(true);
    try {
      const updated =
        action === "apply"
          ? await applyBrokerStatementImport(accessToken, selectedDetail.id, {
              expected_review_version: selectedDetail.review_version,
              reason: reason.trim(),
            })
          : await rejectBrokerStatementImport(accessToken, selectedDetail.id, {
              expected_review_version: selectedDetail.review_version,
              reason: reason.trim(),
            });
      setImports((current) =>
        current.map((item) => (item.id === updated.id ? updated : item)),
      );
      setSelectedDetail({ ...selectedDetail, ...updated });
      setReason("");
      notify({
        message:
          action === "apply"
            ? "券商账单已应用；当前账户余额和持仓未被改写。"
            : "券商账单导入已驳回并保留审查证据。",
        variant: action === "apply" ? "success" : "info",
      });
    } catch (error: unknown) {
      notify({
        message: error instanceof Error ? error.message : "账单审查操作失败。",
        variant: "error",
      });
    } finally {
      setIsSubmitting(false);
    }
  }

  return (
    <>
      <ContentLayout>
        <Alert>
          <FileCheck2 />
          <AlertTitle>原始券商事实先审后入账</AlertTitle>
          <AlertDescription>
            历史迁移 CSV 必须提供完整日终余额/持仓，并让相邻快照与成交、入金、出金和公司行动守恒；
            仅补录券商公司行动实际结果时可以只提供 corporate_action 行。
            IBKR Flex 可直接导入 Corporate Actions 与 Cash Transactions 原始报表。
            富途 OpenD 可导入 get_acc_cash_flow 导出的官方字段，并由你明确选择流水
            ID 绑定待结算现金股息。
            应用后只补建历史账本与结算证据，不修改今天的账户现金或持仓，也不会猜测策略归属。
          </AlertDescription>
        </Alert>
        <InlineGroup align="stretch">
          <Button
            disabled={isSubmitting}
            onClick={() => void handleDownloadTemplate()}
            size="sm"
            variant="outline"
          >
            <Download data-icon="inline-start" />
            下载标准模板
          </Button>
          <Dialog open={uploadOpen} onOpenChange={setUploadOpen}>
            <DialogTrigger asChild>
              <Button disabled={!canManage || accounts.length === 0} size="sm">
                <Upload data-icon="inline-start" />
                导入券商账单
              </Button>
            </DialogTrigger>
            <DialogContent size="form">
              <form className="flex flex-col gap-6" onSubmit={handleUpload}>
                <DialogHeader>
                  <DialogTitle>导入券商账单</DialogTitle>
                  <DialogDescription>
                    先解析校验，再在证据页人工应用。通用模板用于完整历史迁移；IBKR
                    Flex 原生导入只接收官方字段，并要求同时包含 Corporate Actions 与
                    Cash Transactions 以核对股息和预扣税；富途 OpenD 导入要求人工
                    标记具有稳定 cashflow_id 的税前股息与预扣税流水。
                  </DialogDescription>
                </DialogHeader>
                <FieldGroup>
                  <Field>
                    <FieldLabel htmlFor="statement-import-format">
                      导入格式
                    </FieldLabel>
                    <Select
                      onValueChange={(value) => {
                        setImportFormat(value as StatementImportFormat);
                        setFileName("");
                        setCsvContent("");
                        setFutuPreviewRows([]);
                        setFutuCashFlowRoles({});
                      }}
                      value={importFormat}
                    >
                      <SelectTrigger id="statement-import-format">
                        <SelectValue />
                      </SelectTrigger>
                      <SelectContent>
                        <SelectGroup>
                          <SelectItem value="standard_csv">
                            WealthQuant 标准历史 CSV
                          </SelectItem>
                          <SelectItem value="ibkr_flex_xml">
                            IBKR Flex 原生 XML
                          </SelectItem>
                          <SelectItem value="ibkr_flex_csv">
                            IBKR Flex 原生分段 CSV
                          </SelectItem>
                          <SelectItem value="futu_opend_csv">
                            富途 OpenD 资金流水 CSV
                          </SelectItem>
                        </SelectGroup>
                      </SelectContent>
                    </Select>
                    <FieldDescription>
                      原始券商文件请选择对应 adapter，不要先转换成通用模板后丢失
                      transaction ID。
                    </FieldDescription>
                  </Field>
                  <Field>
                    <FieldLabel htmlFor="statement-account">目标账本账户</FieldLabel>
                    <Select
                      onValueChange={(value) => {
                        setAccountId(value);
                        setFutuEntitlementId("");
                        setFutuPreviewRows([]);
                        setFutuCashFlowRoles({});
                      }}
                      value={accountId}
                    >
                      <SelectTrigger id="statement-account">
                        <SelectValue placeholder="选择账户" />
                      </SelectTrigger>
                      <SelectContent>
                        <SelectGroup>
                          {accounts.map((account) => (
                            <SelectItem key={account.id} value={account.id}>
                              {account.portfolio_name} · {account.name} ·{" "}
                              {account.currency}
                            </SelectItem>
                          ))}
                        </SelectGroup>
                      </SelectContent>
                    </Select>
                  </Field>
                  {importFormat === "standard_csv" ? (
                    <Field>
                      <FieldLabel htmlFor="statement-broker-type">
                        券商类型
                      </FieldLabel>
                      <Input
                        id="statement-broker-type"
                        maxLength={40}
                        onChange={(event) => setBrokerType(event.target.value)}
                        value={brokerType}
                      />
                      <FieldDescription>
                        使用稳定的券商代码，例如 ibkr、futu、qmt；同一 execution ID
                        不能重复导入。
                      </FieldDescription>
                    </Field>
                  ) : importFormat === "futu_opend_csv" ? (
                    <>
                      <Field>
                        <FieldLabel htmlFor="statement-futu-environment">
                          富途环境
                        </FieldLabel>
                        <Select
                          onValueChange={(value) =>
                            setFutuEnvironment(value as FutuEnvironment)
                          }
                          value={futuEnvironment}
                        >
                          <SelectTrigger id="statement-futu-environment">
                            <SelectValue />
                          </SelectTrigger>
                          <SelectContent>
                            <SelectGroup>
                              <SelectItem value="historical_import">
                                历史导入
                              </SelectItem>
                              <SelectItem value="live">实盘账户</SelectItem>
                            </SelectGroup>
                          </SelectContent>
                        </Select>
                        <FieldDescription>
                          OpenD 模拟账户不提供资金流水查询，因此此处不允许标记为 paper。
                        </FieldDescription>
                      </Field>
                      <Field>
                        <FieldLabel htmlFor="statement-futu-entitlement">
                          待结算现金股息
                        </FieldLabel>
                        <Select
                          disabled={
                            futuEntitlementsLoading ||
                            futuEntitlements.length === 0
                          }
                          onValueChange={(value) => {
                            setFutuEntitlementId(value);
                            setFutuPreviewRows([]);
                            setFutuCashFlowRoles({});
                          }}
                          value={futuEntitlementId}
                        >
                          <SelectTrigger id="statement-futu-entitlement">
                            <SelectValue placeholder="选择等待券商结算的权益" />
                          </SelectTrigger>
                          <SelectContent>
                            <SelectGroup>
                              {futuEntitlements.map((item) => (
                                <SelectItem key={item.id} value={item.id}>
                                  {item.payable_date ?? item.ex_date} · 税前{" "}
                                  {item.gross_cash_amount} {item.currency} · 税额{" "}
                                  {item.estimated_tax_amount}
                                </SelectItem>
                              ))}
                            </SelectGroup>
                          </SelectContent>
                        </Select>
                        <FieldDescription>
                          {futuEntitlementsLoading
                            ? "正在加载该账户等待券商结算的纯现金股息..."
                            : futuEntitlementError ||
                              (futuEntitlements.length > 0
                                ? "证券身份来自已冻结权益，资金流水备注不会参与证券匹配。"
                                : "该账户当前没有可由 OpenD 现金流水核销的待结算纯现金股息。")}
                        </FieldDescription>
                      </Field>
                    </>
                  ) : (
                    <>
                      <Field>
                        <FieldLabel htmlFor="statement-market">
                          公司行动市场
                        </FieldLabel>
                        <Select onValueChange={setMarket} value={market}>
                          <SelectTrigger id="statement-market">
                            <SelectValue />
                          </SelectTrigger>
                          <SelectContent>
                            <SelectGroup>
                              <SelectItem value="US">美国（US）</SelectItem>
                              <SelectItem value="HK">香港（HK）</SelectItem>
                              <SelectItem value="CN">中国内地（CN）</SelectItem>
                            </SelectGroup>
                          </SelectContent>
                        </Select>
                        <FieldDescription>
                          一个源文件只归属一个市场；conid 用于核对源内身份一致，
                          入账按市场与历史 symbol 解析永久证券。
                        </FieldDescription>
                      </Field>
                      <Field>
                        <FieldLabel htmlFor="statement-ibkr-environment">
                          IBKR 环境
                        </FieldLabel>
                        <Select
                          onValueChange={(value) =>
                            setIbkrEnvironment(value as IbkrEnvironment)
                          }
                          value={ibkrEnvironment}
                        >
                          <SelectTrigger id="statement-ibkr-environment">
                            <SelectValue />
                          </SelectTrigger>
                          <SelectContent>
                            <SelectGroup>
                              <SelectItem value="historical_import">
                                历史导入
                              </SelectItem>
                              <SelectItem value="paper">模拟账户</SelectItem>
                              <SelectItem value="live">实盘账户</SelectItem>
                            </SelectGroup>
                          </SelectContent>
                        </Select>
                      </Field>
                    </>
                  )}
                  <Field>
                    <FieldLabel htmlFor="statement-external-account">
                      券商账户号{importFormat === "standard_csv" ? "（可选）" : ""}
                    </FieldLabel>
                    <Input
                      id="statement-external-account"
                      maxLength={160}
                      onChange={(event) => setExternalAccountId(event.target.value)}
                      value={externalAccountId}
                    />
                    {importFormat !== "standard_csv" ? (
                      <FieldDescription>
                        {importFormat === "futu_opend_csv"
                          ? "填写调用 get_acc_cash_flow 时使用的 acc_id；官方返回行不重复携带账户号，因此该值作为请求上下文证据保存。"
                          : "建议填写 U 开头的 Flex 账户号；填写后会与报表账户严格核对。"}
                      </FieldDescription>
                    ) : null}
                  </Field>
                  <Field>
                    <FieldLabel htmlFor="statement-file">
                      {importFormat === "ibkr_flex_xml"
                        ? "IBKR Flex XML 文件"
                        : importFormat === "ibkr_flex_csv"
                          ? "IBKR Flex 分段 CSV 文件"
                          : importFormat === "futu_opend_csv"
                            ? "富途 OpenD 资金流水 CSV"
                            : "标准 CSV 文件"}
                    </FieldLabel>
                    <Input
                      accept={
                        importFormat === "ibkr_flex_xml"
                          ? ".xml,application/xml,text/xml"
                          : ".csv,text/csv"
                      }
                      id="statement-file"
                      onChange={(event) => void handleFileChange(event)}
                      type="file"
                    />
                    <FieldDescription>
                      单文件最多 2 MiB / 5,000 行；源文件 SHA-256 与标准化证据会写入批次，
                      原始券商文件正文不会持久化。
                    </FieldDescription>
                  </Field>
                  <Field>
                    <FieldLabel htmlFor="statement-csv-content">
                      或直接粘贴账单内容
                    </FieldLabel>
                    <Textarea
                      id="statement-csv-content"
                      maxLength={2_000_000}
                      onChange={(event) => {
                        const content = event.target.value;
                        setCsvContent(content);
                        setFutuPreviewRows([]);
                        setFutuCashFlowRoles({});
                        if (!fileName || fileName.startsWith("手工粘贴")) {
                          setFileName(content ? pastedFileName(importFormat) : "");
                        }
                      }}
                      placeholder={
                        importFormat === "ibkr_flex_xml"
                          ? "<FlexQueryResponse>..."
                          : importFormat === "ibkr_flex_csv"
                            ? "Corporate Actions,Header,..."
                            : importFormat === "futu_opend_csv"
                              ? "cashflow_id,clearing_date,settlement_date,currency,..."
                              : "record_type,record_date,currency,..."
                      }
                      rows={8}
                      value={csvContent}
                    />
                    <FieldDescription>
                      与文件上传使用相同的格式校验、2 MiB 限制和源内容哈希。
                    </FieldDescription>
                  </Field>
                  {importFormat === "futu_opend_csv" &&
                  futuPreviewRows.length > 0 ? (
                    <Field>
                      <p className="text-sm font-medium">逐条标记资金流水</p>
                      <FieldDescription>
                        系统不会根据 cashflow_type 或 remark 猜测含义。只把你明确标记的
                        cashflow_id 作为这笔股息的券商事实，其余行保持忽略。
                      </FieldDescription>
                      <div className="flex max-h-72 flex-col gap-2 overflow-y-auto rounded-lg border p-2">
                        {futuPreviewRows.map((row) => (
                          <article
                            className="grid gap-3 rounded-md border bg-card p-3 sm:grid-cols-[minmax(0,1fr)_12rem]"
                            key={row.cashflow_id}
                          >
                            <div className="min-w-0 text-sm">
                              <p className="font-medium">
                                #{row.cashflow_id} · {row.cashflow_direction}{" "}
                                {row.cashflow_amount} {row.currency}
                              </p>
                              <p className="mt-1 text-muted-foreground">
                                交收 {row.settlement_date} · {row.cashflow_type}
                              </p>
                              {row.cashflow_remark ? (
                                <p className="mt-1 break-words text-xs text-muted-foreground">
                                  {row.cashflow_remark}
                                </p>
                              ) : null}
                            </div>
                            <div>
                              <FieldLabel
                                htmlFor={`futu-cashflow-role-${row.cashflow_id}-ignore`}
                                id={`futu-cashflow-role-${row.cashflow_id}-label`}
                              >
                                本次角色
                              </FieldLabel>
                              <div
                                aria-labelledby={`futu-cashflow-role-${row.cashflow_id}-label`}
                                className="mt-1 grid grid-cols-3 gap-1"
                                role="radiogroup"
                              >
                                {FUTU_CASH_FLOW_ROLE_OPTIONS.map((option) => {
                                  const isSelected =
                                    (futuCashFlowRoles[row.cashflow_id] ??
                                      "ignore") === option.value;
                                  return (
                                    <Button
                                      aria-checked={isSelected}
                                      aria-label={option.label}
                                      className="h-8 px-2 text-xs"
                                      id={`futu-cashflow-role-${row.cashflow_id}-${option.value}`}
                                      key={option.value}
                                      onClick={() =>
                                        setFutuCashFlowRoles((current) => ({
                                          ...current,
                                          [row.cashflow_id]: option.value,
                                        }))
                                      }
                                      role="radio"
                                      size="sm"
                                      type="button"
                                      variant={
                                        isSelected ? "secondary" : "outline"
                                      }
                                    >
                                      {option.label}
                                    </Button>
                                  );
                                })}
                              </div>
                            </div>
                          </article>
                        ))}
                      </div>
                    </Field>
                  ) : null}
                </FieldGroup>
                <DialogFooter>
                  <Button
                    disabled={isSubmitting}
                    onClick={() => setUploadOpen(false)}
                    type="button"
                    variant="outline"
                  >
                    取消
                  </Button>
                  <Button disabled={isSubmitting || !csvContent} type="submit">
                    {isSubmitting
                      ? "正在校验..."
                      : importFormat === "futu_opend_csv" &&
                          futuPreviewRows.length === 0
                        ? "读取原始资金流水"
                        : "校验并生成预览"}
                  </Button>
                </DialogFooter>
              </form>
            </DialogContent>
          </Dialog>
        </InlineGroup>

        {isLoading ? <LoadingState>正在加载历史账单记录...</LoadingState> : null}
        {loadError ? (
          <Alert variant="destructive">
            <AlertTitle>历史账单记录加载失败</AlertTitle>
            <AlertDescription>{loadError}</AlertDescription>
          </Alert>
        ) : null}
        {!isLoading && !loadError && imports.length === 0 ? (
          <EmptyState title="尚未导入历史账单">
            需要补建迁移前绩效时，先下载模板并从券商原始报表整理完整日终事实。
          </EmptyState>
        ) : null}
        {imports.length > 0 ? (
          <PagedItems items={imports} label="导入批次" size={6}>{(visible) => (
            <div>
              <div className="flex flex-col gap-3 md:hidden">
                {visible.map((item) => (
                  <article
                    className="flex flex-col gap-3 rounded-lg border bg-card p-4"
                    key={item.id}
                  >
                    <div className="flex items-start justify-between gap-3">
                      <div className="min-w-0">
                        <p className="break-words text-sm font-semibold">
                          {item.source_file_name}
                        </p>
                        <p className="mt-1 text-xs text-muted-foreground">
                          {item.broker_type} · {item.currency} ·{" "}
                          {sourceFormatText(item.source_format, item.summary)}
                        </p>
                      </div>
                      <StatusPill tone={importTone(item.status)}>
                        {importStatusText(item.status)}
                      </StatusPill>
                    </div>
                    <dl className="grid grid-cols-2 gap-3 text-sm">
                      <div>
                        <dt className="text-xs text-muted-foreground">日期范围</dt>
                        <dd className="mt-1">
                          {item.period_start ?? "—"}
                          <br />
                          至 {item.period_end ?? "—"}
                        </dd>
                      </div>
                      <div>
                        <dt className="text-xs text-muted-foreground">导入内容</dt>
                        <dd className="mt-1">
                          {item.snapshot_count} 快照 · {item.trade_count} 成交
                          <br />
                          {item.cash_flow_count} 资金流 ·{" "}
                          {item.corporate_action_count ?? 0} 公司行动
                        </dd>
                      </div>
                    </dl>
                    <Button
                      disabled={isSubmitting}
                      onClick={() => void handleOpenDetail(item)}
                      size="sm"
                      variant="outline"
                    >
                      查看证据
                    </Button>
                  </article>
                ))}
              </div>
              <div className="hidden overflow-hidden rounded-lg border md:block">
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>批次</TableHead>
                      <TableHead>范围</TableHead>
                      <TableHead>内容</TableHead>
                      <TableHead>状态</TableHead>
                      <TableHead className="text-right">操作</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {visible.map((item) => (
                      <TableRow key={item.id}>
                        <TableCell>
                          <p className="font-medium">{item.source_file_name}</p>
                          <p className="mt-1 text-xs text-muted-foreground">
                            {item.broker_type} · {item.currency} ·{" "}
                            {sourceFormatText(item.source_format, item.summary)}
                          </p>
                        </TableCell>
                        <TableCell>
                          {item.period_start ?? "—"} – {item.period_end ?? "—"}
                        </TableCell>
                        <TableCell>
                          {item.snapshot_count} 快照 · {item.trade_count} 成交 ·{" "}
                          {item.cash_flow_count} 资金流 ·{" "}
                          {item.corporate_action_count ?? 0} 公司行动
                        </TableCell>
                        <TableCell>
                          <StatusPill tone={importTone(item.status)}>
                            {importStatusText(item.status)}
                          </StatusPill>
                        </TableCell>
                        <TableCell className="text-right">
                          <Button
                            disabled={isSubmitting}
                            onClick={() => void handleOpenDetail(item)}
                            size="sm"
                            variant="outline"
                          >
                            查看证据
                          </Button>
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </div>
            </div>
          )}</PagedItems>
        ) : null}
      </ContentLayout>

      <Dialog open={detailOpen} onOpenChange={setDetailOpen}>
        <DialogContent size="detail">
          {selectedDetail ? (
            <div className="flex flex-col gap-6">
              <DialogHeader>
                <DialogTitle>券商账单导入证据</DialogTitle>
                <DialogDescription>
                  {selectedDetail.source_file_name} ·{" "}
                  {sourceFormatText(
                    selectedDetail.source_format,
                    selectedDetail.summary,
                  )}{" "}
                  ·{" "}
                  {selectedDetail.period_start ?? "—"} –{" "}
                  {selectedDetail.period_end ?? "—"} · 创建于{" "}
                  {formatDateTime(selectedDetail.created_at)}
                </DialogDescription>
              </DialogHeader>
              <div className="grid gap-3 sm:grid-cols-5">
                <EvidenceMetric
                  label="日终快照"
                  value={String(selectedDetail.snapshot_count)}
                />
                <EvidenceMetric
                  label="券商成交"
                  value={String(selectedDetail.trade_count)}
                />
                <EvidenceMetric
                  label="外部资金流"
                  value={String(selectedDetail.cash_flow_count)}
                />
                <EvidenceMetric
                  label="公司行动"
                  value={String(selectedDetail.corporate_action_count ?? 0)}
                />
                <EvidenceMetric
                  label="当前状态"
                  value={importStatusText(selectedDetail.status)}
                />
              </div>
              {selectedDetail.findings.length > 0 ? (
                <Alert
                  variant={
                    selectedDetail.findings.some(
                      (finding) => finding.severity === "blocking",
                    )
                      ? "destructive"
                      : "default"
                  }
                >
                  <AlertTitle>
                    {selectedDetail.findings.length} 个校验发现
                  </AlertTitle>
                  <AlertDescription>
                    <ul className="flex list-disc flex-col gap-1 pl-4">
                      {selectedDetail.findings.slice(0, 20).map((finding, index) => (
                        <li key={`${finding.code}-${finding.row_number}-${index}`}>
                          {finding.row_number ? `第 ${finding.row_number} 行：` : ""}
                          {finding.message}
                        </li>
                      ))}
                    </ul>
                  </AlertDescription>
                </Alert>
              ) : (
                <Alert>
                  <FileCheck2 />
                  <AlertTitle>
                    {selectedDetail.snapshot_count === 0 &&
                    (selectedDetail.corporate_action_count ?? 0) > 0
                      ? "公司行动结算校验通过"
                      : "逐日守恒校验通过"}
                  </AlertTitle>
                  <AlertDescription>
                    {selectedDetail.snapshot_count === 0 &&
                    (selectedDetail.corporate_action_count ?? 0) > 0
                      ? corporateActionValidationText(
                          selectedDetail.source_format,
                        )
                      : "证券身份、币种、日终现金与持仓均可解释；仍需人工核对原始券商报表。"}
                  </AlertDescription>
                </Alert>
              )}
              <Table containerClassName="rounded-lg border" scrollLabel="券商流水明细滚动区">
                  <TableColumns columns={["行", "日期", "类型", "标准化事实", "校验"]} />
                  <TableBody>
                    {selectedDetail.entries.slice(0, 200).map((entry) => (
                      <TableRow key={entry.id}>
                        <TableCell>{entry.row_number}</TableCell>
                        <TableCell>{entry.record_date}</TableCell>
                        <TableCell>{recordTypeText(entry.record_type)}</TableCell>
                        <TableCell>{entrySubject(entry, stockLabel)}</TableCell>
                        <TableCell>
                          <StatusPill
                            tone={entry.findings.length > 0 ? "failed" : "ok"}
                          >
                            {entry.findings.length > 0 ? "需修复" : "通过"}
                          </StatusPill>
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              {selectedDetail.entries.length > 200 ? (
                <p className="text-sm text-muted-foreground">
                  预览仅展示前 200 行；完整记录已按源行哈希持久化。
                </p>
              ) : null}
              {selectedDetail.status === "review" ||
              selectedDetail.status === "blocked" ? (
                <Field>
                  <FieldLabel htmlFor="statement-decision-reason">
                    审查理由
                  </FieldLabel>
                  <Textarea
                    id="statement-decision-reason"
                    maxLength={2000}
                    onChange={(event) => setReason(event.target.value)}
                    placeholder="说明如何与券商原始报表核对，以及为何应用或驳回。"
                    value={reason}
                  />
                  <FieldDescription>至少 10 个字，并永久写入审计。</FieldDescription>
                </Field>
              ) : null}
              {selectedDetail.decision_reason ? (
                <Alert>
                  <AlertTitle>已记录的审查结论</AlertTitle>
                  <AlertDescription>{selectedDetail.decision_reason}</AlertDescription>
                </Alert>
              ) : null}
              <DialogFooter>
                <Button
                  disabled={isSubmitting}
                  onClick={() => setDetailOpen(false)}
                  type="button"
                  variant="outline"
                >
                  关闭
                </Button>
                {selectedDetail.status === "review" ||
                selectedDetail.status === "blocked" ? (
                  <Button
                    disabled={isSubmitting}
                    onClick={() => void handleDecision("reject")}
                    type="button"
                    variant="outline"
                  >
                    驳回导入
                  </Button>
                ) : null}
                {selectedDetail.status === "review" ? (
                  <Button
                    disabled={isSubmitting}
                    onClick={() => void handleDecision("apply")}
                    type="button"
                  >
                    应用到历史账本
                  </Button>
                ) : null}
              </DialogFooter>
            </div>
          ) : (
            <LoadingState>正在加载账单证据...</LoadingState>
          )}
        </DialogContent>
      </Dialog>
    </>
  );
}

function EvidenceMetric({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-lg border bg-muted/20 p-3">
      <p className="text-xs text-muted-foreground">{label}</p>
      <p className="mt-1 text-sm font-semibold text-foreground">{value}</p>
    </div>
  );
}
