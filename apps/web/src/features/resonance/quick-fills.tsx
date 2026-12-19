"use client";

import { CommissionPreset, hasCreditAccount, useCommissionPreset } from "../decisions/commission-preset";

import { cashBreakdown, SettlementFields, useSettlement, decimal, units, tradeEffect } from "../decisions/settlement";
import { TradeFees, tradeFees, type FeeDraft } from "../decisions/trade-fees";
import { useContracts } from "../decisions/financing-contracts";
import { instrumentLink } from "@/features/market/instrument-link";
import { ContentLayout } from "@/components/ui/content-layout";
import { financingTotals, tradePrincipal, TradeFunding } from "../decisions/trade-funding";
import { useMutation } from "@tanstack/react-query";
import { useRef, useState } from "react";

import { ValueTrack } from "@/components/visualization/value-track";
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
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { Field, FieldGroup, FieldLabel, FieldSet } from "@/components/ui/field";
import { createRequestId } from "@/lib/api/core";
import {
  confirmStatement,
  withdrawStatement,
  recordManualFacts,
  type BatchDetail,
  type ManualFactBatch,
} from "@/lib/api/external-facts";
import { todayChinaIsoDate } from "@/lib/time";

import { executionSignals, matchedQuantity, orderKey, fillAction, money, type Run, type Signal } from "./model";

type Book = NonNullable<Run["actual"]>;
type Props = {
  feeAccount?: "ordinary" | "credit";
  book: Book;
  account: string;
  token: string;
  plans: Signal[];
  latestClose?: string;
  financing: boolean;
  cashOnly?: boolean;
  label: string;
  primary?: boolean;
  onConfirmed: (value: BatchDetail) => void;
};
export function filledQuantity(signal: Signal, book: Book) {
  const trades =
    book.trades_by_day?.[signal.due] ?? ((book.trade_day ?? book.as_of) === signal.due ? book.trades : []) ?? [];
  return matchedQuantity(signal, trades);
}
export function pendingDrafts(signal: Signal, book: Book) {
  return executionSignals([signal]).map((part) => draft(part, book)).filter((row) => row.qty);
}
function draft(signal: Signal, book: Book) {
  const filled = filledQuantity(signal, book);
  return {
    signal,
    key: signal.symbol + (signal.funding === "融资买入" ? "-margin" : ""),
    filled,
    touched: false,
    amount: signal.funding === "融资买入" ? "" : undefined,
    qty: String(Math.max(0, signal.qty - filled) || ""),
    price: "",
    time: "",
    external: "",
    overrides: {} as FeeDraft,
  };
}
type Fill = ReturnType<typeof draft>;
function effect(row: Fill & { fees: ReturnType<typeof tradeFees> }) {
  return tradeEffect(row.signal.side === "买入", row.qty, row.price, row.fees.total);
}
function previewSellable(preview: BatchDetail, external: string) {
  const row = preview.rows?.find(r => r.record_type === "trade" && r.normalized_data.external_id === external.trim());
  const quantity = row?.normalized_data.available_quantity;
  return quantity == null ? "—" : Number(quantity).toLocaleString("zh-CN");
}

function NumberField({
  id,
  label,
  value,
  set,
  integer = false,
  positive = false,
  optional = false,
}: {
  id: string;
  label: string;
  value: string;
  set: (v: string) => void;
  integer?: boolean;
  positive?: boolean;
  optional?: boolean;
}) {
  return (
    <InputField label={label}
      id={id}
      type="number"
      inputMode={integer ? "numeric" : "decimal"}
      step={integer ? 1 : 0.0001}
      min={positive ? (integer ? 1 : 0.0001) : 0}
      value={value}
      required={!optional}
      onChange={(e) => set(e.target.value)}
    />
  );
}

export function QuickFills(props: Props) {
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  return (
    <Dialog
      open={open}
      onOpenChange={(v) => {
        if (!busy) setOpen(v);
      }}
    >
      <DialogTrigger asChild>
        <Button size="sm" variant={props.primary ? "default" : "outline"}>{props.label}</Button>
      </DialogTrigger>
      <DialogContent size="wide" bodyClassName="scroll-pt-32 scroll-pb-24 pb-0">
        <TradeForm
          {...props}
          busy={busy}
          setBusy={setBusy}
          onConfirmed={(v) => {
            setOpen(false);
            props.onConfirmed(v);
          }}
        />
      </DialogContent>
    </Dialog>
  );
}

function TradeForm({
  book: current,
  account,
  token,
  plans,
  latestClose,
  financing,
  feeAccount,
  cashOnly,
  onConfirmed,
  busy,
  setBusy,
}: Props & { busy: boolean; setBusy: (b: boolean) => void }) {
  const [book] = useState(current);
  const sequence = useRef(0);
  const [drafts, setRows] = useState<Fill[]>(() => plans.flatMap((p) => pendingDrafts(p, book)));
  const [date, setDate] = useState(plans[0].due ?? todayChinaIsoDate());
  const preset = useCommissionPreset(account, hasCreditAccount(book, financing,
    drafts.some(r => r.amount !== undefined || r.signal.funding === "融资买入"), Boolean(feeAccount)), feeAccount);
  const cashTrade = cashOnly || preset.selected || (feeAccount != null && !financing);
  const rows = drafts.map((r) => ({
    ...r,
    fees: tradeFees(r.signal.symbol, r.signal.market ?? "CN", date, r.signal.side === "卖出", r.qty, r.price, r.overrides, preset.selected, r.signal.name, Boolean(feeAccount)),
    amount: cashTrade ? undefined : tradePrincipal(r.signal.side === "买入", r.amount, r.qty, r.price),
  }));
  const untouched = drafts.filter(r => !r.touched);
  const completed = rows.filter(r => Number(r.qty) > 0 && Number(r.price) > 0 && r.time && r.external.trim()).length;
  const fees = rows.reduce((sum, r) => sum + units(r.fees.total), 0);
  const [removed, setRemoved] = useState<Fill[]>([]);
  const { borrow, repay } = financingTotals(
    rows.map((r) => ({ buy: r.signal.side === "买入", amount: r.amount })),
  );
  const [interest, setInterest] = useState("");
  const contracts = useContracts(book.broker, Number(borrow), interest, repay);
  const settlement = useSettlement(book, rows.reduce((sum, r) => sum + effect(r), 0),
    borrow, repay, interest, contracts.fields.unpaid_interest);
  const { balance, cash, debt, credit } = settlement;
  const [preview, setPreview] = useState<BatchDetail>();
  const [ack, setAck] = useState(false);
  const [key, setKey] = useState(createRequestId);
  const showFinance = !cashTrade && (
    settlement.overrides.credit !== undefined || settlement.overrides.debt !== undefined ||
    financing || Boolean(book.debt || book.credit || book.broker?.credit || book.financing_limit) ||
    Boolean(interest) || rows.some((r) => r.amount !== undefined)
  );
  const priorDate = date < todayChinaIsoDate();
  const backfill = fillAction(date, latestClose) === "补录";
  const stale = current.batch !== book.batch || current.posting !== book.posting;
  const excessive = rows.some((r) => r.signal.side === "卖出" && units(r.amount || 0) > Math.max(0, effect(r)));
  const numbers = rows.map((r) => r.external.trim()).filter(Boolean);
  const blankId = rows.some(r => r.external !== "" && !r.external.trim());
  const duplicate = new Set(numbers).size !== numbers.length;
  const invalid =
    blankId ||
    duplicate ||
    excessive ||
    stale ||
    !date ||
    date > todayChinaIsoDate() ||
    Boolean(settlement.error);
  const request = useMutation({
    mutationFn: async () => {
      if (preview)
        return confirmStatement(token, preview, {
          reason: "已逐笔核对券商实际成交、费用及账户余额",
          expected_version: preview.review_version,
          acknowledge_differences: ack,
        });
      const input: ManualFactBatch = {
        account_id: account,
        portfolio_id: book.portfolio,
        record_date: date,
        cash_balance: balance,
        available_cash: cash,
        broker: {
          ...contracts.fields,
          ...settlement.adjustment,
          baseline: book.batch ?? null,
          debt,
          credit,
          borrowed: borrow || "0",
          repaid: repay || "0",
          interest_paid: interest || "0",
          sellable: {},
        },
        entries: rows.map((r) => ({
          kind: "trade",
          market: r.signal.market ?? "CN",
          symbol: r.signal.ledger_symbol ?? r.signal.symbol,
          side: r.signal.side === "买入" ? "buy" : "sell",
          financing_amount: r.amount ?? "0",
          external_id: r.external.trim(),
          traded_at: date + "T" + r.time + (r.time.length === 5 ? ":00" : "") + "+08:00",
          quantity: r.qty,
          price: r.price,
          ...r.fees.values,
        })),
      };
      return recordManualFacts(token, input, key);
    },
    onSuccess: (value) => {
      setKey(createRequestId());
      if (value.status === "confirmed") onConfirmed(value);
      else if (value.status === "review") setPreview(value);
    },
    onSettled: () => setBusy(false),
  });
  const withdraw = useMutation({
    mutationFn: (batch: BatchDetail) => withdrawStatement(token, batch),
    onSuccess: () => {
      setPreview(undefined);
      setAck(false);
      request.reset();
    },
    onSettled: () => setBusy(false),
  });
  const warnings = preview?.warning_count ?? 0;
  return (
    <>
      <DialogHeader>
        <DialogTitle>按计划{backfill ? "补录" : "录入"}成交</DialogTitle>
        <DialogDescription>
          {book.account} · 仅填写实际成交。可卖数量自动计算，同股多笔按成交编号分别录入。
        </DialogDescription>
      </DialogHeader>
      <form
        className="grid gap-4"
        onSubmit={(e) => {
          e.preventDefault();
          if (!preview && !busy && !invalid) {
            setBusy(true);
            request.mutate();
          }
        }}
      >
        {preview ? (
          <ContentLayout layout="grid" spacing="compact">
            <p className="font-medium">
              {date} · 请与券商核对以下 {rows.length} 笔成交
            </p>
            {rows.map((row) => (
              <Card variant="inset" key={row.key}>
                <CardContent className="grid gap-1 text-sm tabular-nums">
                  <strong>
                    {row.signal.side === "买入" ? (row.amount === undefined ? "现金买入" : "融资买入") : "卖出"} {instrumentLink(row.signal.symbol, row.signal.name)}　{row.qty} {row.signal.symbol.startsWith("5")?"份":"股"} × {row.price} 元
                  </strong>
                  <span className="break-all">
                    {row.amount === undefined
                      ? row.signal.side === "买入"
                        ? "现金买入"
                        : "普通卖出"
                      : (row.signal.side === "买入" ? "融资借入 " : "卖券还本 ") + row.amount + " 元"}{" "}
                    · {row.time} · 成交编号 {row.external}
                  </span>
                  <span>
                    佣金 {row.fees.values.commission} · 印花税 {row.fees.values.tax} · 过户费 {row.fees.values.transfer_fee} · 其他费用 {row.fees.values.other_fee} · 账本可卖{" "}
                    {previewSellable(preview, row.external)} {row.signal.symbol.startsWith("5") ? "份" : "股"}
                  </span>
                </CardContent>
              </Card>
            ))}
            <p className="text-sm">
              成交后现金余额 {balance} 元{cashBreakdown(balance, cash)}{!cashTrade && <> · 负债 {debt} 元 · 剩余可融 {credit} 元</>}
            </p>
            {showFinance ? (
              <p className="text-sm">
                借入 {borrow || 0} 元 · 还本 {repay || 0} 元 · 已付利息 {interest || 0} 元
              </p>
            ) : null}
            {warnings > 0 ? (
              <FieldGroup>
                {preview.findings.map((f) => (
                  <p key={f.message}>{f.message}</p>
                ))}
                <Field orientation="horizontal">
                  <Checkbox id="verify-diff" checked={ack} onCheckedChange={(v) => setAck(v === true)} />
                  <FieldLabel htmlFor="verify-diff">已核对差异并采用实际金额</FieldLabel>
                </Field>
              </FieldGroup>
            ) : null}
          </ContentLayout>
        ) : (
          <FieldSet disabled={busy} className="gap-4">
            <FieldGroup layout="pair">
              <DatePickerField label="成交日期" aria-label="成交日期" id="fill-day" value={date} maxDate={todayChinaIsoDate()} onChange={setDate} />
              <div className="self-end text-sm text-muted-foreground">
                当前余额 {money(book.balance)} 元{cashBreakdown(book.balance, book.cash)}
              </div>
            </FieldGroup>
            <CommissionPreset preset={preset} />
            {rows.length > 1 && <InlineGroup justify="between">
              <div className="grid min-w-0 flex-1 basis-40 gap-1.5 text-sm tabular-nums">
                <span>已填写成交信息 <strong>{completed} / {rows.length}</strong> 笔</span>
                <ValueTrack value={completed} scale={rows.length} />
              </div>
              {untouched.length > 0 && untouched.length < drafts.length && (
                <Button type="button" variant="outline" size="sm" onClick={() => {
                  setRemoved([...removed, ...untouched]);
                  setRows(drafts.filter(r => r.touched));
                }}>移除未填写的 {untouched.length} 笔</Button>
              )}
            </InlineGroup>}
            {backfill || priorDate ? (
              <Alert>
                <AlertTitle>{backfill ? "补录" : "正常录入"} {date} 的成交</AlertTitle>
                <AlertDescription>
                  本次成交会计入当前账本，确认后自动重算后续信号。
                  {backfill ? "确认后自动重算受影响的账本和后续信号。" : "下一次信号将按已确认的成交和持仓生成。"}
                </AlertDescription>
              </Alert>
            ) : null}
            {rows.map((row, i) => {
              const s = row.signal;
              const update = (patch: Partial<Fill>) => {
                setRows(prev => prev.map((r, n) => n === i ? { ...r, ...patch, touched: true } : r));
              };
              const buy = s.side === "买入";
              const suggestion = buy
                ? 0
                : Math.min(effect(row), units(book.debt ?? 0) - units(repay) + units(row.amount || 0));
              const same = rows.filter((r) => orderKey(r.signal) === orderKey(s));
              const total = same.reduce((sum, r) => sum + Number(r.qty), 0);
              const delta = s.qty - row.filled - total;
              const missing = Math.max(0, delta);
              const unit = s.symbol.startsWith("5") ? " 份" : " 股";
              const id = "fill-" + s.symbol.split(".")[0] + "-" + row.key.slice(s.symbol.length);
              return (
                <Card key={row.key} variant="inset">
                  <CardContent layout="grid" spacing="compact">
                    <InlineGroup justify="between">
                      <strong className="text-sm">
                        {cashTrade ? s.side : s.funding ?? s.side} {instrumentLink(s.symbol, s.name)}　计划 {s.qty} {s.symbol.startsWith("5") ? "份" : "股"}
                        {s.symbol === "511010.SH" && s.limit ? " · 限价 " + s.limit.toFixed(3) + " 元" : ""}
                        {row.filled ? " · 已录 " + row.filled + unit : ""}
                        {same.length > 1 && <span className="block font-normal text-muted-foreground">
                          第 {same.indexOf(row) + 1} / {same.length} 笔 · 本次合计 {total}{unit}
                        </span>}
                        {delta !== 0 && <span className={delta < 0 ? "block text-warning" : "block font-normal text-muted-foreground"}>
                          {delta < 0 ? "超出计划 " : "还差 "}{Math.abs(delta)}{unit}
                        </span>}
                      </strong>
                      {i > 0 && !row.time && rows[i - 1].time ? (
                        <Button
                          type="button"
                          variant="outline"
                          size="sm"
                          onClick={() => update({ time: rows[i - 1].time })}
                        >
                          同上笔时间 {rows[i - 1].time}
                        </Button>
                      ) : null}
                      <Button
                        type="button"
                        size="sm"
                        variant="outline"
                        disabled={rows.length >= 250}
                        onClick={() => {
                          const next = {
                            ...draft(s, book),
                            key: s.symbol + "-extra-" + ++sequence.current,
                            touched: true,
                            qty: missing ? String(missing) : "",
                            amount: row.amount === undefined ? undefined : "",
                          };
                          const after = rows.lastIndexOf(same[same.length - 1]) + 1;
                          setRows([...drafts.slice(0, after), next, ...drafts.slice(after)]);
                        }}
                      >
                        同股再记一笔
                      </Button>
                      {rows.length > 1 ? (
                        <Button
                          variant="ghost"
                          size="sm"
                          type="button"
                          onClick={() => {
                            setRemoved([...removed, drafts[i]]);
                            setRows(drafts.filter((r) => r.key !== row.key));
                          }}
                        >
                          移除未成交
                        </Button>
                      ) : null}
                    </InlineGroup>
                    <FieldGroup className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                      <NumberField
                        id={id + "qty"}
                        label={s.symbol.startsWith("5") ? "成交份额" : "成交股数"}
                        value={row.qty}
                        integer
                        positive
                        set={(qty) => update({ qty })}
                      />
                      <NumberField
                        id={id + "price"}
                        label="成交价（元）"
                        value={row.price}
                        positive
                        set={(price) => update({ price })}
                      />
                      <InputField label="成交时间"
                        id={id + "time"}
                        type="time"
                        step="1"
                        required
                        value={row.time}
                        onChange={(e) => update({ time: e.target.value })}
                      />
                      <InputField label="券商成交编号"
                        id={id + "no"}
                        required
                        maxLength={80}
                        value={row.external}
                        onChange={(e) => update({ external: e.target.value })}
                      />
                      {!cashTrade && !(buy && s.symbol === "511010.SH") && <TradeFunding
                        id={id + "fund"}
                        buy={buy}
                        amount={row.amount}
                        change={(amount) => {
                          update({ amount });
                        }}
                        suggestion={!row.amount && suggestion > 0 ? decimal(suggestion) : undefined}
                      />}
                    </FieldGroup>
                    {Number(row.price) > 0 && Number(row.qty) > 0 && (
                      <span className="text-sm text-muted-foreground">成交额 {money(units(row.price) * Number(row.qty) / 10000)} 元</span>
                    )}
                    <TradeFees showFinancing={!cashTrade} id={id} fees={row.fees} draft={row.overrides} change={overrides => update({ overrides })}/>
                  </CardContent>
                </Card>
              );
            })}
            {removed.length > 0 ? (
              <InlineGroup align="stretch">
                {removed.map((row) => (
                  <InlineGroup key={row.key}>
                  {instrumentLink(row.signal.symbol,row.signal.name)}
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    onClick={() => {
                      setRows([...drafts, row]);
                      setRemoved(removed.filter((r) => r !== row));
                    }}
                  >
                    恢复 {cashTrade ? row.signal.side : row.signal.funding} {row.external || row.qty + (row.signal.symbol.startsWith("5") ? " 份" : " 股")}
                  </Button></InlineGroup>
                ))}
              </InlineGroup>
            ) : null}
            <p className="text-sm text-muted-foreground">
              {cashTrade ? "仅记录现金成交。" : "每笔融资买入按成交价乘股数全额借入，费用另扣现金。"}股票当日买入，下一交易日可卖。
            </p>
            {showFinance && <FieldGroup layout="pair">
              <p className="self-end text-sm">本批借入 {borrow} 元 · 卖券还本 {repay} 元</p>
              <NumberField id="quick-interest" label="已付利息" value={interest} set={setInterest} optional />
            </FieldGroup>}
            <SettlementFields result={settlement} finance={Boolean(showFinance)} quick />
            {showFinance ? contracts.editor : null}
          </FieldSet>
        )}
        {preview && showFinance ? contracts.summary : null}
        {invalid && !settlement.error ? (
          <p role="alert" className="text-sm text-destructive">
            {blankId
              ? "券商成交编号不能只填空格。"
              : duplicate
              ? "券商成交编号不能重复，请逐笔核对。"
              : stale
                ? "账本已更新，请关闭后重新录入。"
                : !date || date > todayChinaIsoDate()
                  ? "请选择已发生的成交日期。"
                  : excessive
                    ? "还本金额不能超过卖出净收入。"
                    : cashTrade ? "请核对成交金额、费用和可用现金。"
                    : "请核对可用现金和资金方式。每笔买入本金须全部使用现金或融资，费用另扣现金。"}
          </p>
        ) : null}
        {withdraw.isError && <ApiErrorAlert error={withdraw.error} />}
        {request.isError ? <ApiErrorAlert error={request.error} /> : null}
        {request.data && !["review", "confirmed"].includes(request.data.status) ? (
          <Alert variant="destructive">
            <AlertTitle>当前记录无法入账</AlertTitle>
            <AlertDescription>
              {request.data.findings.map((f) => f.message).join(" ") || "请核对历史流水。"}
            </AlertDescription>
          </Alert>
        ) : null}
        <DialogFooter className="flex-row flex-wrap items-center justify-end border-t bg-card pt-3 sticky bottom-0 z-[1] pb-3">
          <span className="mr-auto min-w-0 break-all text-sm tabular-nums">
            <span className="block text-xs text-muted-foreground">本次 {rows.length} 笔 · 费用合计 {decimal(fees)} 元</span>
            {preview ? "核对" : "试算"}余额 <strong>{balance}</strong> 元
          </span>
          {preview ? (
            <Button
              type="button"
              variant="outline"
              disabled={busy}
              onClick={() => {
                setBusy(true);
                withdraw.mutate(preview);
              }}
            >
              撤回并修改
            </Button>
          ) : null}
          <Button
            key={preview ? "confirm" : "review"}
            type={preview ? "button" : "submit"}
            onClick={
              preview
                ? () => {
                    setBusy(true);
                    request.mutate();
                  }
                : undefined
            }
            disabled={busy || invalid || Boolean(warnings && !ack)}
          >
            {busy ? "处理中…" : preview ? "确认入账并同步" : "生成入账预览"}
          </Button>
        </DialogFooter>
      </form>
    </>
  );
}
