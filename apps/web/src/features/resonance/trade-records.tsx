import { useIsMobile } from "@/hooks/use-mobile";
import { InlineGroup } from "@/components/layout/inline-group";
import { EmptyState } from "@/components/ui/feedback-state";
import { Badge } from "@/components/ui/badge";
import { useState, type ReactNode } from "react";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
  DialogTrigger,
} from "@/components/ui/dialog";
import { FactGrid } from "@/components/ui/fact-grid";
import { FieldGroup } from "@/components/ui/field";
import { DatePickerField } from "@/components/ui/date-picker-field";
import { InputField } from "@/components/ui/input-field";
import { SelectField } from "@/components/ui/select-field";
import { PagedItems } from "@/components/ui/paged-items";
import { Table, TableColumns, TableBody, TableRow, TableCell } from "@/components/ui/table";
import { instrumentLink } from "@/features/market/instrument-link";
import { useSecurityDirectory, useSecurityLabel } from "@/features/market/stock-label";
import { money } from "./model";
import type { Trade } from "./replay-ledger";

export function executed(t: Trade) {
  return t.price != null && t.qty > 0;
}
const amount = (v?: number | null) => (v == null ? "—" : money(v));
function TradeDetail({
  t,
  live,
  showFinancing,
  skip,
  missed,
}: {
  t: Trade;
  live: boolean;
  showFinancing: boolean;
  skip?: (day: string) => void;
  missed?: string;
}) {
  return (
    <Dialog>
      <DialogTrigger asChild>
        <Button variant="outline" size="sm" type="button">
          交易详情
        </Button>
      </DialogTrigger>
      <DialogContent size="form">
        <DialogHeader>
          <DialogTitle>交易详情</DialogTitle>
          <DialogDescription>
            {live ? "实盘跟踪 · 已确认成交" : "历史回放 · 模拟委托"} · {t.day}
          </DialogDescription>
        </DialogHeader>
        <div>{instrumentLink(t.symbol, t.name)}</div>
        <FactGrid
          columns={2}
          facts={[
            ...(t.traded_at ? [
              { label: "成交时间（北京时间）", value: t.traded_at.slice(11, 19) },
              { label: "券商成交编号", value: t.external_id ?? "—" },
              { label: "佣金 / 印花税 / 过户费 / 其他（元）", value: [t.commission,t.tax,t.transfer_fee,t.other_fee].map(v => v ?? "—").join(" / ") },
              { label: "成交净收支（元）", value: money((t.side === "买入" ? -1 : 1) * (t.price ?? 0) * t.qty - t.fee) },
            ] : []),
            { label: "方向", value: showFinancing ? t.funding ?? t.side : t.side },
            { label: "状态", value: t.status },
            { label: "成交数量（股 / 份）", value: t.qty },
            { label: "成交价（元）", value: t.price ?? "—" },
            { label: "成交额（元）", value: t.price == null ? "—" : money(t.price * t.qty) },
            { label: "费用（元）", value: money(t.fee) },
            ...(!live || t.profit != null ? [{ label: "平仓盈亏（元）", value: amount(t.profit) }] : []),
            ...(live && !showFinancing ? [] : live
              ? [
                  {
                    label: "融资金额（元）",
                    value: t.financing_amount == null ? "—" : money(Number(t.financing_amount)),
                  },
                ]
              : [
                  { label: "信号日", value: t.signal ?? "—" },
                  { label: "计划数量（股 / 份）", value: t.planned ?? "—" },
                  { label: "参考收盘价（元）", value: t.close ?? "—" },
                  { label: "委托限价（元）", value: t.guard ?? "—" },
                  { label: "预算（元）", value: amount(t.budget) },
                  { label: "委托原因", value: t.reason ?? "—" },
                ]),
          ]}
        />
        {live && t.signal && (
          <>
            <p className="text-sm text-muted-foreground">
              同日同方向计划，仅供对照。计划数量为整笔计划，可能对应多笔成交。
            </p>
            <FactGrid
              columns={2}
              facts={[
                { label: "信号日", value: t.signal },
                { label: "计划数量（股 / 份）", value: t.planned },
                { label: "参考收盘价（元）", value: t.close ?? "—" },
                { label: "委托限价（元）", value: t.guard ?? "—" },
                { label: "委托原因", value: t.reason ?? "—" },
              ]}
            />
          </>
        )}
        {skip && (
          <Button variant="outline" onClick={() => skip(missed === t.day ? "" : t.day)}>
            {missed === t.day ? "恢复并重算" : "跳过当日重算"}
          </Button>
        )}
      </DialogContent>
    </Dialog>
  );
}
export function TradeRecords({
  trades,
  live = false,
  showFinancing = true,
  initialSearch = "",
  correction,
  skip,
  missed,
}: {
  trades: Trade[];
  correction?: (trade: Trade) => ReactNode;
  live?: boolean;
  showFinancing?: boolean;
  initialSearch?: string;
  skip?: (day: string) => void;
  missed?: string;
}) {
  const mobile = useIsMobile();
  const directory = useSecurityDirectory();
  function unit(t: Trade) {
    const kind = directory.resolve(t.symbol, t.market ?? "CN").target?.kind;
    return kind === "fund" ? "份" : kind === "stock" ? "股" : "股 / 份";
  }
  const [search, setSearch] = useState(initialSearch);
  const [side, setSide] = useState("全部");
  const [period, setPeriod] = useState("");
  const years = [...new Set(trades.map(t => t.day.slice(0, 4)))].sort().reverse();
  const counts = new Map<string, number>();
  if (live) for (const {day} of trades) counts.set(day, (counts.get(day) ?? 0) + 1);
  const [status, setStatus] = useState("all");
  const label = useSecurityLabel();
  const needle = search.trim().toUpperCase();
  const filtered = Boolean(search || period || side !== "全部" || status !== "all");
  function reset() {
    setSearch("");
    setPeriod("");
    setSide("全部");
    setStatus("all");
  }
  function actions(t: Trade) {
    return (
      <InlineGroup>
        <TradeDetail showFinancing={showFinancing} t={t} live={live} skip={skip} missed={missed} />
        {t.trade_ref && correction?.(t)}
      </InlineGroup>
    );
  }
  const rows = trades
    .filter(
      (t) =>
        t.day.startsWith(period) &&
        (side === "全部" || t.side === side) &&
        (!needle || label(t.symbol, t.name).toUpperCase().includes(needle) || (live && t.external_id?.toUpperCase().includes(needle))) &&
        (status === "all" || (status === "filled") === executed(t)),
    )
    .sort((a, b) => b.day.localeCompare(a.day) || (b.traded_at ?? "").localeCompare(a.traded_at ?? ""));
  const title = live ? "账本成交明细" : "历史委托";
  return (
    <>
      <FieldGroup layout="filters" className="grid-cols-2">
        <InputField
          fieldClassName="col-span-full lg:col-span-1"
          label="证券名称或代码"
          placeholder={live ? "也可搜索券商成交编号" : undefined}
          type="search"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
        />
        {live ? (
          <DatePickerField
            label="成交日期"
            placeholder={period ? period + " 年全年" : "全部日期"}
            value={period.length === 10 ? period : ""}
            availableDates={[...counts.keys()]}
            dayNotes={new Map([...counts].map(([day, count]) => [day, count + " 笔"]))}
            onChange={setPeriod}
          />
        ) : (
          <SelectField
            label="明细年份"
            value={period || "全部"}
            onChange={v => setPeriod(v === "全部" ? "" : v)}
            options={["全部", ...years].map(value => ({ value, label: value }))}
          />
        )}
        {live ? (
          <SelectField
            label="成交方向"
            options={{ 全部: "全部", 买入: "买入", 卖出: "卖出" }}
            value={side}
            onChange={setSide}
          />
        ) : (
          <SelectField
            label="成交状态"
            options={{ all: "全部", filled: "有成交", unfilled: "未成交" }}
            value={status}
            onChange={setStatus}
          />
        )}
      </FieldGroup>
      {live && (years.length > 1 || period) && (
        <InlineGroup role="group" aria-label="按成交年份筛选">
          {["", ...years].map(year => (
            <Button key={year} size="sm" variant={period === year ? "secondary" : "ghost"}
              aria-pressed={period === year} onClick={() => setPeriod(year)}>
              {year ? year + " 年" : "全部日期"}
            </Button>
          ))}
        </InlineGroup>
      )}
      <InlineGroup justify="between">
        <div className="flex flex-wrap gap-x-3 gap-y-1 text-sm text-muted-foreground tabular-nums">
          <span>共 {rows.length} 笔</span>
          <span>成交额 {money(rows.reduce((sum, t) => sum + (t.price ?? 0) * t.qty, 0))} 元</span>
          <span>费用 {money(rows.reduce((sum, t) => sum + t.fee, 0))} 元</span>
        </div>
        {filtered && rows.length > 0 && <Button size="sm" variant="outline" onClick={reset}>清除筛选</Button>}
      </InlineGroup>
      {!rows.length ? (
        <EmptyState title={trades.length ? "没有符合筛选条件的记录。" : "区间内没有委托。"}
          action={filtered ? <Button variant="outline" onClick={reset}>清除筛选</Button> : undefined} />
      ) : (
        <PagedItems key={JSON.stringify([search, period, status, side])} items={rows} label={title}>
          {(visible, offset) => mobile ? (
            <ul className="divide-y" aria-label={title}>
              {visible.map((t, i) => (
                <li key={t.trade_ref ?? offset + i} className="grid gap-2 py-3 text-sm tabular-nums">
                  <InlineGroup justify="between">
                    {instrumentLink(t.symbol, t.name)}
                    <Badge variant="secondary">{showFinancing ? t.funding ?? t.side : t.side}</Badge>
                  </InlineGroup>
                  <span className="text-xs text-muted-foreground">
                    {t.day} {t.traded_at?.slice(11, 19)} · {t.status}
                  </span>
                  {executed(t) ? (
                    <strong>{t.qty} {unit(t)} × {t.price} 元</strong>
                  ) : (
                    <span>计划数量 {t.planned ?? "—"} {unit(t)}</span>
                  )}
                  <InlineGroup justify="between">
                    <span>成交额 {t.price == null ? "—" : money(t.price * t.qty)} 元</span>
                    <span>费用 {money(t.fee)} 元</span>
                  </InlineGroup>
                  {actions(t)}
                </li>
              ))}
            </ul>
          ) : (
            <Table aria-label={title} scrollLabel={title}>
              <TableColumns
                columns={[
                  "日期",
                  "证券名称与代码",
                  "明细",
                  "方向",
                  "状态",
                  "成交股 / 份",
                  "成交价（元）",
                  "成交额（元）",
                  "费用（元）",
                  ...(!live ? ["平仓盈亏（元）"] : showFinancing ? ["融资金额（元）"] : []),
                ].map((label, i) => ({ label, numeric: i >= 5, className: "whitespace-nowrap" }))}
              />
              <TableBody>
                {visible.map((t, i) => (
                  <TableRow key={offset + i}>
                    <TableCell className="whitespace-nowrap">
                      {t.day}
                      {t.traded_at && <span className="block text-xs text-muted-foreground">{t.traded_at.slice(11,19)}</span>}
                    </TableCell>
                    <TableCell>{instrumentLink(t.symbol, t.name)}</TableCell>
                    <TableCell>{actions(t)}</TableCell>
                    <TableCell>{showFinancing ? t.funding ?? t.side : t.side}</TableCell>
                    <TableCell>{t.status}</TableCell>
                    <TableCell numeric>{t.qty}</TableCell>
                    <TableCell numeric>{t.price ?? "—"}</TableCell>
                    <TableCell numeric>{t.price == null ? "—" : money(t.price * t.qty)}</TableCell>
                    <TableCell numeric>{money(t.fee)}</TableCell>
                    {(!live || showFinancing) && <TableCell numeric>
                      {live
                        ? t.financing_amount == null
                          ? "—"
                          : money(Number(t.financing_amount))
                        : amount(t.profit)}
                    </TableCell>}
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </PagedItems>
      )}
    </>
  );
}
