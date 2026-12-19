import { strategySearchTerms } from "./strategy-label";
import { LiveProject, projectRows, type OpenProject } from "./live-project";
import { FieldGroup } from "@/components/ui/field";
import { InputField } from "@/components/ui/input-field";
import { ArrowDownLeft, ArrowUpRight, CirclePause, ClipboardCheck, ClockAlert, Clock3, RefreshCw, Layers3 } from "lucide-react";
import { PagedItems } from "@/components/ui/paged-items";
import { EmptyState } from "@/components/ui/feedback-state";
import { usePlanClock } from "./use-plan-clock";
import { planOpensAt, signalStatus, signalLabels } from "./model";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeading } from "@/components/ui/card";
import type { Summary, Workspace } from "./model";

export function livePlan(r: Summary) {
  if (r.paused) return { label: "已暂停", order: 6 };
  const status = signalStatus(r);
  if (status && !status.partial) {
    return { label: signalLabels[status.kind], order: { review: 1, waiting: 7, calculating: 8 }[status.kind] };
  }
  if (!r.due) return { label: "等待盘后", order: 4 };
  if (r.expired && r.count) return { label: "计划已过期", order: 3 };
  if (!r.count && r.skipped) return { label: "本次已跳过", order: 5 };
  if (r.sells && r.buys) return { label: `卖出 ${r.sells} 只 · 买入 ${r.buys} 只`, order: 0 };
  if (r.sells) return { label: "卖出 " + r.sells + " 只", order: 0 };
  if (r.buys) return { label: "买入 " + r.buys + " 只", order: 2 };
  return { label: r.holdings ? "继续持有" : "等待机会", order: 5 };
}

export function LiveOverview({
  runs,
  accounts,
  selected,
  select,
  filter,
  setFilter,
}: {
  filter: { search: string; status: string };
  setFilter: (next: typeof filter) => void;
  runs: Summary[];
  accounts: Workspace["accounts"];
  selected?: string;
  select: OpenProject;
}) {
  const now = Date.now();
  const cutoffs = runs.flatMap((r) => (r.due && !r.expired ? [planOpensAt(r.due)] : []));
  usePlanClock(Math.min(...cutoffs.filter((time) => time > now)));
  const plans = runs
    .map((run) => (run.due && now >= planOpensAt(run.due) ? { ...run, expired: true } : run))
    .map((r) => ({ r, rows: projectRows(r), ...livePlan(r) }))
    .sort((a, b) => a.order - b.order);
  const maxReturn = plans.reduce(
    (max, { rows }) =>
      rows.reduce((limit, row) => (row.nav == null ? limit : Math.max(limit, Math.abs(row.nav - 1))), max),
    0.01,
  );
  const scale = Math.ceil(maxReturn * 100) / 100;
  const accountNames = new Map(accounts.map((a) => [a.id, a.name]));
  const needle = filter.search.trim().toLowerCase();
  const matches = plans.filter(({ r }) => {
    const account = accountNames.get(r.account_id ?? "") ?? "";
    return !needle || [account, strategySearchTerms(r.strategy)].some((v) => v.toLowerCase().includes(needle));
  });
  const groups = [
    { id: "all", label: "全部计划", icon: Layers3, items: matches },
    { id: "0", label: "待卖出", icon: ArrowUpRight, items: matches.filter((p) => p.order === 0) },
    {
      id: "buy",
      label: "待买入",
      icon: ArrowDownLeft,
      items: matches.filter((p) => (p.order === 0 || p.order === 2) && p.r.buys),
    },
    { id: "1", label: "待核对", icon: ClipboardCheck, items: matches.filter((p) => p.order === 1) },
    { id: "7", label: "等待更新", icon: Clock3, items: matches.filter((p) => signalStatus(p.r)?.kind === "waiting") },
    { id: "8", label: "重算中", icon: RefreshCw, items: matches.filter((p) => signalStatus(p.r)?.kind === "calculating") },
    { id: "3", label: "计划已过期", icon: ClockAlert, items: matches.filter((p) => p.order === 3) },
    { id: "6", label: "已暂停", icon: CirclePause, items: matches.filter((p) => p.order === 6) },
  ];
  const active = groups.find((g) => g.id === filter.status) ?? groups[0];
  const visible = active.items;
  const clear = () => setFilter({ search: "", status: "all" });
  return (
    <Card density="compact">
      <CardHeading
        level={2}
        title="项目概览"
        actions={
          <span className="text-xs text-muted-foreground">
            金额（元）· 收益按收盘核算，扣除净入金 · 北京时间
          </span>
        }
      />
      {(plans.length > 1 || filter.search || active.id !== "all") && (
        <CardContent layout="stack" spacing="compact" className="pt-0">
          <div role="group" aria-label="按计划状态筛选" className="grid grid-cols-2 gap-2 sm:grid-cols-4 2xl:grid-cols-8">
            {groups.map(({ id, label, icon: Icon, items }) => (
              <Button
                key={id}
                variant="ghost"
                aria-pressed={active.id === id}
                className="h-auto flex-col items-start gap-1 bg-muted/50 px-3 py-2 aria-pressed:bg-accent aria-pressed:text-primary aria-pressed:ring-1 aria-pressed:ring-inset aria-pressed:ring-primary"
                onClick={() => setFilter({ ...filter, status: id })}
              >
                <span className="inline-flex items-center gap-1 text-xs">
                  <Icon aria-hidden />
                  {label}
                </span>
                <span className="text-xl font-semibold tabular-nums">{items.length}</span>
              </Button>
            ))}
          </div>
          {(plans.length > 3 || filter.search) && (
            <FieldGroup layout="toolbar" className="items-end">
              <InputField
                label="策略或账户"
                type="search"
                value={filter.search}
                fieldClassName="min-w-0 flex-1 sm:max-w-sm"
                placeholder="策略代码、名称或账户名"
                onChange={(e) => setFilter({ ...filter, search: e.target.value })}
              />
              {(filter.search || active.id !== "all") && visible.length > 0 && (
                <Button variant="outline" onClick={clear}>
                  清除筛选
                </Button>
              )}
            </FieldGroup>
          )}
        </CardContent>
      )}
      <CardContent className="border-t p-0">
        {!visible.length && (
          <EmptyState
            title="没有匹配的实盘计划"
            action={
              <Button variant="outline" onClick={clear}>
                清除筛选
              </Button>
            }
          />
        )}
        <PagedItems key={active.id + ":" + needle} items={visible} size={10} label="实盘计划">
          {(items) =>
            items.map(({ r, rows, label, order }) => (
              <LiveProject
                key={r.id}
                run={r}
                rows={rows}
                scale={scale}
                account={accountNames.get(r.account_id ?? "") ?? "暂无账户信息"}
                label={label}
                order={order}
                selected={selected === r.id}
                select={select}
              />
            ))
          }
        </PagedItems>
      </CardContent>
    </Card>
  );
}
