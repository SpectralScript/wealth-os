import { instrumentLink } from "@/features/market/instrument-link";
import { useStockLabel } from "@/features/market/stock-label";
import { PagedItems } from "@/components/ui/paged-items";
import { WorkspaceGroup } from "@/components/layout/page-layout";
import { type ReactNode, useState } from "react";
import { BookOpen, ClipboardCheck, Wallet, Activity } from "lucide-react";
import { ExpandableCard } from "@/components/layout/expandable-card";
import { FilterPanel } from "@/components/layout/filter-panel";
import { InlineGroup } from "@/components/layout/inline-group";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeading } from "@/components/ui/card";
import { FieldGroup } from "@/components/ui/field";
import { SelectField } from "@/components/ui/select-field";
import { EmptyState } from "@/components/ui/feedback-state";
import { SummaryTable } from "@/components/ui/summary-table";
import { useSession } from "@/features/auth/session-context";
import { ReviewButton } from "@/features/signals/review-button";
import { stockSymbol, weeklyCode } from "@/features/signals/context";
import { useRelations } from "@/features/signals/relations";
import { marksFor, useSignalJournal } from "@/features/signals/journal";
import { EvidenceLink } from "@/features/signals/evidence-link";
import { strategyDisplayCode } from "@/features/strategies/strategy-display";
import { formatChinaDateTime } from "@/lib/time";
import {
  grouped,
  inWindow,
  localDay,
  runLabel,
  runLink,
  track,
  tracks,
  type Center,
  type Signal,
} from "./model";
import { Go } from "./shared";

export function Signals({
  data,
  rows,
  initialSymbol,
  scan,
}: {
  data: Center;
  rows: Signal[];
  initialSymbol?: string;
  scan?: ReactNode;
}) {
  const stockLabel = useStockLabel();
  const { user } = useSession();
  const relations = useRelations();
  const journal = useSignalJournal(user?.id);
  const [symbol, setSymbol] = useState(initialSymbol ? stockSymbol(initialSymbol) : "");
  const [range, setRange] = useState(symbol ? "全部" : "当前窗口");
  const [scope, setScope] = useState("全部");
  const [category, setCategory] = useState("全部");
  const [status, setStatus] = useState("全部");
  const reset = () => {
    setSymbol("");
    setRange("当前窗口");
    setScope("全部");
    setCategory("全部");
    setStatus("全部");
  };
  function visible(row: Signal) {
    if (symbol && row.symbol !== symbol) return false;
    if (scope !== "全部" && scope !== row.scope) return false;
    if (range !== "当前窗口") return range === "全部" || range === row.day;
    if (!inWindow(row, data.as_of)) return false;
    if (track(row) !== "观察") return true;
    const mark = marksFor(journal.marks, {
      code: weeklyCode,
      symbol: row.symbol,
      day: row.day,
      batch: row.generated ?? "",
      stage: row.side,
      version: row.version,
    });
    return mark.pending && (mark.following || Boolean(relations.tags(row.symbol)));
  }
  const sections = tracks
    .filter((t) => category === "全部" || t === category)
    .map((t) => ({
      title: t,
      groups: grouped(rows, (r) => track(r) === t && visible(r)).filter(
        (g) =>
          status === "全部" ||
          (status === "冲突"
            ? g.conflict
            : status === "范围差异"
              ? g.divergence
              : g.items.some((r) => r.blocked)),
      ),
    }));
  const total = sections.reduce((n, s) => n + s.groups.length, 0);
  const displayed = new Set(sections.flatMap((section) => section.groups.flatMap((g) => g.items)));
  const hidden = new Map<string, number>();
  for (const r of rows) if (!displayed.has(r)) hidden.set(r.symbol, (hidden.get(r.symbol) ?? 0) + 1);
  const blocked = symbol ? [] : data.runs.filter((r) => r.error || r.paused);
  return (
    <>
      <WorkspaceGroup aria-label="信号筛选与分类">
        {scan}
        <FilterPanel
          summary={localDay(data.as_of) + " · " + total + " 个分类标的"}
          onReset={reset}
          active={[
            symbol || "全部",
            scope,
            category,
            status,
            range === "当前窗口" ? "全部" : range === "全部" ? "全部时间" : range,
          ].filter((s) => s !== "全部")}
        >
          {symbol && (
            <InlineGroup>
              <strong>当前标的 {instrumentLink(symbol)}</strong>
              <Button size="sm" variant="outline" onClick={() => setSymbol("")}>
                清除标的
              </Button>
            </InlineGroup>
          )}
          <FieldGroup layout="filters" className="lg:grid-cols-2 xl:grid-cols-4">
            {(
              [
                [
                  "时间范围",
                  range,
                  setRange,
                  [
                    "当前窗口",
                    "全部",
                    ...rows
                      .map((r) => r.day)
                      .sort()
                      .reverse(),
                  ],
                ],
                ["分类", category, setCategory, ["全部", ...tracks]],
                ["来源或组合", scope, setScope, ["全部", ...rows.map((r) => r.scope)]],
                ["核对重点", status, setStatus, ["全部", "冲突", "范围差异", "不可用"]],
              ] as const
            ).map(([label, value, set, choices]) => (
              <SelectField
                key={label}
                label={label}
                value={value}
                onChange={set}
                options={[...new Set(choices)].map((v) => ({ value: v, label: v }))}
              />
            ))}
          </FieldGroup>
          <p className="text-xs leading-5 text-muted-foreground">
            北京时间。当前窗口包含待执行计划、今日变更的研究和今日相关的未读周线观察。观察限自选、持仓或个人跟踪。全部范围含失效计划与未结研究，同日出现不代表独立确认。
          </p>
          {relations.pending && <p role="status">核对自选和持仓中…</p>}
          {relations.failed && (
            <Button variant="outline" size="sm" onClick={relations.retry}>
              自选或持仓读取不完整，重试
            </Button>
          )}
        </FilterPanel>
        {journal.failed && <p role="status">本机跟踪记录读取失败</p>}
        {blocked.length > 0 && (
          <Card density="compact">
            <CardHeading title="需核对的运行实例" level={2} />
            <CardContent layout="stack">
              <PagedItems items={blocked} size={4} label="需核对的运行实例">
                {(visibleItems) =>
                  visibleItems.map((r) => (
                    <InlineGroup key={r.mode + r.id + r.strategy} justify="between">
                      <span role="status" className="min-w-0 break-words text-sm">
                        {r.strategy} · {runLabel(r)} · {r.error || "已暂停"}
                      </span>
                      <Go href={runLink(r)}>核对实例</Go>
                    </InlineGroup>
                  ))
                }
              </PagedItems>
            </CardContent>
          </Card>
        )}
        {sections.map(({ title, groups }) => {
          if (!groups.length) return null;
          const list = (
            <CardContent layout="stack">
              <PagedItems
                items={groups}
                label={title + "信号"}
                size={category === "全部" ? 3 : 6}
                key={JSON.stringify([symbol, range, scope, category, status])}
              >
                {(visibleGroups) =>
                  visibleGroups.map((g) => (
                    <section
                      key={g.symbol}
                      className="grid min-w-0 gap-2 max-xl:border-b max-xl:pb-2 max-xl:last:border-b-0"
                    >
                      <InlineGroup>
                        <h3 className="font-semibold">{instrumentLink(g.symbol, g.items[0].name)}</h3>
                        <Badge variant={g.conflict ? "destructive" : "secondary"}>{g.status}</Badge>
                        {relations.tags(g.symbol)}
                        {g.divergence && (
                          <span className="text-sm text-warning">跨账户、组合或模式方向不同</span>
                        )}
                        {g.sharedDay && <span className="text-xs text-muted-foreground">同日出现</span>}
                        {hidden.has(g.symbol) && (
                          <Button
                            variant="outline"
                            size="sm"
                            onClick={() => {
                              reset();
                              setRange("全部");
                            }}
                          >
                            另有 {hidden.get(g.symbol)} 条关联记录，恢复全部
                          </Button>
                        )}
                      </InlineGroup>
                      <SummaryTable
                        title={stockLabel(g.symbol) + title}
                        headers={["来源", "方向或阶段", "观察日 / 更新", "计划截止", "数量", "依据", "核对"]}
                        numeric={[4]}
                        fieldSpans={[2, 2, 2, 2, 1, 3, 4]}
                        rows={g.items.map((r) => {
                          const event = {
                            day: r.day,
                            label:
                              r.version != null
                                ? r.source + " · 规则版本 " + r.version
                                : r.source + " · " + r.code,
                            batch: r.generated,
                            reason: r.reason,
                            href: r.href,
                          };
                          const related =
                            r.mode === "live" && r.account
                              ? data.decisions.filter(
                                  (d) =>
                                    d.current &&
                                    d.account === r.account &&
                                    d.symbol &&
                                    stockSymbol(d.symbol) === r.symbol &&
                                    localDay(d.at) === r.day,
                                )
                              : [];
                          return [
                            <Go key="source" href={r.href} className="xl:min-w-32">
                              {r.scope}
                              {title !== "观察" && " · " + strategyDisplayCode(r.code)}
                            </Go>,
                            r.side + (r.blocked ? " · " + r.blocked : ""),
                            <span key="day" className="block whitespace-nowrap">
                              {r.day}
                              {(r.updated || r.generated) && (
                                <small className="block text-muted-foreground">
                                  {formatChinaDateTime(r.updated || r.generated)}
                                </small>
                              )}
                            </span>,
                            r.due && (
                              <span key="due" className="block xl:min-w-32">
                                {r.due} 09:25
                              </span>
                            ),
                            r.qty,
                            <span key="reason" className="block break-words xl:min-w-48">
                              {r.reason}
                            </span>,
                            <InlineGroup key="verify" className="xl:min-w-44">
                              <ReviewButton
                                symbol={r.symbol}
                                name={r.name}
                                event={event}
                                onOpen={
                                  title === "观察"
                                    ? () => {
                                        const entry = {
                                          code: weeklyCode,
                                          symbol: r.symbol,
                                          stage: r.side,
                                          day: r.day,
                                          batch: r.generated ?? "",
                                          version: r.version,
                                        };
                                        if (marksFor(journal.marks, entry).pending)
                                          journal.mark(entry, "read");
                                      }
                                    : undefined
                                }
                              />
                              {!r.blocked && title !== "研究" && (
                                <EvidenceLink symbol={r.symbol} event={event} />
                              )}
                              {related.map((d) => (
                                <Go
                                  key={d.id}
                                  href={
                                    "/reviews/decisions?" +
                                    new URLSearchParams({
                                      portfolio: d.portfolio,
                                      account: d.account,
                                      decision: d.id,
                                    })
                                  }
                                >
                                  同日同账户决策 · {d.name}
                                </Go>
                              ))}
                            </InlineGroup>,
                          ];
                        })}
                      />
                    </section>
                  ))
                }
              </PagedItems>
            </CardContent>
          );
          return (
            <Card key={title}>
              <CardHeading level={2} title={title + " · " + groups.length + " 个标的"} />
              {list}
            </Card>
          );
        })}
        {!total && !relations.pending && (
          <EmptyState
            title="当前范围没有匹配的记录"
            action={
              <Button
                variant="outline"
                onClick={() => {
                  reset();
                  setRange("全部");
                }}
              >
                查看全部范围
              </Button>
            }
          />
        )}
      </WorkspaceGroup>
      <WorkspaceGroup aria-label="运行检查与后续操作">
        {data.runs.length > 0 && (
          <ExpandableCard
            title="运行检查"
            action="运行明细"
            description={`共 ${data.runs.length} 个实例 · 暂停或异常 ${data.runs.filter((r) => r.paused || r.error).length} 个 · 已过期 ${data.runs.filter((r) => r.expired).length} 个`}
          >
            <CardContent>
              <SummaryTable
                title="运行检查"
                headers={["实例", "策略", "状态与未执行原因"]}
                rows={data.runs.map((r) => [
                  <Go key={r.id} href={runLink(r)}>
                    {runLabel(r)}
                  </Go>,
                  <span key="strategy" className="whitespace-nowrap">
                    {r.strategy}
                  </span>,
                  r.error || (r.paused ? "暂停" : r.expired ? "已过期" : r.reason),
                ])}
              />
            </CardContent>
          </ExpandableCard>
        )}
        <Card density="compact">
          <CardContent>
            <InlineGroup
              role="group"
              aria-label="信号后续操作"
              className="max-sm:grid max-sm:grid-cols-2 max-sm:[&>a]:w-full"
            >
              <Go href="/research/daily">
                <BookOpen aria-hidden />
                继续研究
              </Go>
              <Go href="/decisions/proposals">
                <ClipboardCheck aria-hidden />
                人工决策
              </Go>
              <Go href="/portfolio/accounts">
                <Wallet aria-hidden />
                核对持仓
              </Go>
              <Go href="/market/anomalies">
                <Activity aria-hidden />
                异动监测
              </Go>
            </InlineGroup>
          </CardContent>
        </Card>
      </WorkspaceGroup>
    </>
  );
}
