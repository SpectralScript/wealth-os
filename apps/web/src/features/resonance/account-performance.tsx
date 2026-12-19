import { performanceRows, type Observation } from "./performance-rows";
export { performanceRows } from "./performance-rows";
import { useState } from "react";
import { ContentLayout } from "@/components/ui/content-layout";
import { FactGrid } from "@/components/ui/fact-grid";
import { SelectField } from "@/components/ui/select-field";
import { SummaryTable } from "@/components/ui/summary-table";
import { EmptyState } from "@/components/ui/feedback-state";
import { IndexComparisonChart } from "./index-comparison";
import { ReturnCalendar } from "@/features/metrics/return-calendar";
import { money, signed } from "./model";

const initialValue = (capital: number) =>
  capital.toLocaleString("zh-CN", { minimumFractionDigits: 2, maximumFractionDigits: 4 });

export function AccountPerformance({
  days,
  capital,
  live = false,
  showFinancing = true,
  showReturn = false,
  openingFlow,
  start,
}: {
  days: Observation[];
  capital: number;
  live?: boolean;
  showFinancing?: boolean;
  showReturn?: boolean;
  openingFlow?: number;
  start?: string;
}) {
  const [view, setView] = useState(showReturn ? "gain" : "equity");
  const valid = days.filter((day) => Number.isFinite(day.equity));
  const rows = performanceRows(
    live ? valid : valid.map((d) => ({ ...d, basis: { net_flow: 0 } })),
    capital,
    live ? openingFlow : 0,
  );
  const last = rows.at(-1);
  if (!last)
    return (
      <EmptyState title="尚无收盘记录">
        {Number.isFinite(capital) ? "起始权益 " + initialValue(capital) + " 元。" : ""}
        首次收盘核算后显示走势。
      </EmptyState>
    );
  const amount = (v: number | null) => (v == null ? "—" : money(v));
  const options = [
    { value: "equity", label: "账户权益" },
    ...(rows.some((r) => r.profit != null)
      ? [
          { value: "profit", label: "累计盈亏" },
          { value: "change", label: "区间盈亏" },
        ]
      : []),
    ...(live && rows.some((r) => r.cash != null) ? [{ value: "cash", label: "可用现金" }] : []),
    ...(live && showFinancing && rows.some((r) => r.debt != null) ? [{ value: "debt", label: "融资负债" }] : []),
    ...(live && rows.some((r) => r.flow != null)
      ? [{ value: "periodFlow", label: "区间净入金" }, { value: "flow", label: "累计净入金" }]
      : []),
    ...(last.nav != null
      ? [
          { value: "gain", label: "累计收益率" },
          { value: "nav", label: "净值" },
          { value: "drawdown", label: "回撤" },
          { value: "calendar", label: "月度收益" },
        ]
      : []),
    { value: "records", label: "盈亏明细" },
  ];
  const selected = options.find((o) => o.value === view) ?? options[0];
  const key = selected.value;
  const risk = key === "drawdown";
  const months = new Map<string, number>();
  let base = 1;
  let month = "";
  if (key === "calendar")
    rows.forEach((r, i) => {
      const next = r.day.slice(0, 7);
      if (next !== month) {
        base = rows[i - 1]?.nav ?? 1;
        month = next;
      }
      if (base > 0 && r.nav != null) months.set(month, r.nav / base - 1);
    });
  return (
    <ContentLayout layout="stack">
      <FactGrid
        columns={4}
        facts={[
          { label: "起始权益（元）", value: Number.isFinite(capital) ? initialValue(capital) : "—" },
          { label: "收盘权益（元）", value: money(last.equity) },
          { label: "累计盈亏（元）", value: amount(last.profit) },
          { label: "累计收益率", value: last.nav != null ? signed(last.nav - 1) : "—" },
        ]}
      />
      <p className="text-sm text-muted-foreground">
        {live && start && <>跟踪起始日 {start} · </>}收盘记录 {rows[0].day} 至 {last.day} · 共 {rows.length}{" "}
        期。区间盈亏按相邻记录计算，首期与起始权益比较。
        {live && (
          <>
            累计净入金 {amount(last.flow)}{" "}
            元。收益率按期末出入金估算，逐期扣除净入金后复合计算。上期权益为零时，按本期净入金估算复投收益。资金记录不全时不展示累计收益率。
          </>
        )}
      </p>
      {rows.length > 1 && <SelectField label="走势与明细" value={key} onChange={setView} options={options} />}
      {key === "records" || rows.length === 1 ? (
        <SummaryTable
          title="逐期盈亏"
          headers={[
            "收盘日",
            "权益（元）",
            "区间盈亏（元）",
            "累计盈亏（元）",
            ...(live ? ["区间净入金（元）", "累计净入金（元）", "可用现金（元）", ...(showFinancing ? ["融资负债（元）"] : [])] : []),
            "净值",
            "回撤",
          ]}
          numeric={live ? [1, 2, 3, 4, 5, 6, 7, 8, 9] : [1, 2, 3, 4, 5, 6]}
          rows={[...rows]
            .reverse()
            .map((r) => [
              r.day,
              money(r.equity),
              amount(r.change),
              amount(r.profit),
              ...(live ? [amount(r.periodFlow), amount(r.flow), amount(r.cash), ...(showFinancing ? [amount(r.debt)] : [])] : []),
              r.nav?.toFixed(4) ?? "—",
              r.drawdown == null ? "—" : signed(r.drawdown),
            ])}
        />
      ) : key === "calendar" ? (
        <ReturnCalendar returns={months} />
      ) : (
        <IndexComparisonChart
          mode={key === "gain" || key === "nav" ? key : "off"}
          key={key}
          compact
          fullRange
          tradingSessions
          label={selected.label}
          range={{ start: rows[0].day, end: last.day }}
          plots={[
            {
              id: key,
              name: selected.label,
              unit: risk || key === "gain" ? "percent" : key === "nav" ? "number" : "money",
              unitLabel: key === "gain" ? "累计收益率" : risk ? "回撤" : key === "nav" ? "净值" : "元",
              chart: risk ? "area" : key === "change" || key === "periodFlow" ? "bar" : "line",
              underwater: risk,
              points: rows.map((r) => [
                r.day,
                key === "gain" ? (r.nav == null ? null : r.nav - 1) : r[key as Exclude<keyof typeof r, "day">],
              ]),
            },
          ]}
        />
      )}
    </ContentLayout>
  );
}
