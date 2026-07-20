"use client";

import { FormEvent, useMemo, useState } from "react";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { DatePicker } from "@/components/ui/date-picker";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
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
import {
  createTerminalCashSettlement,
  processCorporateActions,
} from "@/lib/api/corporate-actions";
import { todayChinaIsoDate } from "@/lib/time";
import type { CorporateActionTerminalSettlementCreate } from "@/types/corporate-action";
import type { TradingOverviewRead } from "@/types/trading";

type TerminalCashSettlementDialogProps = {
  accessToken: string;
  onUpdated?: () => Promise<void>;
  overview: TradingOverviewRead;
};

type EligibleInstrument = {
  currency: string;
  instrumentId: string;
  market: string;
  name: string;
  symbol: string;
};

function chinaDateTimeLocalNow() {
  const parts = new Intl.DateTimeFormat("zh-CN", {
    timeZone: "Asia/Shanghai",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
  }).formatToParts(new Date());
  const values = Object.fromEntries(parts.map((part) => [part.type, part.value]));
  return `${values.year}-${values.month}-${values.day}T${values.hour}:${values.minute}`;
}

function chinaIsoDateTime(value: string) {
  return `${value.length === 16 ? `${value}:00` : value}+08:00`;
}

function validateForm(
  form: CorporateActionTerminalSettlementCreate,
  sourcePublishedAtLocal: string,
) {
  const gross = Number(form.gross_cash_per_share);
  const net = Number(form.net_cash_per_share);
  if (
    !form.market ||
    !form.symbol ||
    !form.record_date ||
    !form.effective_date ||
    !form.settlement_date
  ) {
    return "请选择证券并填写三个关键日期。";
  }
  if (!Number.isFinite(gross) || gross <= 0) {
    return "税前每股现金必须大于 0。";
  }
  if (!Number.isFinite(net) || net < 0 || net > gross) {
    return "税后每股现金必须介于 0 和税前金额之间。";
  }
  if (
    form.record_date > form.effective_date ||
    form.effective_date > form.settlement_date
  ) {
    return "必须满足登记日不晚于生效日，且生效日不晚于结算日。";
  }
  if (
    !form.source_authority.trim() ||
    !form.source_document_id.trim() ||
    !form.source_reference.trim() ||
    !sourcePublishedAtLocal
  ) {
    return "请完整填写权威机构、文件编号、HTTPS 原文和公告发布时间。";
  }
  if (!form.source_reference.trim().startsWith("https://")) {
    return "权威原文必须使用 HTTPS 地址。";
  }
  if (!form.confirm_authoritative_terms) {
    return "请确认已逐项核对权威文件中的现金条款和关键日期。";
  }
  return null;
}

export function TerminalCashSettlementDialog({
  accessToken,
  onUpdated,
  overview,
}: TerminalCashSettlementDialogProps) {
  const { notify } = useNotifications();
  const today = todayChinaIsoDate();
  const eligibleInstruments = useMemo(() => {
    const accountById = new Map(
      overview.accounts.map((account) => [account.id, account]),
    );
    const unique = new Map<string, EligibleInstrument>();
    for (const position of overview.positions) {
      if (Number(position.quantity) <= 0 || !position.instrument_id) {
        continue;
      }
      const account = accountById.get(position.account_id);
      if (!account || unique.has(position.instrument_id)) {
        continue;
      }
      unique.set(position.instrument_id, {
        currency: account.currency,
        instrumentId: position.instrument_id,
        market: position.market,
        name: `${position.symbol} · ${position.market}`,
        symbol: position.symbol,
      });
    }
    return Array.from(unique.values());
  }, [overview.accounts, overview.positions]);
  const initialInstrument = eligibleInstruments[0];
  const [open, setOpen] = useState(false);
  const [selectedInstrumentId, setSelectedInstrumentId] = useState(
    initialInstrument?.instrumentId ?? "",
  );
  const [actionReason, setActionReason] =
    useState<CorporateActionTerminalSettlementCreate["action_reason"]>(
      "cash_merger",
    );
  const [recordDate, setRecordDate] = useState(today);
  const [effectiveDate, setEffectiveDate] = useState(today);
  const [settlementDate, setSettlementDate] = useState(today);
  const [grossCash, setGrossCash] = useState("");
  const [netCash, setNetCash] = useState("");
  const [sourceAuthority, setSourceAuthority] = useState("");
  const [sourceDocumentId, setSourceDocumentId] = useState("");
  const [sourceReference, setSourceReference] = useState("");
  const [sourcePublishedAtLocal, setSourcePublishedAtLocal] = useState(
    chinaDateTimeLocalNow(),
  );
  const [confirmed, setConfirmed] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const selectedInstrument =
    eligibleInstruments.find(
      (instrument) => instrument.instrumentId === selectedInstrumentId,
    ) ?? eligibleInstruments[0];

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedInstrument) {
      notify({ message: "当前没有可登记终止结算的持仓证券。", variant: "error" });
      return;
    }
    const payload: CorporateActionTerminalSettlementCreate = {
      market: selectedInstrument.market,
      symbol: selectedInstrument.symbol,
      action_reason: actionReason,
      record_date: recordDate,
      effective_date: effectiveDate,
      settlement_date: settlementDate,
      currency: selectedInstrument.currency,
      gross_cash_per_share: grossCash.trim(),
      net_cash_per_share: netCash.trim(),
      source_authority: sourceAuthority.trim(),
      source_document_id: sourceDocumentId.trim(),
      source_reference: sourceReference.trim(),
      source_published_at: chinaIsoDateTime(sourcePublishedAtLocal),
      confirm_authoritative_terms: confirmed as true,
    };
    const validationError = validateForm(payload, sourcePublishedAtLocal);
    if (validationError) {
      notify({ message: validationError, variant: "error" });
      return;
    }
    setSubmitting(true);
    try {
      await createTerminalCashSettlement(accessToken, payload);
      const portfolioId = overview.context.portfolio_id;
      if (portfolioId && effectiveDate <= today) {
        try {
          await processCorporateActions(accessToken, portfolioId, today);
          notify({
            message:
              "权威终止条款已登记并触发当前组合处理；模拟账户满足守恒条件后入账，券商账户等待原始账单。",
            variant: "success",
          });
        } catch (error: unknown) {
          notify({
            message:
              error instanceof Error
                ? `权威条款已登记，但组合处理未完成：${error.message}`
                : "权威条款已登记，但组合处理未完成，请检查数据质量待办。",
            variant: "info",
          });
        }
      } else {
        notify({
          message: "权威终止条款已登记；系统会在生效日按日处理。",
          variant: "success",
        });
      }
      setOpen(false);
      await onUpdated?.();
    } catch (error: unknown) {
      notify({
        message:
          error instanceof Error ? error.message : "终止结算条款登记失败。",
        variant: "error",
      });
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button
          disabled={eligibleInstruments.length === 0}
          size="sm"
          variant="outline"
        >
          登记终止结算
        </Button>
      </DialogTrigger>
      <DialogContent className="max-h-[88vh] overflow-y-auto sm:max-w-2xl">
        <form onSubmit={handleSubmit}>
          <DialogHeader>
            <DialogTitle>登记证券终止现金结算</DialogTitle>
            <DialogDescription>
              仅用于现金并购、强制赎回或退市现金结算。系统不会猜测价格；必须逐项录入权威文件中的现金条款和关键日期。
            </DialogDescription>
          </DialogHeader>
          <Alert className="my-5">
            <AlertTitle>这是不可逆的证券处置事实</AlertTitle>
            <AlertDescription>
              模拟账户会在结算日注销登记日全部股份并确认现金；若持仓、批次或预留数量已变化，系统会停止处理并转为人工核对。
            </AlertDescription>
          </Alert>
          <FieldGroup>
            <div className="grid gap-4 sm:grid-cols-2">
              <Field>
                <FieldLabel htmlFor="terminal-settlement-instrument">证券</FieldLabel>
                <Select
                  onValueChange={setSelectedInstrumentId}
                  value={selectedInstrument?.instrumentId ?? ""}
                >
                  <SelectTrigger id="terminal-settlement-instrument">
                    <SelectValue placeholder="选择当前持仓证券" />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectGroup>
                      {eligibleInstruments.map((instrument) => (
                        <SelectItem
                          key={instrument.instrumentId}
                          value={instrument.instrumentId}
                        >
                          {instrument.name}
                        </SelectItem>
                      ))}
                    </SelectGroup>
                  </SelectContent>
                </Select>
                <FieldDescription>
                  结算币种跟随所选持仓账户，不允许在此手工改写。
                </FieldDescription>
              </Field>
              <Field>
                <FieldLabel htmlFor="terminal-settlement-reason">终止原因</FieldLabel>
                <Select
                  onValueChange={(value) =>
                    setActionReason(
                      value as CorporateActionTerminalSettlementCreate["action_reason"],
                    )
                  }
                  value={actionReason}
                >
                  <SelectTrigger id="terminal-settlement-reason">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectGroup>
                      <SelectItem value="cash_merger">现金并购</SelectItem>
                      <SelectItem value="compulsory_redemption">强制赎回</SelectItem>
                      <SelectItem value="delisting_cash_settlement">
                        退市现金结算
                      </SelectItem>
                    </SelectGroup>
                  </SelectContent>
                </Select>
              </Field>
            </div>
            <div className="grid gap-4 sm:grid-cols-3">
              <Field>
                <FieldLabel htmlFor="terminal-settlement-record-date">
                  登记日
                </FieldLabel>
                <DatePicker
                  aria-label="选择终止结算登记日"
                  id="terminal-settlement-record-date"
                  onChange={setRecordDate}
                  value={recordDate}
                />
              </Field>
              <Field>
                <FieldLabel htmlFor="terminal-settlement-effective-date">
                  权益终止生效日
                </FieldLabel>
                <DatePicker
                  aria-label="选择权益终止生效日"
                  id="terminal-settlement-effective-date"
                  onChange={setEffectiveDate}
                  value={effectiveDate}
                />
              </Field>
              <Field>
                <FieldLabel htmlFor="terminal-settlement-date">现金结算日</FieldLabel>
                <DatePicker
                  aria-label="选择终止现金结算日"
                  id="terminal-settlement-date"
                  onChange={setSettlementDate}
                  value={settlementDate}
                />
              </Field>
            </div>
            <div className="grid gap-4 sm:grid-cols-2">
              <Field>
                <FieldLabel htmlFor="terminal-settlement-gross-cash">
                  税前每股现金
                </FieldLabel>
                <Input
                  id="terminal-settlement-gross-cash"
                  inputMode="decimal"
                  min="0.00000001"
                  onChange={(event) => setGrossCash(event.target.value)}
                  step="0.00000001"
                  type="number"
                  value={grossCash}
                />
              </Field>
              <Field>
                <FieldLabel htmlFor="terminal-settlement-net-cash">
                  税后每股现金
                </FieldLabel>
                <Input
                  id="terminal-settlement-net-cash"
                  inputMode="decimal"
                  min="0"
                  onChange={(event) => setNetCash(event.target.value)}
                  step="0.00000001"
                  type="number"
                  value={netCash}
                />
              </Field>
            </div>
            <div className="grid gap-4 sm:grid-cols-2">
              <Field>
                <FieldLabel htmlFor="terminal-settlement-authority">
                  权威发布机构
                </FieldLabel>
                <Input
                  id="terminal-settlement-authority"
                  maxLength={160}
                  onChange={(event) => setSourceAuthority(event.target.value)}
                  placeholder="例如：上海证券交易所、SEC、上市公司"
                  value={sourceAuthority}
                />
              </Field>
              <Field>
                <FieldLabel htmlFor="terminal-settlement-document-id">
                  文件编号
                </FieldLabel>
                <Input
                  id="terminal-settlement-document-id"
                  maxLength={160}
                  onChange={(event) => setSourceDocumentId(event.target.value)}
                  placeholder="公告编号、8-K accession number 等"
                  value={sourceDocumentId}
                />
              </Field>
            </div>
            <Field>
              <FieldLabel htmlFor="terminal-settlement-source-reference">
                权威原文 HTTPS 地址
              </FieldLabel>
              <Input
                id="terminal-settlement-source-reference"
                maxLength={2000}
                onChange={(event) => setSourceReference(event.target.value)}
                placeholder="https://..."
                type="url"
                value={sourceReference}
              />
            </Field>
            <Field>
              <FieldLabel htmlFor="terminal-settlement-published-at">
                公告发布时间（北京时间）
              </FieldLabel>
              <Input
                id="terminal-settlement-published-at"
                onChange={(event) => setSourcePublishedAtLocal(event.target.value)}
                type="datetime-local"
                value={sourcePublishedAtLocal}
              />
              <FieldDescription>
                该时间用于 point-in-time 审计；系统实际已知时间以本次登记时间为准。
              </FieldDescription>
            </Field>
            <FieldLabel htmlFor="terminal-settlement-confirmation">
              <Field orientation="horizontal">
                <Checkbox
                  checked={confirmed}
                  id="terminal-settlement-confirmation"
                  onCheckedChange={(value) => setConfirmed(value === true)}
                />
                <span>
                  我已对照权威原文核验证券、登记日、生效日、结算日、税前及税后每股现金；该条款不是估算值或二手转述。
                </span>
              </Field>
            </FieldLabel>
          </FieldGroup>
          <DialogFooter className="mt-6">
            <Button
              disabled={submitting}
              onClick={() => setOpen(false)}
              type="button"
              variant="outline"
            >
              取消
            </Button>
            <Button disabled={submitting} type="submit">
              {submitting ? "正在登记..." : "登记并触发处理"}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
