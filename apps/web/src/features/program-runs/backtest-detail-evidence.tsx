"use client";

import { instrumentLink } from "@/features/market/instrument-link";
import Link from "next/link";

import { Fact } from "@/components/ui/fact-grid";
import { Button } from "@/components/ui/button";
import {
  Dialog, DialogClose, DialogContent, DialogDescription, DialogHeader, DialogTitle, DialogTrigger,
} from "@/components/ui/dialog";
import type { BacktestDetailRow, BacktestDetailsRead } from "@/types/program-run";

const monetary = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 4 });

export function formatBacktestMoney(value: string | null) {
  return value === null ? "—" : monetary.format(Number(value));
}

const reasons: Record<string, string> = {
  cash: "模拟现金不足",
  liquidity: "可成交量不足",
  lot_size: "未满足申报数量规则",
  t_plus_one: "持仓未到可卖会话",
  suspended: "交易停牌",
  limit_up: "触及涨停",
  limit_down: "触及跌停",
  position: "可用持仓不足",
  missing_bar: "缺少执行行情",
  sample_unavailable: "执行样本不可用",
  position_count: "超出持仓证券数限制",
  position_weight: "超出持仓权重限制",
  delisted: "证券已退市",
};
const statuses = { filled: "全部成交", partial: "部分成交", blocked: "未成交" };
const ledgerEvents: Record<string, string> = {
  buy: "模拟买入", sell: "模拟卖出", split: "股份拆分", cash_dividend: "现金分红",
  passive_delisting_exit: "退市被动退出", entitlement_cash_paid_gross: "发放现金权益",
  entitlement_shares_listed: "股份权益上市", entitlement_tax_paid: "支付权益税费",
  entitlement_cash_in_lieu_paid: "支付零股对价", exit_asset_removed: "移除退出证券",
  exit_shares_received: "收到退出股份", exit_cash_paid: "收到退出现金",
};
const feeCategories: Record<string, string> = {
  broker_commission: "券商佣金", tax: "税费", exchange_fee: "交易所费用", regulatory_levy: "监管收费",
};
type FillRow = Extract<BacktestDetailRow, { kind: "fill" }>;

export function executionLabel(row: FillRow) {
  return row.reason ? `${statuses[row.status]} · ${reasons[row.reason] ?? row.reason}` : statuses[row.status];
}

export function entryLabel(type: string) {
  return ledgerEvents[type] ?? type;
}

export function rowIdentity(row: BacktestDetailRow) {
  switch (row.kind) {
    case "session": return `session-${row.trade_date}`;
    case "fill": return `fill-${row.order_id}`;
    case "ledger": return `ledger-${row.sequence}`;
  }
}

export function BacktestDetailEvidence({ row, data, href }: {
  row: BacktestDetailRow;
  data: BacktestDetailsRead;
  href: string;
}) {
  return (
    <Dialog>
      <DialogTrigger asChild><Button size="sm" variant="outline">查看证据</Button></DialogTrigger>
      <DialogContent size="form">
        <DialogHeader>
          <DialogTitle>{row.kind === "session" ? "会话核对" : row.kind === "fill" ? "订单执行证据" : "账本记录"}</DialogTitle>
          <DialogDescription>{row.trade_date} · 固定模拟回测</DialogDescription>
        </DialogHeader>
        {row.kind === "fill" ? <FillEvidence row={row} /> : (
          <dl className="grid min-w-0 grid-cols-2 gap-3">
            {row.kind === "session" ? (
              <>
                <Fact label="期初现金">{formatBacktestMoney(row.opening_cash)} 元</Fact>
                <Fact label="现金变动">{formatBacktestMoney(row.cash_delta)} 元</Fact>
                <Fact label="期末现金">{formatBacktestMoney(row.closing_cash)} 元</Fact>
                <Fact label="期末持仓市值">{formatBacktestMoney(row.market_value)} 元</Fact>
                <Fact label="期末权益">{formatBacktestMoney(row.total_equity)} 元</Fact>
                <Fact label="收盘持仓估值">{row.positions.length ? row.positions.map((position) => (
                  <span key={position.asset_id} className="block">{instrumentLink(position.asset_id)} · {position.quantity} 股 · {formatBacktestMoney(position.closing_price)} 元/股</span>
                )) : "空仓"}</Fact>
                <Fact label="逐日核对摘要">{row.reconciliation_hash}</Fact>
                <Fact label="当日账本摘要">{row.ledger_entry_hash}</Fact>
              </>
            ) : (
              <>
                <Fact label="账本序号">{row.sequence}</Fact>
                <Fact label="账本动作">{entryLabel(row.event_type)}</Fact>
                <Fact label="现金变动">{formatBacktestMoney(row.cash_delta)} 元</Fact>
                <Fact label="数量变动">{row.quantity_delta} 股</Fact>
                <Fact label="账本引用">{row.reference_id}</Fact>
                {row.event_hash ? <Fact label="关联事件摘要">{row.event_hash}</Fact> : null}
              </>
            )}
          </dl>
        )}
        <dl className="grid min-w-0 grid-cols-2 gap-3 border-t pt-3">
          <Fact label="原始结果校验值">{data.artifact_hash}</Fact>
          <Fact label="回测结果摘要">{data.result_hash}</Fact>
          <Fact label="账本核对报告摘要">{data.ledger_report_hash}</Fact>
        </dl>
        <DialogClose asChild>
          <Link className="w-fit text-sm text-primary underline underline-offset-4" href={href} scroll={false}>
            在原运行定位此明细
          </Link>
        </DialogClose>
      </DialogContent>
    </Dialog>
  );
}

function FillEvidence({ row }: { row: FillRow }) {
  const event = row.evidence;
  const constraints = event ? [
    ["计划执行日", event.intended_execute_on],
    ["成交量上限（股）", event.volume_cap_quantity],
    ["最小申报数量（股）", event.minimum_order_quantity],
    ["申报步长（股）", event.order_quantity_step],
    ["现金可承担数量（股）", event.cash_affordable_quantity],
    ["可卖数量（股）", event.sellable_quantity],
    ["取消剩余数量（股）", event.cancelled_remainder_quantity],
    ["滑点（基点）", event.slippage_bps],
  ] : [];
  return (
    <>
      <p className="text-sm font-medium">{executionLabel(row)}</p>
      <dl className="grid min-w-0 grid-cols-2 gap-3">
        <Fact label="申报与成交">{row.requested_quantity} / {row.filled_quantity} 股</Fact>
        <Fact label="成交价">{row.price === null ? "无成交价" : `${formatBacktestMoney(row.price)} 元`}</Fact>
        <Fact label="佣金">{formatBacktestMoney(row.commission)} 元</Fact>
        <Fact label="税费">{formatBacktestMoney(row.tax)} 元</Fact>
        {event ? (
          <>
            <Fact label="事件可成交量">{event.eligible_quantity} 股</Fact>
            <Fact label="成交金额">{event.gross_amount === null ? "无成交金额" : `${formatBacktestMoney(event.gross_amount)} 元`}</Fact>
            <Fact label="现金变动前后">{formatBacktestMoney(event.cash_before)} → {formatBacktestMoney(event.cash_after)} 元</Fact>
            <Fact label="持仓变动前后">{event.position_before} → {event.position_after} 股</Fact>
            {constraints.map(([label, value]) => value == null ? null : <Fact key={label} label={String(label)}>{String(value)}</Fact>)}
          </>
        ) : null}
      </dl>
      {event?.fee_lines?.length ? (
        <dl className="grid min-w-0 grid-cols-2 gap-3 border-t pt-3">
          {event.fee_lines.map((fee) => (
            <Fact key={fee.fee_hash} label={feeCategories[fee.category] ?? fee.category}>
              <span className="block">{formatBacktestMoney(fee.amount)} 元</span>
              <span className="block text-xs text-muted-foreground">{fee.fee_code}</span>
              <span className="block break-all text-xs text-muted-foreground">{fee.fee_hash}</span>
            </Fact>
          ))}
        </dl>
      ) : null}
      <dl className="grid min-w-0 grid-cols-2 gap-3 border-t pt-3">
        <Fact label="订单意图摘要">{row.order_id}</Fact>
        {row.reason ? <Fact label="约束原因代码">{row.reason}</Fact> : null}
        {row.signal_id ? <Fact label="来源信号摘要">{row.signal_id}</Fact> : null}
        {row.market_row_identity ? <Fact label="行情行摘要">{row.market_row_identity}</Fact> : null}
        {event ? <Fact label="事件摘要">{event.event_hash}</Fact> : null}
        {event?.rule_hash ? <Fact label="交易规则摘要">{event.rule_hash}</Fact> : null}
        {event?.rule_book_hash ? <Fact label="规则账本摘要">{event.rule_book_hash}</Fact> : null}
        {event?.resolved_policy_hash ? <Fact label="解析政策摘要">{event.resolved_policy_hash}</Fact> : null}
        {event?.execution_scenario_hash ? <Fact label="执行情景摘要">{event.execution_scenario_hash}</Fact> : null}
      </dl>
    </>
  );
}
