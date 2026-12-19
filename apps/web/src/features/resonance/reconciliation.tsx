import { contractLabels } from "../decisions/financing-contracts";
import { instrumentLink } from "@/features/market/instrument-link";
import { isRunDay, reconcileOrders } from "./live-trades";
import { usesFinancing, orderLabel } from "./model";
import { ContentLayout } from "@/components/ui/content-layout";
import Link from "next/link";
import { useState, type ReactNode } from "react";
import { DatePickerField } from "@/components/ui/date-picker-field";
import { Button } from "@/components/ui/button";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import {
  Table,
  TableBody,
  TableCell,
  TableColumns,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";

import { daySignals, money, type Run } from "./model";

export function AccountReview({ run, children }: { run: Run; children?: ReactNode }) {
  const [history, showHistory] = useState(false);
  const [selectedDay, selectDay] = useState("");
  const a = run.actual;
  if (!a) return null;
  const financing = usesFinancing(run);
  const limits = financing ? a.limits ?? [] : [];
  const old = run.basis;
  const values = [
    ["现金余额", a.balance ?? a.cash, old?.balance],
    ["可用现金", a.cash, old?.cash],
    ["融资负债", a.debt ?? 0, old?.debt],
    ["券商剩余可融", a.broker?.credit ?? a.credit ?? 0, undefined],
  ] as const;
  const dates = [...new Set([
    ...Object.keys(a.trades_by_day ?? {}),
    ...run.days.flatMap(d => isRunDay(run, d)
      ? daySignals(d).map(s => s.due).filter(due => due && due <= (a.as_of ?? "")) : []),
  ])].sort().reverse();
  const tradeDay = dates.includes(selectedDay) ? selectedDay : dates[0] ?? a.trade_day ?? a.as_of;
  const day = run.days.find(
    (d) => isRunDay(run, d) && daySignals(d).some((s) => s.due === tradeDay),
  );
  const plans = day ? daySignals(day) : [];
  const trades = (tradeDay && a.trades_by_day?.[tradeDay]) || (tradeDay === (a.trade_day ?? a.as_of) ? a.trades ?? [] : []);
  const orders = reconcileOrders(plans.filter(s => s.due === tradeDay), trades);
  return (
    <>
      <dl className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        {values
          .filter((_, index) => index < 2 || financing)
          .map(([label, value, previous]) => (
            <div key={label} className="grid content-start gap-1">
              <dt className="text-sm text-muted-foreground">{label}（元）</dt>
              <dd className="break-all text-lg font-semibold tabular-nums">
                {(label === "融资负债" && !a.broker) || (label === "券商剩余可融" && !a.broker?.current)
                  ? "未核对"
                  : money(value)}
              </dd>
              {previous != null && previous !== value ? (
                <dd className="text-xs text-warning tabular-nums">
                  较上次计算 {value > previous ? "+" : ""}
                  {money(value - previous)}
                </dd>
              ) : null}
            </div>
          ))}
      </dl>
      {children}
      {financing && a.broker?.contracts?.length ? (
        <div className="grid gap-2 text-sm">
          <p>未清合约 {a.broker.contracts.length} 笔，未付利息 {money(Number(a.broker.unpaid_interest ?? 0))} 元</p>
          {[...a.broker.contracts].sort((x,y) => x.maturity.localeCompare(y.maturity)).map(v => (
            <p key={v.contract_id} className="break-all">
              {v.contract_id} · {instrumentLink(v.symbol)} · 本金 {money(Number(v.principal))} 元 · {v.maturity} 到期 · {contractLabels[v.status]}
            </p>
          ))}
        </div>
      ) : null}
      <div className="flex flex-wrap gap-x-5 gap-y-1 text-sm text-muted-foreground tabular-nums">
        {a.net_flow != null && run.opening_flow == null ? (
          <span>
            期初后净入金 <strong className="text-foreground">{money(a.net_flow)} 元</strong>
          </span>
        ) : null}
        {a.net_flow != null && run.opening_flow != null && (
          <span>
            跟踪以来净入金 <strong className="text-foreground">{money(a.net_flow - run.opening_flow)} 元</strong>
          </span>
        )}
        {a.flows?.[0] ? (
          <span>
            最近登记 · {a.flows[0].day} {a.flows[0].amount > 0 ? "入金" : "出金"}{" "}
            {money(Math.abs(a.flows[0].amount))} 元
          </span>
        ) : null}
        {financing ? (
          <span>
            融资总上限{" "}
            <strong className="text-foreground">
              {a.financing_limit == null ? "未单独设置" : money(a.financing_limit) + " 元"}
            </strong>
          </span>
        ) : null}
        {financing && a.financing_room != null ? (
          <span>
            策略可新增融资 <strong className="text-foreground">{money(a.financing_room)} 元</strong>
          </span>
        ) : null}
        {a.flows?.length || limits.length ? (
          <Button
            type="button"
            variant="outline"
            size="sm"
            className="h-auto min-h-9 max-w-full whitespace-normal"
            aria-expanded={history}
            onClick={() => showHistory(!history)}
          >
            {history ? "收起资金记录" : "查看资金记录"}
          </Button>
        ) : null}
      </div>
      {history ? (
        <ContentLayout layout="grid" spacing="tight">
          <p className="text-xs text-muted-foreground">
            {financing ? "出入金和融资上限各展示最近登记的 10 条有效记录，按发生日排列。" : "展示最近登记的 10 条出入金记录，按发生日排列。"}
          </p>
          <Table scrollLabel="资金变动记录">
            <TableColumns columns={["日期", "变动", { label: "金额（元）", numeric: true }, "账本"]} />
            <TableBody>
              {[...(a.flows ?? []), ...limits]
                .sort((x, y) => y.day.localeCompare(x.day))
                .map((row, i) => (
                  <TableRow key={row.batch + i}>
                    <TableCell>{row.day}</TableCell>
                    <TableCell>
                      {"limit" in row ? "融资总上限" : row.amount > 0 ? "增加本金" : "减少本金"}
                    </TableCell>
                    <TableCell numeric>
                      {"limit" in row ? money(row.limit) : (row.amount > 0 ? "+" : "") + money(row.amount)}
                    </TableCell>
                    <TableCell>
                      <Button asChild variant="outline" size="sm">
                        <Link
                          href={
                            "/decisions/external-facts?" +
                            new URLSearchParams({
                              portfolio: a.portfolio,
                              account: run.account_id ?? "",
                              batch: row.batch,
                            })
                          }
                        >
                          查看流水
                        </Link>
                      </Button>
                    </TableCell>
                  </TableRow>
                ))}
            </TableBody>
          </Table>
        </ContentLayout>
      ) : null}
      {financing && !a.broker?.current ? (
        <Alert>
          <AlertTitle>融资信息待核对</AlertTitle>
          <AlertDescription>
            暂停新买入，保留卖出跟踪。请在「资金与持仓对账」中确认总负债及剩余额度。
          </AlertDescription>
        </Alert>
      ) : null}
      {orders.length ? (
        <ContentLayout layout="grid" spacing="tight">
          <h4 className="text-sm font-medium">{tradeDay} · 执行计划与已确认成交</h4>
          {dates.length > 1 && <DatePickerField id="reconcile-day" label="核对日期" value={tradeDay ?? ""}
            onChange={selectDay} availableDates={dates} />}
          <Table scrollLabel="计划与实际成交对照">
            <TableHeader>
              <TableRow>
                <TableHead>证券与方向</TableHead>
                {["计划数量", "成交数量", "数量差", "委托限价", "成交均价", "费用（元）"].map((t) => (
                  <TableHead numeric key={t}>
                    {t}
                  </TableHead>
                ))}
              </TableRow>
            </TableHeader>
            <TableBody>
              {orders.map(({ key: k, plan, fills, qty, diff }) => {
                return (
                  <TableRow key={k}>
                    <TableCell>
                      {instrumentLink(plan?.symbol ?? fills[0].symbol, plan?.name ?? fills[0]?.name)}{" "}
                      {financing ? orderLabel(plan ?? fills[0]) : (plan ?? fills[0]).side}
                    </TableCell>
                    <TableCell numeric>{plan?.qty ?? "无对应计划"}</TableCell>
                    <TableCell numeric>{qty}</TableCell>
                    <TableCell numeric className={diff ? "text-warning" : ""}>
                      {plan ? (diff > 0 ? "+" : "") + diff : "—"}
                    </TableCell>
                    <TableCell numeric>{plan?.limit ? money(plan.limit) : "—"}</TableCell>
                    <TableCell numeric>
                      {qty ? (fills.reduce((sum, t) => sum + t.qty * t.price, 0) / qty).toFixed(4) : "—"}
                    </TableCell>
                    <TableCell numeric>
                      {qty ? money(fills.reduce((sum, t) => sum + t.fee, 0)) : "—"}
                    </TableCell>
                  </TableRow>
                );
              })}
            </TableBody>
          </Table>
          <p className="text-xs text-muted-foreground">
            按所示成交日汇总分笔成交。历史重算后按更新的信号核对。数量差为成交量减去计划量，未确认的成交不计入合计。
          </p>
        </ContentLayout>
      ) : null}
      <p className="text-sm text-muted-foreground">
        持仓和成本按已确认流水更新。股票可卖数量按 T+1 自动计算，券商另有冻结时可单独对账。系统不会自动委托或撤单。
      </p>
    </>
  );
}
