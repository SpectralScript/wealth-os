import { instrumentLink } from "@/features/market/instrument-link";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { FactGrid } from "@/components/ui/fact-grid";
import { InlineGroup } from "@/components/layout/inline-group";
import { Button } from "@/components/ui/button";
import { DatePicker } from "@/components/ui/date-picker";
import type { Ledger } from "./replay-ledger";
import { money, signed, usesFinancing } from "./model";

export function SessionReview({
  run,
  value,
  select,
}: {
  run: Ledger;
  value: string;
  select: (day: string) => void;
}) {
  const financing = usesFinancing(run);
  const days = run.days;
  const i = value
    ? Math.max(
        0,
        days.findLastIndex((d) => d.day <= value),
      )
    : days.length - 1;
  const current = days[i];
  if (!current) return null;
  const fills = run.fills.filter((f) => f.day === current.day);
  const previous = days[i - 1]?.equity ?? run.capital;
  const signalBefore = days
    .slice(0, Math.max(0, i))
    .reverse()
    .find((d) => d.signals.length);
  const signalAfter = days.slice(i + 1).find((d) => d.signals.length);
  return (
    <section className="grid min-w-0 gap-3 rounded-lg border bg-muted/20 p-3">
      <InlineGroup justify="between">
        <div>
          <h3 className="text-sm font-semibold">逐日复盘</h3>
          <p role="status" className="text-sm text-muted-foreground">
            第 {i + 1} / {days.length} 个交易日
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-1">
          <Button variant="outline" size="sm" disabled={!i} onClick={() => select(days[0].day)}>
            起点
          </Button>
          <Button
            variant="outline"
            size="sm"
            disabled={!signalBefore}
            onClick={() => signalBefore && select(signalBefore.day)}
          >
            上一信号日
          </Button>
          <Button
            variant="outline"
            size="icon"
            aria-label="前一交易日"
            disabled={i <= 0}
            onClick={() => select(days[i - 1].day)}
          >
            <ChevronLeft />
          </Button>
          <div>
            <DatePicker
              aria-label="复盘交易日"
              minDate={days[0].day}
              maxDate={days.at(-1)!.day}
              value={current.day}
              onChange={select}
            />
          </div>
          <Button
            variant="outline"
            size="icon"
            aria-label="后一交易日"
            disabled={i >= days.length - 1}
            onClick={() => select(days[i + 1].day)}
          >
            <ChevronRight />
          </Button>
          <Button
            variant="outline"
            size="sm"
            disabled={!signalAfter}
            onClick={() => signalAfter && select(signalAfter.day)}
          >
            下一信号日
          </Button>
          <Button
            variant="outline"
            size="sm"
            disabled={i === days.length - 1}
            onClick={() => select(days[days.length - 1].day)}
          >
            终点
          </Button>
        </div>
      </InlineGroup>
      <FactGrid columns={financing ? 4 : 3} className="gap-3">
        {[
          ["收盘权益", money(current.equity)],
          ["单日收益", signed(current.equity / previous - 1)],
          ["现金", money(current.cash)],
          ...(financing ? [["融资本金", money(current.debt)]] : []),
        ].map(([k, v]) => (
          <div key={k}>
            <dt className="text-xs text-muted-foreground">
              {k}（{k === "单日收益" ? "%" : "元"}）
            </dt>
            <dd className="font-medium tabular-nums">{v}</dd>
          </div>
        ))}
      </FactGrid>
      <FactGrid columns={3} className="gap-2 text-sm">
        {(
          [
            [
              "当日委托",
              fills.map((f) => (
                <>
                  {f.funding ?? f.side} {instrumentLink(f.symbol, f.name)} · {f.qty} 股 / 份 ·{" "}
                  {f.price ? money(f.price) + " 元" : f.status}
                </>
              )),
            ],
            [
              "收盘持仓",
              (current.positions ?? []).map((p) => (
                <>
                  {instrumentLink(p.symbol, p.name)} · {p.qty} 股 / 份 · {money(p.close)} 元
                </>
              )),
            ],
            [
              "收盘计划",
              current.signals.map((s) => (
                <>
                  {s.funding ?? s.side} {instrumentLink(s.symbol, s.name)} · {s.qty} 股 / 份 · {s.reason}
                </>
              )),
            ],
          ] as const
        ).map(([k, rows]) => (
          <div key={String(k)}>
            <dt className="mb-1 font-medium">{k}</dt>
            <dd className="grid gap-1 text-xs text-muted-foreground">
              {rows.length
                ? rows.map((r, i) => <span key={i}>{r}</span>)
                : k === "收盘持仓" && !current.positions
                  ? "未提供逐笔持仓"
                  : "无"}
            </dd>
          </div>
        ))}
      </FactGrid>
      <p className="text-xs text-muted-foreground">
        点击对照图或选择日期可查看当日记录，休市日取前一交易日。区间末日计划不计为当日成交。
      </p>
    </section>
  );
}
