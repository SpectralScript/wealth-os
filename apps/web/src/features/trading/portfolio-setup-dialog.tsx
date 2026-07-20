"use client";

import { ArrowRight } from "lucide-react";
import { FormEvent, useState } from "react";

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
import { Field, FieldDescription, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { useNotifications } from "@/components/ui/notification";
import { createPortfolioSetup } from "@/lib/api/portfolio";
import { cn } from "@/lib/utils";

type PortfolioSetupDialogProps = {
  accessToken: string;
  compact?: boolean;
  onCreated: () => Promise<void> | void;
};

export function PortfolioSetupDialog({
  accessToken,
  compact = false,
  onCreated,
}: PortfolioSetupDialogProps) {
  const { notify } = useNotifications();
  const [isOpen, setIsOpen] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [portfolioName, setPortfolioName] = useState("我的投资组合");
  const [accountName, setAccountName] = useState("模拟现金账户");
  const [initialCash, setInitialCash] = useState("100000");

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const numericCash = Number(initialCash);
    if (!portfolioName.trim() || !accountName.trim()) {
      setError("请填写投资组合和模拟账户名称。");
      return;
    }
    if (!Number.isFinite(numericCash) || numericCash < 0) {
      setError("初始模拟资金必须是大于或等于 0 的数字。");
      return;
    }

    setIsSubmitting(true);
    setError(null);
    try {
      await createPortfolioSetup(accessToken, {
        name: portfolioName.trim(),
        description: "用于研究、模拟交易和复盘的默认组合。",
        account_name: accountName.trim(),
        base_currency: "CNY",
        initial_cash: initialCash,
      });
      await onCreated();
      setIsOpen(false);
      notify({ message: "模拟投资账本已建立，流程状态已刷新。", variant: "success" });
    } catch (caughtError: unknown) {
      setError(
        caughtError instanceof Error
          ? caughtError.message
          : "模拟投资账本创建失败。请稍后重试。",
      );
    } finally {
      setIsSubmitting(false);
    }
  }

  return (
    <Dialog onOpenChange={setIsOpen} open={isOpen}>
      <DialogTrigger asChild>
        <Button
          className={cn(compact ? "sm:min-w-36" : "self-start")}
          size={compact ? "sm" : "default"}
        >
          创建模拟账本
          <ArrowRight data-icon="inline-end" />
        </Button>
      </DialogTrigger>
      <DialogContent>
        <form className="flex flex-col gap-6" onSubmit={handleSubmit}>
          <DialogHeader>
            <DialogTitle>建立模拟投资账本</DialogTitle>
            <DialogDescription>
              创建组合、模拟现金账户和默认现金风控规则，用于研究、计划、风控和复盘。此操作不会连接券商，也不会开启实盘交易。
            </DialogDescription>
          </DialogHeader>

          {error ? (
            <Alert variant="destructive">
              <AlertDescription>{error}</AlertDescription>
            </Alert>
          ) : null}

          <FieldGroup>
            <Field>
              <FieldLabel htmlFor="portfolio-setup-name">投资组合名称</FieldLabel>
              <Input
                autoComplete="off"
                id="portfolio-setup-name"
                maxLength={120}
                onChange={(event) => setPortfolioName(event.target.value)}
                value={portfolioName}
              />
            </Field>
            <Field>
              <FieldLabel htmlFor="portfolio-setup-account-name">模拟账户名称</FieldLabel>
              <Input
                autoComplete="off"
                id="portfolio-setup-account-name"
                maxLength={120}
                onChange={(event) => setAccountName(event.target.value)}
                value={accountName}
              />
            </Field>
            <Field>
              <FieldLabel htmlFor="portfolio-setup-cash">初始模拟资金</FieldLabel>
              <Input
                id="portfolio-setup-cash"
                inputMode="decimal"
                min="0"
                onChange={(event) => setInitialCash(event.target.value)}
                step="0.01"
                type="number"
                value={initialCash}
              />
              <FieldDescription>币种固定为 CNY，仅用于模拟资产与风控计算。</FieldDescription>
            </Field>
          </FieldGroup>

          <DialogFooter>
            <Button
              disabled={isSubmitting}
              onClick={() => setIsOpen(false)}
              type="button"
              variant="outline"
            >
              取消
            </Button>
            <Button disabled={isSubmitting} type="submit">
              {isSubmitting ? "正在建立..." : "确认建立模拟账本"}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
