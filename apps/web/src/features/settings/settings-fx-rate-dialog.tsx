"use client";

import { Plus } from "lucide-react";
import { FormEvent, useState } from "react";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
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
import { createFxRate } from "@/lib/api/market-data";

type SettingsFxRateDialogProps = {
  accessToken: string;
  canManage: boolean;
  onCreated: () => Promise<void> | void;
};

type SupportedCurrency = "CNY" | "HKD" | "USD";

function localDateValue() {
  const date = new Date();
  const year = date.getFullYear();
  const month = String(date.getMonth() + 1).padStart(2, "0");
  const day = String(date.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

export function SettingsFxRateDialog({
  accessToken,
  canManage,
  onCreated,
}: SettingsFxRateDialogProps) {
  const { notify } = useNotifications();
  const [open, setOpen] = useState(false);
  const [baseCurrency, setBaseCurrency] = useState<SupportedCurrency>("USD");
  const [quoteCurrency, setQuoteCurrency] = useState<SupportedCurrency>("CNY");
  const [rateDate, setRateDate] = useState(localDateValue);
  const [rate, setRate] = useState("");
  const [sourceReference, setSourceReference] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const numericRate = Number(rate);
    if (baseCurrency === quoteCurrency) {
      setError("基础币种与计价币种不能相同。");
      return;
    }
    if (!rateDate || !Number.isFinite(numericRate) || numericRate <= 0) {
      setError("请填写有效的汇率日期和正数汇率。");
      return;
    }
    if (!sourceReference.trim()) {
      setError("人工汇率必须填写可核验的来源说明。");
      return;
    }

    setSubmitting(true);
    setError(null);
    try {
      await createFxRate(accessToken, {
        provider_code: "manual_fx",
        base_currency: baseCurrency,
        quote_currency: quoteCurrency,
        rate_date: rateDate,
        rate,
        known_at: new Date().toISOString(),
        source_reference: sourceReference.trim(),
      });
      await onCreated();
      setOpen(false);
      setRate("");
      notify({
        message: `${baseCurrency}/${quoteCurrency} 的 ${rateDate} 正式汇率已保存。`,
        variant: "success",
      });
    } catch (caughtError: unknown) {
      setError(
        caughtError instanceof Error
          ? caughtError.message
          : "FX 汇率保存失败，请核对日期、来源和权限。",
      );
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button disabled={!canManage} size="sm">
          <Plus data-icon="inline-start" />
          录入正式汇率
        </Button>
      </DialogTrigger>
      <DialogContent>
        <form className="flex flex-col gap-6" onSubmit={handleSubmit}>
          <DialogHeader>
            <DialogTitle>录入正式 FX 汇率</DialogTitle>
            <DialogDescription>
              汇率含义为“1 单位基础币种可兑换多少计价币种”。系统保留来源、知识时间和内容哈希；
              修订值会追加新版本，不覆盖历史。
            </DialogDescription>
          </DialogHeader>

          {error ? (
            <Alert variant="destructive">
              <AlertDescription>{error}</AlertDescription>
            </Alert>
          ) : null}

          <FieldGroup>
            <div className="grid gap-4 sm:grid-cols-2">
              <Field>
                <FieldLabel htmlFor="fx-rate-base-currency">基础币种</FieldLabel>
                <Select
                  onValueChange={(value) => setBaseCurrency(value as SupportedCurrency)}
                  value={baseCurrency}
                >
                  <SelectTrigger id="fx-rate-base-currency">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectGroup>
                      <SelectItem value="CNY">CNY · 人民币</SelectItem>
                      <SelectItem value="HKD">HKD · 港元</SelectItem>
                      <SelectItem value="USD">USD · 美元</SelectItem>
                    </SelectGroup>
                  </SelectContent>
                </Select>
              </Field>
              <Field>
                <FieldLabel htmlFor="fx-rate-quote-currency">计价币种</FieldLabel>
                <Select
                  onValueChange={(value) => setQuoteCurrency(value as SupportedCurrency)}
                  value={quoteCurrency}
                >
                  <SelectTrigger id="fx-rate-quote-currency">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectGroup>
                      <SelectItem value="CNY">CNY · 人民币</SelectItem>
                      <SelectItem value="HKD">HKD · 港元</SelectItem>
                      <SelectItem value="USD">USD · 美元</SelectItem>
                    </SelectGroup>
                  </SelectContent>
                </Select>
              </Field>
            </div>
            <Field>
              <FieldLabel htmlFor="fx-rate-date">汇率日期</FieldLabel>
              <DatePicker
                aria-label="选择 FX 汇率日期"
                id="fx-rate-date"
                onChange={setRateDate}
                value={rateDate}
              />
            </Field>
            <Field>
              <FieldLabel htmlFor="fx-rate-value">汇率</FieldLabel>
              <Input
                id="fx-rate-value"
                inputMode="decimal"
                min="0.0000000001"
                onChange={(event) => setRate(event.target.value)}
                step="0.0000000001"
                type="number"
                value={rate}
              />
              <FieldDescription>
                日终估值需要同一币种对至少两个不同日期的可用记录；最新记录不可超过 7 天。
              </FieldDescription>
            </Field>
            <Field>
              <FieldLabel htmlFor="fx-rate-source">来源说明</FieldLabel>
              <Input
                autoComplete="off"
                id="fx-rate-source"
                maxLength={500}
                onChange={(event) => setSourceReference(event.target.value)}
                placeholder="例如：中国外汇交易中心 2026-07-19 公布价"
                value={sourceReference}
              />
            </Field>
          </FieldGroup>

          <DialogFooter>
            <Button
              disabled={submitting}
              onClick={() => setOpen(false)}
              type="button"
              variant="outline"
            >
              取消
            </Button>
            <Button disabled={submitting} type="submit">
              {submitting ? "正在保存..." : "保存不可变版本"}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
