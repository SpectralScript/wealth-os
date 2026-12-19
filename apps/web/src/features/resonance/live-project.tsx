import { useState } from "react";
import { IndexComparisonChart } from "./index-comparison";
import { ChevronRight, ChartNoAxesCombined, Layers3, ListChecks } from "lucide-react";
import { InlineGroup } from "@/components/layout/inline-group";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Fact, FactGrid } from "@/components/ui/fact-grid";
import { InstrumentLink } from "@/features/market/instrument-link";
import {
  signalStatus,
  signalLabels,
  usesFinancing,
  benchmarkLabel,
  executionSignals,
  matchedQuantity,
  money,
  orderLabel,
  signed,
  type Summary,
} from "./model";
import { performanceRows } from "./performance-rows";
import { SignalSchedule } from "./signal-schedule";
import { SignalTiming } from "./signal-timing";

export type OpenProject = (id: string, tab?: "account" | "positions") => void;

export function projectRows(run: Summary) {
  const overview = run.overview;
  return performanceRows(
    (overview?.closes ?? []).flatMap(([day, equity, net]) =>
      equity != null && Number.isFinite(equity)
        ? [{ day, equity, basis: { net_flow: net ?? undefined } }]
        : [],
    ),
    run.capital,
    overview?.opening_flow ?? undefined,
  );
}

type Rows = ReturnType<typeof projectRows>;
const amount = (value?: number | null) => (value == null || !Number.isFinite(value) ? "—" : money(value));
const color = (value?: number | null) => (!value ? "" : value > 0 ? "text-market-rise" : "text-market-fall");
const unit = (symbol: string) => (symbol.startsWith("5") ? "份" : "股");

function ReturnPreview({ rows, scale }: { rows: Rows; scale: number }) {
  const last = rows.at(-1);
  if (!last || last.nav == null)
    return (
      <p className="py-4 text-sm text-muted-foreground">
        {last ? "资金依据不足，收益率暂不可用" : "首次收盘核算后显示收益曲线"}
      </p>
    );
  // 列表共用零轴和收益刻度。每个点对应一个实际收盘，不补齐缺失日期。
  const points = rows.map(({ nav }, index) => ({
    x: rows.length === 1 ? 200 : 5 + (390 * index) / (rows.length - 1),
    y: 42 - (((nav ?? 1) - 1) / scale) * 36,
  }));
  const end = points[points.length - 1];
  const line = points.map(({ x, y }) => x.toFixed(2) + "," + y.toFixed(2)).join(" ");
  return (
    <figure className="grid gap-1 text-xs tabular-nums text-muted-foreground">
      <svg
        className="h-20 w-full overflow-visible text-primary"
        viewBox="0 0 400 84"
        preserveAspectRatio="none"
        role="img"
        aria-label={`累计收益率，${rows.length} 期，截至 ${last.day} 为 ${signed(last.nav - 1)}`}
      >
        <path d="M0 42H400" stroke="currentColor" strokeOpacity=".4" strokeDasharray="4 4" />
        {points.length > 1 && (
          <>
            <polygon points={"5,42 " + line + " 395,42"} fill="currentColor" fillOpacity=".08" />
            <polyline
              fill="none"
              stroke="currentColor"
              strokeWidth="2"
              strokeLinejoin="round"
              vectorEffect="non-scaling-stroke"
              points={line}
            />
          </>
        )}
        {/* 用零长度线段的圆头固定直径，避免图表横向拉伸时圆点变形。 */}
        <path
          d={`M${end.x} ${end.y}h0`}
          stroke="currentColor"
          strokeWidth="7"
          strokeLinecap="round"
          vectorEffect="non-scaling-stroke"
        />
      </svg>
      <figcaption className="flex flex-wrap justify-between gap-1">
        <span>{rows.length === 1 ? last.day + " · 仅一期收盘" : rows[0].day + " 至 " + last.day}</span>
        <span>虚线 0% · 刻度 ±{(scale * 100).toFixed(2)}%</span>
      </figcaption>
    </figure>
  );
}

export function LiveProject({
  run: r,
  rows,
  scale,
  account,
  label,
  order,
  selected,
  select,
}: {
  run: Summary;
  rows: Rows;
  scale: number;
  account: string;
  label: string;
  order: number;
  selected: boolean;
  select: OpenProject;
}) {
  const [compare, setCompare] = useState(false);
  const view = r.overview;
  const last = rows.at(-1);
  const gain = last?.nav == null ? null : last.nav - 1;
  const positions = view?.positions;
  const status = signalStatus(r);
  const plan = r.error ? (r.expired ? view?.reference_signals : undefined) : view?.signals;
  const orders = r.paused || !r.due ? [] : executionSignals(plan ?? []);
  const showOrders = orders.length > 0 && (r.expired || !status || status.partial);
  const draft = !r.expired && orders.length > 0 && r.strategy.startsWith("DIV-") && view?.checked !== true;
  const name = benchmarkLabel(r.strategy);
  const action = order === 6 ? "管理跟踪" : "查看实盘详情";
  return (
    <article
      aria-label={name}
      className={"grid min-w-0 gap-4 border-b p-4 last:border-b-0 lg:p-5 " + (selected ? "bg-accent/30" : "")}
    >
      <InlineGroup justify="between" className="flex-nowrap">
        <div className="grid min-w-0 gap-1">
          <InlineGroup>
            <h3 className="font-semibold">{name}</h3>
            <Badge variant="secondary" className={r.paused ? "" : "bg-primary/10 text-primary"}>
              {r.paused ? "已暂停" : "跟踪中"}
            </Badge>
          </InlineGroup>
          <span className="break-all text-xs text-muted-foreground">{account}</span>
        </div>
        <Button
          size="sm"
          variant="outline"
          className="shrink-0 max-sm:px-2 max-sm:[&_svg]:hidden"
          aria-label={action + " · " + r.strategy}
          onClick={() => select(r.id)}
        >
          {action}
          <ChevronRight aria-hidden />
        </Button>
      </InlineGroup>
      <div className="grid min-w-0 gap-4 xl:grid-cols-[1.15fr_1fr] xl:gap-6">
        <div className="grid min-w-0 content-start gap-3">
          <FactGrid
            columns={4}
            className="gap-x-3 gap-y-2 sm:grid-cols-2 lg:grid-cols-4 [&_dd]:text-base [&_dd]:font-semibold"
          >
            <Fact label="收盘权益">{amount(last?.equity)}</Fact>
            <Fact label="累计盈亏">
              <span className={color(last?.profit)}>
                {last?.profit != null && last.profit > 0 ? "+" : ""}
                {amount(last?.profit)}
              </span>
            </Fact>
            <Fact label="累计收益率">
              <span className={color(gain)}>{gain == null ? "—" : signed(gain)}</span>
            </Fact>
            <Fact label="最近一期盈亏">
              <span className={color(last?.change)}>
                {last?.change != null && last.change > 0 ? "+" : ""}
                {amount(last?.change)}
              </span>
            </Fact>
          </FactGrid>
          <div className="grid min-w-0 gap-1 rounded-lg bg-muted/40 px-3 py-2">
            <InlineGroup justify="between">
              <span className="inline-flex items-center gap-1 text-sm font-medium">
                <ChartNoAxesCombined className="size-4 text-primary" aria-hidden />
                累计收益率
              </span>
              <InlineGroup>
                {gain != null && rows.length > 1 && (
                  <Button size="sm" variant="outline" type="button" aria-expanded={compare}
                    onClick={() => setCompare(!compare)}>
                    {compare ? "收起对比" : "指数对比"}
                  </Button>
                )}
                <Button
                  size="sm"
                  variant="ghost"
                  className="text-primary"
                  onClick={() => select(r.id, "account")}
                >
                  账户走势
                  <ChevronRight aria-hidden />
                </Button>
              </InlineGroup>
            </InlineGroup>
            {compare && last && gain != null && rows.length > 1 ? (
              <IndexComparisonChart mode="gain" compact fullRange tradingSessions label="实盘累计收益率与指数"
                range={{ start: rows[0].day, end: last.day }}
                plots={[{
                  id: r.id, name: "实盘累计收益率", chart: "line", unit: "percent", unitLabel: "累计收益率",
                  points: rows.map(({ day, nav }) => [day, nav == null ? null : nav - 1]),
                }]} />
            ) : <ReturnPreview rows={rows} scale={scale} />}
          </div>
          <InlineGroup className="gap-x-4 gap-y-1 text-xs tabular-nums text-muted-foreground">
            <span>
              起始权益 <strong className="text-foreground">{amount(r.capital)}</strong>
            </span>
            <span>
              收盘累计净入金 <strong className="text-foreground">{amount(last?.flow)}</strong>
            </span>
            <span>
              账本可用现金 <strong className="text-foreground">{amount(view?.cash)}</strong>
            </span>
            {usesFinancing(r) && (
              <span>
                融资负债 <strong className="text-foreground">{amount(view?.debt)}</strong>
              </span>
            )}
          </InlineGroup>
        </div>
        <div className="grid min-w-0 content-start gap-3 xl:border-l xl:pl-6">
          <InlineGroup justify="between">
            <span className="inline-flex items-center gap-1 text-sm font-semibold">
              <ListChecks className="size-4 text-primary" aria-hidden />
              最新信号
            </span>
            <InlineGroup className="text-xs tabular-nums text-muted-foreground">
              {r.due && !r.paused && (showOrders || !status || status.partial) && (
                <span>
                  {r.due} {r.expired ? "开盘" : draft ? "盘前草案" : view?.checked ? (status?.kind === "waiting" ? "部分已核验" : "已核验") : "开盘"}
                </span>
              )}
              {!r.paused && <Badge variant={status?.kind === "review" ? "destructive" : "secondary"}>{label}</Badge>}
            </InlineGroup>
          </InlineGroup>
          {status && (
            <p className="text-sm text-muted-foreground [overflow-wrap:anywhere]">
              {status.partial && <strong className="text-primary">{signalLabels[status.kind]} · </strong>}
              {status.reason}
            </p>
          )}
          {r.paused ? (
            <p className="text-sm text-muted-foreground">暂停期间不生成新计划</p>
          ) : (
            showOrders && (
              <div className="grid min-w-0 gap-2 text-sm">
                {draft && <p className="text-xs font-medium text-warning">等待盘前核验，暂勿委托</p>}
                {r.expired && (
                  <p className="text-xs text-warning">
                    仅供记账参考 · 买入 {orders.filter((s) => s.side === "买入").length} 笔 · 卖出{" "}
                    {orders.filter((s) => s.side === "卖出").length} 笔
                  </p>
                )}
                {orders.slice(0, 3).map((s, i) => {
                  const filled = matchedQuantity(s, view?.trades ?? []);
                  return (
                    <InlineGroup key={i} justify="between" className="gap-y-1 max-sm:border-l-2 max-sm:pl-2">
                      <InlineGroup className="min-w-0">
                        <Badge
                          variant="outline"
                          className={s.side === "卖出" ? "text-market-fall" : "text-primary"}
                        >
                          {orderLabel(s)}
                        </Badge>
                        <InstrumentLink {...s} />
                      </InlineGroup>
                      <span className="text-xs tabular-nums">
                        {filled > 0 && <strong className="mr-1">已录 {filled} /</strong>}
                        {s.qty} {unit(s.symbol)}
                        {s.limit != null && (
                          <> · 限价 {s.limit.toFixed(s.symbol.startsWith("5") ? 3 : 2)} 元</>
                        )}
                      </span>
                    </InlineGroup>
                  );
                })}
                {orders.length > 3 && (
                  <Button
                    size="sm"
                    variant="ghost"
                    className="justify-self-start text-primary"
                    onClick={() => select(r.id)}
                  >
                    查看全部 {orders.length} 笔<ChevronRight aria-hidden />
                  </Button>
                )}
              </div>
            )
          )}
          <div className="grid min-w-0 gap-1">
            <SignalTiming run={r} />
            <SignalSchedule run={r} inline />
          </div>
        </div>
      </div>
      <InlineGroup justify="between" className="border-t pt-2">
        <InlineGroup className="min-w-0 gap-x-4 text-sm">
          <span className="inline-flex items-center gap-1 font-medium">
            <Layers3 className="size-4 text-primary" aria-hidden />
            账本持仓 {positions?.length ?? "—"}
          </span>
          {positions == null ? (
            <span className="text-muted-foreground">暂无持仓数据</span>
          ) : !positions.length ? (
            <span className="text-muted-foreground">空仓</span>
          ) : (
            positions.slice(0, 3).map((p) => (
              <span key={p.symbol} className="tabular-nums">
                <InstrumentLink {...p} /> · {p.qty} {unit(p.symbol)}
              </span>
            ))
          )}
        </InlineGroup>
        <Button size="sm" variant="ghost" className="text-primary" onClick={() => select(r.id, "positions")}>
          {positions && positions.length > 3 ? "全部持仓" : "持仓详情"}
          <ChevronRight aria-hidden />
        </Button>
      </InlineGroup>
    </article>
  );
}
