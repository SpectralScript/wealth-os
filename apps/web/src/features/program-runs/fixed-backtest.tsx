"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { type FormEvent, useId, useRef, useState } from "react";

import { Fact } from "@/components/ui/fact-grid";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Button } from "@/components/ui/button";
import { DatePicker } from "@/components/ui/date-picker";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { useSession } from "@/features/auth/session-context";
import { createRequestId } from "@/lib/api/core";
import { fetchFixedBacktestMarketOptions, submitFixedBacktest } from "@/lib/api/program-runs";
import type { FixedBacktestSubmission, FixedMarketBar } from "@/types/program-run";

type Signal = {
  signal_id: string;
  decision_index: number;
  kind: string;
  targets: Record<string, string>;
};

const decisionNames: Record<string, string> = {
  hold: "保持",
  buy: "买入",
  sell: "卖出",
  target_quantities: "目标股数",
};
const shareCode = /^60[0135][0-9]{3}\.SH$/;
const priceFields = {
  open: "开盘价",
  close: "收盘价",
  lower_limit: "跌停价",
  upper_limit: "涨停价",
};

export function FixedBacktestLauncher({
  token, sourceRunId, value, portfolioBound, onSelect,
}: {
  token: string;
  sourceRunId: string;
  value: Record<string, unknown>;
  portfolioBound: boolean;
  onSelect: (runId: string) => void;
}) {
  const session = useSession();
  const [open, setOpen] = useState(false);
  if (
    !session.user?.roles.some((role) => ["admin", "operator", "researcher"].includes(role))
    || value.technical_status !== "succeeded"
    || !Array.isArray(value.signals)
    || typeof value.record_hash !== "string"
  ) return null;
  if (portfolioBound) return <p className="text-sm text-muted-foreground">
    回测从全现金组合开始，请选择未使用已有组合持仓的策略运行。
  </p>;
  const signals = (value.signals as Signal[]).filter((item) => {
    const assets = Object.keys(item.targets);
    return Object.hasOwn(decisionNames, item.kind) && (
      item.kind === "hold" || (
        assets.length === 1 && shareCode.test(assets[0])
        && /^\d+(?:\.0+)?$/.test(item.targets[assets[0]])
      )
    );
  });
  if (!signals.length) return <p className="text-sm text-muted-foreground">
    当前回测仅支持沪市主板单只证券的整数股数信号，本次信号不符合条件。
  </p>;
  return open ? (
    <BacktestForm token={token} owner={session.user.id} sourceRunId={sourceRunId}
      recordHash={value.record_hash} signals={signals} onSelect={onSelect}
      onClose={() => setOpen(false)} />
  ) : (
    <Button variant="outline" className="w-fit" onClick={() => setOpen(true)}>
      配置固定回测
    </Button>
  );
}

function BacktestForm({
  token, owner, sourceRunId, recordHash, signals, onSelect, onClose,
}: {
  token: string;
  owner: string;
  sourceRunId: string;
  recordHash: string;
  signals: Signal[];
  onSelect: (runId: string) => void;
  onClose: () => void;
}) {
  const id = useId();
  const queryClient = useQueryClient();
  const [signalId, setSignalId] = useState(signals[0].signal_id);
  const [delay, setDelay] = useState("0");
  const [dates, setDates] = useState(["", ""]);
  const [marketMode, setMarketMode] = useState("synthetic");
  const [marketId, setMarketId] = useState("");
  const archived = marketMode === "archived";
  const markets = useQuery({
    queryKey: ["fixed-backtest-markets", owner, sourceRunId],
    queryFn: ({ signal }) => fetchFixedBacktestMarketOptions(token, sourceRunId, signal),
    enabled: archived,
    retry: false,
  });
  const request = useRef<{ payload: string; key: string } | null>(null);
  const submission = useMutation({
    mutationFn: (body: FixedBacktestSubmission) => {
      const payload = JSON.stringify(body);
      if (request.current?.payload !== payload) request.current = { payload, key: createRequestId() };
      return submitFixedBacktest(token, sourceRunId, body, request.current.key);
    },
    onSuccess: (result) => {
      onSelect(result.run.run_id);
      void queryClient.invalidateQueries({ queryKey: ["program-runs", owner] });
    },
  });
  const signal = signals.find((item) => item.signal_id === signalId)!;
  const asset = Object.keys(signal.targets)[0];
  const options = markets.data?.filter((item) => !asset || item.asset_id === asset) ?? [];
  const market = options.find((item) => item.reference_id === marketId);
  const barCount = delay === "1" ? 2 : 1;
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const bars = archived ? [] : dates.slice(0, barCount).map((trade_date, index): FixedMarketBar => ({
      trade_date,
      open: String(form.get(`open-${index}`)),
      close: String(form.get(`close-${index}`)),
      lower_limit: String(form.get(`lower_limit-${index}`)),
      upper_limit: String(form.get(`upper_limit-${index}`)),
      volume: Number(form.get(`volume-${index}`)),
    }));
    submission.mutate({
      expected_record_hash: recordHash,
      signal_id: signalId,
      asset_id: market?.asset_id ?? asset ?? String(form.get("asset_id")).trim().toUpperCase(),
      initial_cash: String(form.get("cash")),
      additional_delay_sessions: !archived && delay === "1" ? 1 : 0,
      bars,
      ...(market ? { market_reference_id: market.reference_id } : {}),
    });
  }
  return (
    <form aria-label="固定回测配置" className="flex min-w-0 flex-col gap-4 rounded-md border p-4" onSubmit={submit}>
      <div className="flex flex-col gap-1">
        <h3 className="font-semibold">固定回测配置</h3>
        <p className="text-sm text-muted-foreground">
          单证券、人民币现金起步。按首个会话开盘映射信号。模拟佣金为万分之三、最低 5 元，另按冻结规则处理市场费用。
        </p>
      </div>
      <FieldGroup className="grid gap-3 sm:grid-cols-2">
        <Field>
          <FieldLabel htmlFor={`${id}-mode`}>行情来源</FieldLabel>
          <Select value={marketMode} onValueChange={setMarketMode} disabled={submission.isPending}>
            <SelectTrigger id={`${id}-mode`}><SelectValue /></SelectTrigger>
            <SelectContent><SelectGroup>
              <SelectItem value="synthetic">合成行情</SelectItem>
              <SelectItem value="archived">固定归档行情</SelectItem>
            </SelectGroup></SelectContent>
          </Select>
        </Field>
        <Field>
          <FieldLabel htmlFor={`${id}-signal`}>来源信号</FieldLabel>
          <Select value={signalId} onValueChange={setSignalId} disabled={submission.isPending}>
            <SelectTrigger id={`${id}-signal`}><SelectValue /></SelectTrigger>
            <SelectContent><SelectGroup>{signals.map((item) => (
              <SelectItem key={item.signal_id} value={item.signal_id}>
                {decisionNames[item.kind]} · 第 {item.decision_index + 1} 条
              </SelectItem>
            ))}</SelectGroup></SelectContent>
          </Select>
        </Field>
        {!archived ? <Field>
          <FieldLabel htmlFor={`${id}-asset`}>证券代码</FieldLabel>
          <Input key={signalId} id={`${id}-asset`} name="asset_id" defaultValue={asset}
            placeholder="600000.SH" required readOnly={Boolean(asset)} disabled={submission.isPending} />
        </Field> : null}
        <Field>
          <FieldLabel htmlFor={`${id}-cash`}>初始资金（元）</FieldLabel>
          <Input id={`${id}-cash`} name="cash" inputMode="decimal" maxLength={11}
            required disabled={submission.isPending} />
        </Field>
        {!archived ? <Field>
          <FieldLabel htmlFor={`${id}-delay`}>额外延迟</FieldLabel>
          <Select value={delay} onValueChange={setDelay} disabled={submission.isPending}>
            <SelectTrigger id={`${id}-delay`}><SelectValue /></SelectTrigger>
            <SelectContent><SelectGroup>
              <SelectItem value="0">无额外延迟</SelectItem>
              <SelectItem value="1">延迟一个会话</SelectItem>
            </SelectGroup></SelectContent>
          </Select>
        </Field> : null}
      </FieldGroup>
      {archived && markets.isPending ? <LoadingState>正在读取授权归档…</LoadingState> : null}
      {archived && markets.isError ? <ApiErrorAlert error={markets.error} onRetry={() => void markets.refetch()} /> : null}
      {archived && markets.isSuccess ? options.length ? (
        <FieldGroup>
          <Field>
            <FieldLabel htmlFor={`${id}-market`}>已授权归档</FieldLabel>
            <Select value={market?.reference_id ?? ""} onValueChange={setMarketId} disabled={submission.isPending}>
              <SelectTrigger id={`${id}-market`}><SelectValue placeholder="选择固定行情版本" /></SelectTrigger>
              <SelectContent><SelectGroup>{options.map((item) => (
                <SelectItem key={item.reference_id} value={item.reference_id}>
                  {item.label} · {item.asset_id}
                </SelectItem>
              ))}</SelectGroup></SelectContent>
            </Select>
            {market ? <p className="text-sm text-muted-foreground">
              {market.start} 至 {market.end}（不含末日）。使用未复权报价、来源限价与交易状态。
            </p> : null}
          </Field>
        </FieldGroup>
      ) : <EmptyState title="暂无可用归档">
        请选择其他信号、使用合成行情，或由管理员登记匹配的归档。
      </EmptyState> : null}
      {!archived ? dates.slice(0, barCount).map((date, index) => (
        <section key={index} aria-label={index === 0 ? "首个固定会话" : "延迟后的固定会话"}
          className="flex min-w-0 flex-col gap-3 border-t pt-3">
          <h4 className="text-sm font-semibold">{index === 0 ? "首个固定会话" : "延迟后的固定会话"}</h4>
          <FieldGroup className="grid gap-3 sm:grid-cols-2">
            <Field>
              <FieldLabel htmlFor={`${id}-date-${index}`}>交易日期</FieldLabel>
              <DatePicker id={`${id}-date-${index}`} aria-label="交易日期" value={date}
                onChange={(next) => setDates((current) => current.map((day, row) => row === index ? next : day))}
                disabled={submission.isPending} />
            </Field>
            {Object.entries(priceFields).map(([key, label]) => (
              <Field key={key}>
                <FieldLabel htmlFor={`${id}-${key}-${index}`}>{label}（元）</FieldLabel>
                <Input id={`${id}-${key}-${index}`} name={`${key}-${index}`} inputMode="decimal"
                  maxLength={11} required disabled={submission.isPending} />
              </Field>
            ))}
            <Field>
              <FieldLabel htmlFor={`${id}-volume-${index}`}>成交量（股）</FieldLabel>
              <Input id={`${id}-volume-${index}`} name={`volume-${index}`} type="number"
                min={0} max={1000000000} step={1} required disabled={submission.isPending} />
            </Field>
          </FieldGroup>
        </section>
      )) : null}
      <div className="flex flex-wrap items-center gap-2">
        <Button type="submit" disabled={submission.isPending ||
          (archived ? !market : dates.slice(0, barCount).some((date) => !date))}>
          发起模拟回测
        </Button>
        <Button type="button" variant="ghost" disabled={submission.isPending} onClick={onClose}>收起配置</Button>
        {submission.isPending ? <span role="status" className="text-sm text-muted-foreground">正在登记固定输入…</span> : null}
      </div>
      {submission.isError ? <ApiErrorAlert error={submission.error} /> : null}
    </form>
  );
}

type Fill = {
  asset_id: string;
  trade_date: string;
  side: string;
  filled_quantity: number;
  price: string | null;
  status: string;
  reason: string | null;
  commission: string;
  tax: string;
};

export function FixedBacktestFacts({ value }: { value: Record<string, unknown> }) {
  if (value.contract !== "wealth-os.fixed-backtest-result/v1" || !Array.isArray(value.fills)) {
    return <Alert><AlertTitle>固定回测结果格式不可用</AlertTitle></Alert>;
  }
  const fills = value.fills as Fill[];
  const positions = Object.entries(value.final_positions as Record<string, number>);
  const archivedMarket = value.archived_market as Record<string, string> | undefined;
  const href = `/tasks/runs?runId=${encodeURIComponent(String(value.source_run_id))}#run-detail`;
  return <section aria-label="固定模拟回测结果" className="flex min-w-0 flex-col gap-4">
    <dl className="grid min-w-0 gap-3 sm:grid-cols-2">
      <Fact label="模拟期末权益">{String(value.final_equity)} 元</Fact>
      <Fact label="期末现金">{String(value.final_cash)} 元</Fact>
      <Fact label="期末持仓">{positions.length ? positions.map(([asset, shares]) => `${asset} ${shares} 股`).join("、") : "空仓"}</Fact>
      <Fact label="额外延迟">{String(value.additional_delay_sessions)} 个会话</Fact>
      <Fact label="策略来源"><Link className="underline" href={href}>查看来源策略运行</Link></Fact>
      <Fact label="行情来源">{archivedMarket ? "固定归档 · 未复权报价" : "合成行情"}</Fact>
      <Fact label={archivedMarket ? "固定行情摘要" : "合成行情摘要"}>{String(value.market_snapshot_hash)}</Fact>
      {archivedMarket ? <>
        <Fact label="成交模拟用行情数据集">{archivedMarket.dataset_id}</Fact>
        <Fact label="未复权行情版本">{archivedMarket.prices}</Fact>
        <Fact label="执行行情版本">{archivedMarket.execution}</Fact>
        <Fact label="交易状态版本">{archivedMarket.trading}</Fact>
        <Fact label="交易日历版本">{archivedMarket.calendar}</Fact>
        <Fact label="公开会话规则">{archivedMarket.session_rule_hash}</Fact>
      </> : null}
    </dl>
    {fills.length ? <Table aria-label="模拟成交"
      className="text-xs [&_td]:px-1.5 [&_th]:px-1.5 sm:text-sm sm:[&_td]:px-4 sm:[&_th]:px-4">
      <TableHeader><TableRow>
        <TableHead>会话</TableHead><TableHead>成交</TableHead><TableHead>价格（元）</TableHead>
        <TableHead>佣金（元）</TableHead><TableHead>税费（元）</TableHead>
      </TableRow></TableHeader>
      <TableBody>{fills.map((fill) => (
        <TableRow key={`${fill.asset_id}-${fill.trade_date}-${fill.side}`}>
          <TableCell className="whitespace-nowrap">{fill.trade_date}</TableCell>
          <TableCell>{fill.side === "buy" ? "买入" : "卖出"} {fill.filled_quantity} 股
            {fill.status === "filled" ? null : ` · ${fill.status === "blocked" ? "未成交" : "部分成交"}`}
          </TableCell>
          <TableCell>{fill.price ?? "—"}</TableCell>
          <TableCell>{fill.commission}</TableCell><TableCell>{fill.tax}</TableCell>
        </TableRow>
      ))}</TableBody>
    </Table> : <Alert><AlertTitle>没有模拟成交</AlertTitle><AlertDescription>该信号未产生模拟订单。</AlertDescription></Alert>}
  </section>;
}
