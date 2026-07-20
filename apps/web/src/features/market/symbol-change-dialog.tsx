"use client";

import { FormEvent, useState } from "react";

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
import { createCorporateActionSymbolChange } from "@/lib/api/corporate-actions";
import { todayChinaIsoDate } from "@/lib/time";
import type {
  CorporateActionSymbolChangeCreate,
  InstrumentLifecycleEventApplicationRead,
} from "@/types/corporate-action";

type SymbolChangeDialogProps = {
  accessToken: string;
  currentSymbol: string;
  market: string;
  onCreated: (
    application: InstrumentLifecycleEventApplicationRead,
  ) => Promise<void> | void;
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
  const values = Object.fromEntries(
    parts.map((part) => [part.type, part.value]),
  );
  return `${values.year}-${values.month}-${values.day}T${values.hour}:${values.minute}`;
}

function chinaIsoDateTime(value: string) {
  return `${value.length === 16 ? `${value}:00` : value}+08:00`;
}

function validateForm(
  payload: CorporateActionSymbolChangeCreate,
  publishedAtLocal: string,
) {
  if (!payload.new_symbol.trim()) {
    return "请填写生效后的新证券代码。";
  }
  if (payload.new_symbol.trim().toUpperCase() === payload.current_symbol) {
    return "新证券代码不能与当前代码相同。";
  }
  if (!payload.effective_date) {
    return "请选择代码变更生效日。";
  }
  if (
    !payload.source_authority.trim() ||
    !payload.source_document_id.trim() ||
    !payload.source_reference.trim() ||
    !publishedAtLocal
  ) {
    return "请完整填写权威机构、文件编号、HTTPS 原文和公告发布时间。";
  }
  if (!payload.source_reference.trim().startsWith("https://")) {
    return "权威原文必须使用 HTTPS 地址。";
  }
  if (!payload.confirm_authoritative_terms) {
    return "请确认已逐项核对权威文件中的新旧代码和生效日。";
  }
  return null;
}

export function SymbolChangeDialog({
  accessToken,
  currentSymbol,
  market,
  onCreated,
}: SymbolChangeDialogProps) {
  const { notify } = useNotifications();
  const [open, setOpen] = useState(false);
  const [newSymbol, setNewSymbol] = useState("");
  const [effectiveDate, setEffectiveDate] = useState(todayChinaIsoDate());
  const [sourceAuthority, setSourceAuthority] = useState("");
  const [sourceDocumentId, setSourceDocumentId] = useState("");
  const [sourceReference, setSourceReference] = useState("");
  const [sourcePublishedAtLocal, setSourcePublishedAtLocal] = useState(
    chinaDateTimeLocalNow(),
  );
  const [confirmed, setConfirmed] = useState(false);
  const [submitting, setSubmitting] = useState(false);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const payload: CorporateActionSymbolChangeCreate = {
      market,
      current_symbol: currentSymbol,
      new_symbol: newSymbol.trim().toUpperCase(),
      effective_date: effectiveDate,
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
      const application = await createCorporateActionSymbolChange(
        accessToken,
        payload,
      );
      const message =
        application.status === "applied"
          ? "代码变更已应用；永久证券 ID 保持不变，当前持仓已同步。"
          : application.status === "blocked"
            ? `条款已登记，但身份切换被安全门阻断：${application.last_error ?? "请检查活动订单和质量问题。"}`
            : "权威代码变更已排程，系统将在生效日自动处理。";
      notify({
        message,
        variant:
          application.status === "blocked"
            ? "info"
            : "success",
      });
      setOpen(false);
      await onCreated(application);
    } catch (error: unknown) {
      notify({
        message:
          error instanceof Error ? error.message : "证券代码变更登记失败。",
        variant: "error",
      });
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button size="sm" variant="outline">
          登记代码变更
        </Button>
      </DialogTrigger>
      <DialogContent className="max-h-[88vh] overflow-y-auto sm:max-w-2xl">
        <form onSubmit={handleSubmit}>
          <DialogHeader>
            <DialogTitle>登记权威证券代码变更</DialogTitle>
            <DialogDescription>
              只录入交易所、监管机构或发行人的正式文件。系统保持永久证券 ID，并按生效日切换代码有效期。
            </DialogDescription>
          </DialogHeader>
          <Alert className="my-5">
            <AlertTitle>活动订单会阻断身份切换</AlertTitle>
            <AlertDescription>
              待提交、已提交、部分成交或撤单中的订单必须先由券商回报确认终态。系统不会改写历史订单和成交代码。
            </AlertDescription>
          </Alert>
          <FieldGroup>
            <div className="grid gap-4 sm:grid-cols-2">
              <Field data-disabled>
                <FieldLabel htmlFor="symbol-change-current-symbol">
                  当前代码
                </FieldLabel>
                <Input
                  disabled
                  id="symbol-change-current-symbol"
                  value={`${market} / ${currentSymbol}`}
                />
                <FieldDescription>
                  当前路由对应的永久证券身份，不允许手工替换。
                </FieldDescription>
              </Field>
              <Field>
                <FieldLabel htmlFor="symbol-change-new-symbol">
                  生效后新代码
                </FieldLabel>
                <Input
                  autoCapitalize="characters"
                  id="symbol-change-new-symbol"
                  maxLength={40}
                  onChange={(event) => setNewSymbol(event.target.value)}
                  placeholder="例如：600001.SH"
                  value={newSymbol}
                />
              </Field>
            </div>
            <Field>
              <FieldLabel htmlFor="symbol-change-effective-date">
                代码变更生效日
              </FieldLabel>
              <DatePicker
                aria-label="选择代码变更生效日"
                id="symbol-change-effective-date"
                onChange={setEffectiveDate}
                value={effectiveDate}
              />
            </Field>
            <div className="grid gap-4 sm:grid-cols-2">
              <Field>
                <FieldLabel htmlFor="symbol-change-authority">
                  权威发布机构
                </FieldLabel>
                <Input
                  id="symbol-change-authority"
                  maxLength={160}
                  onChange={(event) => setSourceAuthority(event.target.value)}
                  placeholder="例如：上海证券交易所、SEC、上市公司"
                  value={sourceAuthority}
                />
              </Field>
              <Field>
                <FieldLabel htmlFor="symbol-change-document-id">
                  文件编号
                </FieldLabel>
                <Input
                  id="symbol-change-document-id"
                  maxLength={160}
                  onChange={(event) => setSourceDocumentId(event.target.value)}
                  placeholder="公告编号、8-K accession number 等"
                  value={sourceDocumentId}
                />
              </Field>
            </div>
            <Field>
              <FieldLabel htmlFor="symbol-change-source-reference">
                权威原文 HTTPS 地址
              </FieldLabel>
              <Input
                id="symbol-change-source-reference"
                maxLength={2000}
                onChange={(event) => setSourceReference(event.target.value)}
                placeholder="https://..."
                type="url"
                value={sourceReference}
              />
            </Field>
            <Field>
              <FieldLabel htmlFor="symbol-change-published-at">
                公告发布时间（北京时间）
              </FieldLabel>
              <Input
                id="symbol-change-published-at"
                onChange={(event) =>
                  setSourcePublishedAtLocal(event.target.value)
                }
                type="datetime-local"
                value={sourcePublishedAtLocal}
              />
              <FieldDescription>
                用于 point-in-time 审计；不得晚于当前登记时间。
              </FieldDescription>
            </Field>
            <FieldLabel htmlFor="symbol-change-confirmation">
              <Field orientation="horizontal">
                <Checkbox
                  checked={confirmed}
                  id="symbol-change-confirmation"
                  onCheckedChange={(value) => setConfirmed(value === true)}
                />
                <span>
                  我已对照权威原文核对永久证券身份、新旧代码、生效日和文件编号；该信息不是新闻转述、截图或估算值。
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
              {submitting ? "正在登记..." : "登记权威事件"}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
