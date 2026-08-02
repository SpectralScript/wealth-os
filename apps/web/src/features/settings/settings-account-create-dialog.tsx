"use client";

import { Plus } from "lucide-react";
import { FormEvent, useMemo, useState } from "react";

import { Alert, AlertDescription } from "@/components/ui/alert";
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
import { createPortfolioAccount } from "@/lib/api/portfolio";
import type { SettingsAccountRead } from "@/types/settings";

type SettingsAccountCreateDialogProps = {
  accessToken: string;
  accounts: SettingsAccountRead[];
  canManage: boolean;
  onCreated: () => Promise<void> | void;
};

type SupportedCurrency = "CNY" | "HKD" | "USD";

export function SettingsAccountCreateDialog({
  accessToken,
  accounts,
  canManage,
  onCreated,
}: SettingsAccountCreateDialogProps) {
  const { notify } = useNotifications();
  const portfolios = useMemo(
    () =>
      Array.from(
        new Map(
          accounts.map((account) => [
            account.portfolio_id,
            { id: account.portfolio_id, name: account.portfolio_name },
          ]),
        ).values(),
      ),
    [accounts],
  );
  const [open, setOpen] = useState(false);
  const [portfolioId, setPortfolioId] = useState(portfolios[0]?.id ?? "");
  const [name, setName] = useState("美元模拟账户");
  const [currency, setCurrency] = useState<SupportedCurrency>("USD");
  const [initialCash, setInitialCash] = useState("0");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const numericCash = Number(initialCash);
    if (!portfolioId || !name.trim()) {
      setError("请选择组合并填写账户名称。");
      return;
    }
    if (!Number.isFinite(numericCash) || numericCash < 0) {
      setError("初始资金必须是大于或等于 0 的数字。");
      return;
    }

    setSubmitting(true);
    setError(null);
    try {
      await createPortfolioAccount(accessToken, portfolioId, {
        name: name.trim(),
        currency,
        initial_cash: initialCash,
      });
      await onCreated();
      setOpen(false);
      notify({
        message: `${currency} 模拟账户已建立，初始资金已记入现金流水。`,
        variant: "success",
      });
    } catch (caughtError: unknown) {
      setError(
        caughtError instanceof Error
          ? caughtError.message
          : "账本账户创建失败，请检查生产版 FX 标准数据后重试。",
      );
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button disabled={!canManage || portfolios.length === 0} size="sm">
          <Plus data-icon="inline-start" />
          新增币种账户
        </Button>
      </DialogTrigger>
      <DialogContent>
        <form className="flex flex-col gap-6" onSubmit={handleSubmit}>
          <DialogHeader>
            <DialogTitle>新增模拟账本账户</DialogTitle>
            <DialogDescription>
              为既有组合建立独立币种子账户。外币账户要求生产版 FX 标准数据至少覆盖两个不同
              日期，初始资金会作为当日外部现金流入账。
            </DialogDescription>
          </DialogHeader>

          {error ? (
            <Alert variant="destructive">
              <AlertDescription>{error}</AlertDescription>
            </Alert>
          ) : null}

          <FieldGroup>
            <Field>
              <FieldLabel htmlFor="account-create-portfolio">所属组合</FieldLabel>
              <Select onValueChange={setPortfolioId} value={portfolioId}>
                <SelectTrigger id="account-create-portfolio">
                  <SelectValue placeholder="选择投资组合" />
                </SelectTrigger>
                <SelectContent>
                  <SelectGroup>
                    {portfolios.map((portfolio) => (
                      <SelectItem key={portfolio.id} value={portfolio.id}>
                        {portfolio.name}
                      </SelectItem>
                    ))}
                  </SelectGroup>
                </SelectContent>
              </Select>
            </Field>
            <Field>
              <FieldLabel htmlFor="account-create-name">账户名称</FieldLabel>
              <Input
                autoComplete="off"
                id="account-create-name"
                maxLength={120}
                onChange={(event) => setName(event.target.value)}
                value={name}
              />
            </Field>
            <Field>
              <FieldLabel htmlFor="account-create-currency">账户币种</FieldLabel>
              <Select
                onValueChange={(value) => setCurrency(value as SupportedCurrency)}
                value={currency}
              >
                <SelectTrigger id="account-create-currency">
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
              <FieldLabel htmlFor="account-create-cash">初始资金</FieldLabel>
              <Input
                id="account-create-cash"
                inputMode="decimal"
                min="0"
                onChange={(event) => setInitialCash(event.target.value)}
                step="0.01"
                type="number"
                value={initialCash}
              />
              <FieldDescription>
                金额使用所选账户币种；后续收益与组合权益统一换算到组合本位币。
              </FieldDescription>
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
              {submitting ? "正在创建..." : "确认创建账户"}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
