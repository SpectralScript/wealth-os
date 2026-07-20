"use client";

import { RefreshCw } from "lucide-react";
import { FormEvent, useState } from "react";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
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
import { useNotifications } from "@/components/ui/notification";
import { syncFxRates } from "@/lib/api/market-data";
import type { FxRateSyncRead } from "@/types/market-data";

type SettingsFxSyncDialogProps = {
  accessToken: string;
  canManage: boolean;
  onSynced: (result: FxRateSyncRead) => Promise<void> | void;
};

const OFFICIAL_PAIRS = ["USD/CNY", "USD/HKD", "HKD/CNY"];

function formatLocalDate(date: Date) {
  const year = date.getFullYear();
  const month = String(date.getMonth() + 1).padStart(2, "0");
  const day = String(date.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

function defaultDateRange() {
  const end = new Date();
  const start = new Date(end);
  start.setFullYear(start.getFullYear() - 2);
  return {
    start: formatLocalDate(start),
    end: formatLocalDate(end),
  };
}

export function SettingsFxSyncDialog({
  accessToken,
  canManage,
  onSynced,
}: SettingsFxSyncDialogProps) {
  const { notify } = useNotifications();
  const defaults = defaultDateRange();
  const [open, setOpen] = useState(false);
  const [start, setStart] = useState(defaults.start);
  const [end, setEnd] = useState(defaults.end);
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!start || !end || start > end) {
      setError("请选择有效的同步日期范围。");
      return;
    }
    if (end > formatLocalDate(new Date())) {
      setError("同步结束日期不能晚于今天。");
      return;
    }

    setSubmitting(true);
    setError(null);
    try {
      const result = await syncFxRates(accessToken, {
        start,
        end,
        pairs: OFFICIAL_PAIRS,
      });
      await onSynced(result);
      setOpen(false);
      notify({
        message:
          `官方 FX 同步完成：新增 ${result.records_inserted} 条，` +
          `复用 ${result.records_reused} 条。`,
        variant: "success",
      });
    } catch (caughtError: unknown) {
      setError(
        caughtError instanceof Error
          ? caughtError.message
          : "官方 FX 同步失败，请稍后重试或改用人工录入。",
      );
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button disabled={!canManage} size="sm" variant="outline">
          <RefreshCw data-icon="inline-start" />
          同步官方历史
        </Button>
      </DialogTrigger>
      <DialogContent>
        <form className="flex flex-col gap-6" onSubmit={handleSubmit}>
          <DialogHeader>
            <DialogTitle>同步 Federal Reserve H.10 汇率</DialogTitle>
            <DialogDescription>
              从 FRED 获取 Federal Reserve Board 官方日度参考汇率。相同官方值会幂等复用，
              官方修订会追加不可变版本；不会覆盖既有人工证据。
            </DialogDescription>
          </DialogHeader>

          {error ? (
            <Alert variant="destructive">
              <AlertDescription>{error}</AlertDescription>
            </Alert>
          ) : null}

          <FieldGroup>
            <Field>
              <div className="text-sm font-medium">同步币种对</div>
              <div className="flex flex-wrap gap-2">
                {OFFICIAL_PAIRS.map((pair) => (
                  <Badge key={pair} variant="secondary">
                    {pair}
                  </Badge>
                ))}
              </div>
              <FieldDescription>
                USD/CNY 与 USD/HKD 直接来自 H.10；HKD/CNY 由同日两条官方美元报价派生，并保存完整计算血缘。
              </FieldDescription>
            </Field>
            <div className="grid gap-4 sm:grid-cols-2">
              <Field>
                <FieldLabel htmlFor="fx-sync-start">开始日期</FieldLabel>
                <DatePicker
                  aria-label="选择官方 FX 同步开始日期"
                  disabled={submitting}
                  id="fx-sync-start"
                  onChange={setStart}
                  value={start}
                />
              </Field>
              <Field>
                <FieldLabel htmlFor="fx-sync-end">结束日期</FieldLabel>
                <DatePicker
                  aria-label="选择官方 FX 同步结束日期"
                  disabled={submitting}
                  id="fx-sync-end"
                  onChange={setEnd}
                  value={end}
                />
              </Field>
            </div>
            <Alert>
              <AlertDescription>
                H.10 通常在周一发布上一营业周数据。系统对该官方源允许最多 10 个自然日陈旧，
                人工汇率仍按 7 天规则校验。
              </AlertDescription>
            </Alert>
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
              {submitting ? "正在同步官方数据..." : "开始同步"}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
