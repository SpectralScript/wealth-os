"use client";

import { useContracts } from "../decisions/financing-contracts";
import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { InlineGroup } from "@/components/layout/inline-group";
import { DatePickerField } from "@/components/ui/date-picker-field";
import { InputField } from "@/components/ui/input-field";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
  DialogFooter,
  DialogTrigger,
} from "@/components/ui/dialog";
import { FieldGroup, Field, FieldLabel, FieldSet } from "@/components/ui/field";
import { SelectField } from "@/components/ui/select-field";
import { createRequestId } from "@/lib/api/core";
import {
  withdrawStatement,
  recordManualFacts,
  confirmStatement,
  type BatchDetail,
  type ManualFactBatch,
} from "@/lib/api/external-facts";
import { todayChinaIsoDate } from "@/lib/time";
import { money, planOpensAt, type Run } from "./model";

type Book = NonNullable<Run["actual"]>;
type Props = {
  book: Book;
  account: string;
  financing: boolean;
  latestClose?: string;
  due?: string;
  token: string;
  onConfirmed: (batch: BatchDetail) => void;
};
const actions = { deposit: "增加本金", withdrawal: "减少本金", limit: "调整融资上限", repay: "现金还本" };
type Action = keyof typeof actions;
const fixed = (v: number) => String(Number(v.toFixed(4)));

export function FundingDialog(props: Props) {
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  return (
    <Dialog
      open={open}
      onOpenChange={(next) => {
        if (!busy) setOpen(next);
      }}
    >
      <DialogTrigger asChild>
        <Button variant="outline">资金管理</Button>
      </DialogTrigger>
      <DialogContent size="form">
        <DialogHeader>
          <DialogTitle>资金管理</DialogTitle>
          <DialogDescription>
            {props.book.account} · 金额均为人民币元。{props.financing ? "只在资金或额度发生变化时更新。" : "记录实际出入金。"}
          </DialogDescription>
        </DialogHeader>
        <FundingForm
          {...props}
          busy={busy}
          setBusy={setBusy}
          onConfirmed={(batch) => {
            setOpen(false);
            props.onConfirmed(batch);
          }}
        />
      </DialogContent>
    </Dialog>
  );
}

function FundingForm({
  book: current,
  account,
  token,
  financing,
  latestClose,
  due,
  onConfirmed,
  busy,
  setBusy,
}: Props & { busy: boolean; setBusy: (busy: boolean) => void }) {
  const [book] = useState(current);
  const [action, choose] = useState<Action>("deposit");
  const [date, setDate] = useState(todayChinaIsoDate);
  const [amount, setAmount] = useState("");
  const [time, setTime] = useState("");
  const [reference, setReference] = useState("");
  const [cash, setCash] = useState<string>();
  const [limit, setLimit] = useState(String(book.financing_limit ?? ""));
  const [debtOverride, setDebt] = useState<string>();
  const [credit, setCredit] = useState<string>();
  const [key, setKey] = useState(createRequestId);
  const [review, setReview] = useState<BatchDetail>();
  const [ack, acknowledge] = useState(false);
  const repay = action === "repay";
  const cap = action === "limit";
  const contracts = useContracts(book.broker, 0, "", repay ? amount : "");
  const debt = debtOverride ?? fixed(Math.max(0, (book.debt ?? 0) - (repay ? Number(amount) : 0)));
  const historical = latestClose && date && date <= latestClose;
  const awaiting = due === todayChinaIsoDate() && Date.now() >= planOpensAt(due);
  const delta = cap ? 0 : Number(amount) * (action === "deposit" ? 1 : -1);
  const balance = fixed(book.balance + delta);
  const available = cash ?? fixed(book.cash + delta);
  const knownCredit = book.broker?.current ? (book.broker.credit ?? book.credit) : undefined;
  const headroom = Math.max(0, Number(limit) - Number(debt));
  const remaining = credit ?? fixed(knownCredit == null ? 0 : knownCredit + (repay ? Number(amount) : 0));
  const allowed = limit === "" ? Number(remaining) : Math.min(Number(remaining), headroom);
  const stale = current.posting !== book.posting || current.batch !== book.batch;
  const invalid = stale
    ? "账户记录已变化，请重新打开资金管理。"
    : repay && (!book.broker?.current || Number(amount) > Math.min(book.cash, book.debt ?? 0) || !Number(amount))
      ? "请先核对券商负债，还本金额须大于零且不超过可用现金和负债。"
    : !cap && (!date || date > todayChinaIsoDate())
      ? "请选择实际到账日期。"
      : !cap && (Number(balance) < 0 || Number(available) < 0 || Number(available) > Number(balance))
        ? "请核对出金金额和可用现金，余额不得为负。"
        : "";
  const needsCheck = financing && !book.broker?.current;
  const showDebt = repay || cap || needsCheck;
  const request = useMutation({
    mutationFn: async () => {
      if (review)
        return confirmStatement(token, review, {
          expected_version: review.review_version,
          reason: cap ? "已核对账户融资总上限和当前负债" : "已核对券商资金流水和实际余额",
          acknowledge_differences: ack,
        });
      const input: ManualFactBatch = {
        account_id: account,
        portfolio_id: book.portfolio,
        record_date: cap ? todayChinaIsoDate() : date,
        cash_balance: balance,
        available_cash: cap ? String(book.cash) : available,
        broker: {
          ...(!showDebt && book.broker?.contracts ? { contracts: book.broker.contracts, unpaid_interest: String(book.broker.unpaid_interest ?? 0) } : showDebt ? contracts.fields : {}),
          baseline: book.batch ?? null,
          debt: showDebt ? debt : String(book.debt ?? 0),
          credit: remaining,
          sellable: {},
          ...(repay ? { repaid: amount } : {}),
          ...(cap ? { financing_limit: limit } : {}),
        },
        entries:
          action === "limit" || action === "repay"
            ? []
            : [
                {
                  kind: "cash_flow",
                  cash_flow_type: action,
                  external_id: reference.trim(),
                  amount,
                  occurred_at: date + "T" + time + (time.length === 5 ? ":00" : "") + "+08:00",
                },
              ],
      };
      return recordManualFacts(token, input, key);
    },
    onSuccess: (batch) => {
      setKey(createRequestId());
      if (batch.status === "confirmed") onConfirmed(batch);
      else if (batch.status === "review") setReview(batch);
    },
    onSettled: () => setBusy(false),
  });
  const withdraw = useMutation({
    mutationFn: (batch: BatchDetail) => withdrawStatement(token, batch),
    onSuccess: () => {
      setReview(undefined);
      acknowledge(false);
      request.reset();
    },
    onSettled: () => setBusy(false),
  });
  function change(next: string) {
    choose(next as Action);
    setAmount("");
    setCash(undefined);
    setCredit(undefined);
    setDebt(undefined);
    request.reset();
  }
  return (
    <form
      className="grid gap-4"
      onSubmit={(e) => {
        e.preventDefault();
        if (!review && !busy && !invalid) {
          setBusy(true);
          request.mutate();
        }
      }}
    >
      {review ? (
        <div className="grid gap-2 text-sm tabular-nums">
          <strong>
            {actions[action]} · {cap ? limit : amount} 元
          </strong>
          {!cap ? (
            <p className="break-all">
              {date} {repay ? " · 请确认券商已扣款" : time + " · 流水编号 " + reference}
            </p>
          ) : null}
          {review.warning_count > 0 ? (
            <FieldGroup>
              {review.findings.map((f) => (
                <p key={f.message}>{f.message}</p>
              ))}
              <Field orientation="horizontal">
                <Checkbox id="fund-ack" checked={ack} onCheckedChange={(v) => acknowledge(v === true)} />
                <FieldLabel htmlFor="fund-ack">已核对差异和实际金额</FieldLabel>
              </Field>
            </FieldGroup>
          ) : null}
        </div>
      ) : (
        <FieldSet disabled={busy} className="gap-4">
          <SelectField
            id="fund-kind"
            label="资金操作"
            value={action}
            options={financing ? actions : { deposit: actions.deposit, withdrawal: actions.withdrawal }}
            onChange={change}
          />
          {cap ? (
            <FieldGroup>
              <InputField label="融资总上限（含已有负债）"
                id="fund-limit"
                type="number"
                min="0"
                step="0.0001"
                required
                value={limit}
                onChange={(e) => {
                  setLimit(e.target.value);
                }}
              />
              <InlineGroup align="stretch">
                {knownCredit != null ? (
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    onClick={() => setLimit(fixed(Number(debt) + knownCredit))}
                  >
                    按当前券商额度设置
                  </Button>
                ) : null}
              </InlineGroup>
              <p className="text-sm text-muted-foreground">
                按账户保存，直至下次修改。每笔借还款可随买卖成交录入。调低上限不会自动还款或卖出，策略仍受所选版本融资比例
                的限制。
              </p>
            </FieldGroup>
          ) : (
            <FieldGroup layout="pair">
              <InputField label={repay ? "已归还本金（元）" : action === "deposit" ? "入金金额" : "出金金额"}
                id="fund-amount"
                required
                type="number"
                min="0.0001"
                step="0.0001"
                value={amount}
                onChange={(e) => {
                  setAmount(e.target.value);
                }}
              />
              {!repay && <InputField label="券商流水编号"
                id="fund-reference"
                required
                maxLength={80}
                value={reference}
                onChange={(e) => setReference(e.target.value)}
              />}
              <DatePickerField label="到账日期" aria-label="到账日期" id="fund-day" value={date} maxDate={todayChinaIsoDate()} onChange={setDate} />
              {!repay && <InputField label="到账时间（北京时间）"
                id="fund-time"
                type="time"
                step="1"
                required
                value={time}
                onChange={(e) => setTime(e.target.value)}
              />}
              <InputField label={historical && !repay ? "当前可用现金" : "变动后可用现金"}
                id="fund-cash"
                required
                type="number"
                min="0"
                step="0.0001"
                value={available}
                onChange={(e) => setCash(e.target.value)}
              />
              <p className="self-end text-sm text-muted-foreground">
                {repay ? "只回填已归还的本金。请按还款后的券商账单核对负债和可融额度。" : "只记录实际出入金。可用现金已试算，如有冻结请修改。"}
              </p>
            </FieldGroup>
          )}
          {showDebt ? (
            <FieldGroup layout="pair">
              <InputField label="当前融资总负债"
                id="fund-debt"
                required
                type="number"
                min="0"
                step="0.0001"
                value={debt}
                onChange={(e) => {
                  setDebt(e.target.value);
                }}
              />
              <InputField label="券商剩余可融金额"
                id="fund-credit"
                required
                type="number"
                min="0"
                step="0.0001"
                value={remaining}
                onChange={(e) => setCredit(e.target.value)}
              />
              <p className="text-sm text-muted-foreground sm:col-span-2">
                {knownCredit == null
                  ? "首次请按券商填写剩余额度，未确认时保持为 0。"
                  : "按已确认额度和本次还本试算，可按券商实际值修改。"}
              </p>
            </FieldGroup>
          ) : null}
          {showDebt ? contracts.editor : null}
        </FieldSet>
      )}
      {review && showDebt ? contracts.summary : null}
      <Card variant="inset">
        <CardContent className="grid gap-2 text-sm tabular-nums">
          {cap ? (
            <p>
              账户上限　{book.financing_limit == null ? "未设置" : money(book.financing_limit) + " 元"} →{" "}
              {money(Number(limit))} 元
            </p>
          ) : repay ? <p>归还本金 {money(Number(amount))} 元，不改变净入金。</p> : (
            <p>
              期初后净入金　{money(book.net_flow ?? 0)} → {money((book.net_flow ?? 0) + delta)} 元
            </p>
          )}
          <p>
            现金余额　{money(book.balance)} → {money(Number(balance))}
          </p>
          {!cap ? (
            <p>
              可用现金　{money(book.cash)} → {money(Number(available))}
            </p>
          ) : null}
          {!cap && !repay && (
            <p className="text-muted-foreground">
              {historical
                ? "确认后从到账日起重算后续信号和收益，保留实际成交。请填写当前券商余额。"
                : awaiting
                  ? "确认后更新账户余额，已发出的开盘计划保留，收盘后按新余额计算。"
                  : "确认后按最新可用资金核算计划。"}
              出入金不计入盈亏，也不代替成交回报。
            </p>
          )}
          {showDebt ? (
            <p>
              融资负债 {debt} 元 · 券商剩余 {remaining} 元
            </p>
          ) : null}
          {cap ? (
            <p className="font-medium">扣除负债后最多新增 {money(allowed)} 元，另受策略融资比例限制。</p>
          ) : null}
        </CardContent>
      </Card>
      {invalid ? (
        <p role="alert" className="text-sm text-destructive">
          {invalid}
        </p>
      ) : null}
      {withdraw.isError && <ApiErrorAlert error={withdraw.error} />}
      {request.isError ? <ApiErrorAlert error={request.error} /> : null}
      {request.data && !["review", "confirmed"].includes(request.data.status) ? (
        <Alert variant="destructive">
          <AlertTitle>请核对资金记录</AlertTitle>
          <AlertDescription>
            {request.data.findings.map((f) => f.message).join(" ") || "请核对历史流水。"}
          </AlertDescription>
        </Alert>
      ) : null}
      <DialogFooter>
        {review ? (
          <>
            <Button
              type="button"
              variant="outline"
              disabled={busy}
              key="edit-funding"
              onClick={(e) => {
                e.preventDefault();
                setBusy(true);
                withdraw.mutate(review);
              }}
            >
              撤回并修改
            </Button>
            <Button
              type="button"
              disabled={busy || !!invalid || (review.warning_count > 0 && !ack)}
              onClick={() => {
                setBusy(true);
                request.mutate();
              }}
            >
              确认入账并同步
            </Button>
          </>
        ) : (
          <Button key="review-funding" disabled={busy || !!invalid} type="submit">
            核对资金变动
          </Button>
        )}
      </DialogFooter>
    </form>
  );
}
