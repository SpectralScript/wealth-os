"use client";
import { instrumentLink } from "@/features/market/instrument-link";
import { resonanceSeries } from "@/features/resonance/model";
import { WorkspaceGroup } from "@/components/layout/page-layout";
import { InlineGroup } from "@/components/layout/inline-group";
import { PageSectionLinks } from "@/components/layout/page-section-links";
import { ChevronDown, RefreshCw, Search, Star } from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import { type ReactNode, useRef, useState } from "react";
import { FilterPanel } from "@/components/layout/filter-panel";
import { WorkspacePage } from "@/components/layout/workspace-page";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldLabel, FieldGroup } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { SelectField } from "@/components/ui/select-field";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { LoginRequiredState } from "@/features/auth/login-required-state";
import { useSession } from "@/features/auth/session-context";
import { boardPath, boards, strategyProductLabels } from "@/features/strategies/strategy-board-config";
import { strategyDisplayCode } from "@/features/strategies/strategy-display";
import { familyShortLabels } from "@/features/strategies/strategy-evidence-labels";
import { getJson } from "@/lib/api/core";
import { formatChinaDateTime } from "@/lib/time";
import type { OpenApiSchemas } from "@/types/openapi.generated";
import { type Center, type Signal, sections, path, opinions, runLabel, runLink } from "./model";
import { SummaryTable } from "@/components/ui/summary-table";
import { Go } from "./shared";
import { Signals } from "./signal-inbox";
import { Portfolios } from "./portfolios";

type Props = { section: (typeof sections)[number]; id?: string; code?: string; symbol?: string };
export function StrategyCenter(props: Props) {
  const { user, accessToken, status } = useSession();
  if (status === "loading") return <LoadingState>正在恢复登录状态</LoadingState>;
  if (!user || !accessToken) return <LoginRequiredState>登录后查看本人策略。</LoginRequiredState>;
  return (
    <Workspace
      key={user.id}
      {...props}
      token={accessToken}
      owner={user.id}
      write={user.roles.some((r) => ["admin", "trader"].includes(r))}
    />
  );
}
function Workspace({
  section,
  symbol,
  id,
  code,
  token,
  owner,
  write,
}: Props & { token: string; owner: string; write: boolean }) {
  const query = useQuery({
    queryKey: ["strategy-center", owner],
    queryFn: ({ signal }) => getJson<Center>(path, token, signal),
    refetchInterval: 60000,
  });
  const weekly = useQuery({
    queryKey: ["strategy-weekly", owner],
    queryFn: ({ signal }) =>
      getJson<OpenApiSchemas["MarketAnomaliesRead"]>(path + "/weekly/snapshot", token, signal),
    enabled: ["signals", "catalog"].includes(section.key),
    staleTime: 60000,
    refetchInterval: 120000,
  });
  const data = query.data;
  if (query.isError || !data)
    return (
      <WorkspacePage title={section.label}>
        {query.isError ? (
          <ApiErrorAlert error={query.error} onRetry={() => void query.refetch()} />
        ) : (
          <LoadingState>正在读取策略目录</LoadingState>
        )}
      </WorkspacePage>
    );
  const rows = opinions(data, weekly.isError ? undefined : weekly.data);
  const scan = (
    <>
      {weekly.isEnabled &&
        (!weekly.data ||
          weekly.data.status !== "ready" ||
          !weekly.data.rules.some((r) => r.code === "weekly_uptrend_pullback") ||
          weekly.isError) && (
          <Card density="compact">
            <CardContent>
              <InlineGroup justify="between">
                <span className="text-sm text-muted-foreground" role="status">
                  {weekly.isLoading
                    ? "正在读取周线观察"
                    : weekly.isError
                      ? "周线观察读取失败，请刷新重试"
                      : weekly.data?.weekly_pullback_valuation_status &&
                          weekly.data.weekly_pullback_valuation_status !== "ok"
                        ? "周线稳涨回踩的当日估值不可用"
                        : "周线稳涨回踩扫描不完整，请核对覆盖范围"}
                </span>
                <Go href="/market/anomalies?signal=weekly">查看扫描</Go>
              </InlineGroup>
            </CardContent>
          </Card>
        )}
      {section.key === "signals" &&
        weekly.isSuccess &&
        weekly.data.status === "ready" &&
        weekly.data.rules.some((r) => r.code === "weekly_uptrend_pullback") && (
          <Card density="compact">
            <CardContent>
              <InlineGroup justify="between">
                <span className="text-sm text-muted-foreground">
                  <strong className="mr-2 text-foreground">周线稳涨回踩</strong>
                  {weekly.data.trade_date} · 全市场命中 {weekly.data.items?.length ?? 0} 只
                  {weekly.data.stock_weekly_pullback_analyzed != null &&
                    " · 分析 " + weekly.data.stock_weekly_pullback_analyzed + " 只"}
                </span>
                <Go href="/market/anomalies?signal=weekly">查看周线扫描</Go>
              </InlineGroup>
            </CardContent>
          </Card>
        )}
    </>
  );
  return (
    <WorkspacePage
      title={section.label}
      description={"截至 " + formatChinaDateTime(data.as_of)}
      actions={
        <Button
          variant="outline"
          onClick={() => {
            void query.refetch();
            if (weekly.isEnabled) void weekly.refetch();
          }}
          disabled={query.isFetching}
        >
          <RefreshCw aria-hidden />
          刷新
        </Button>
      }
    >
      {section.key === "catalog" ? (
        <Catalog scan={scan} owner={owner} data={data} rows={rows} initial={code} />
      ) : section.key === "signals" ? (
        <Signals scan={scan} data={data} rows={rows} initialSymbol={symbol} />
      ) : (
        <Portfolios {...{ data, id, code, owner, token, write }} validation={section.key === "validation"} />
      )}
    </WorkspacePage>
  );
}

function Catalog({
  scan,
  data,
  rows,
  initial,
  owner,
}: {
  owner: string;
  data: Center;
  rows: Signal[];
  scan: ReactNode;
  initial?: string;
}) {
  const storage = "wealth-os:strategies:" + owner;
  const [pinned, setPinned] = useState<string[]>(() => {
    try {
      const raw = JSON.parse(localStorage.getItem(storage) ?? "[]");
      return Array.isArray(raw) ? raw : [];
    } catch {
      return [];
    }
  });
  function togglePinned(code: string) {
    const next = pinned.includes(code) ? pinned.filter((item) => item !== code) : [...pinned, code];
    setPinned(next);
    try {
      localStorage.setItem(storage, JSON.stringify(next));
    } catch {
      // 无本地存储时仅保留当前会话。
    }
  }
  const [open, setOpen] = useState<string[]>([]);
  const [filter, setFilter] = useState("全部");
  const [search, setSearch] = useState("");
  const [selected, setSelected] = useState(initial);
  const trigger = useRef<HTMLButtonElement | null>(null);
  const heading = useRef<HTMLHeadingElement | null>(null);

  function focusItem(element: HTMLElement | null) {
    element?.focus({ preventScroll: true });
    element?.scrollIntoView?.({ block: "center" });
  }
  const items = [
    ...Object.entries(data.benchmarks).map(([code, title]) => ({
      code,
      title,
      group: resonanceSeries,
      cycle: "A 股 · 每日收盘",
      rule: "按冻结基准筛选，回放按次日开盘价撮合。" + (code.startsWith("F") ? "涉及模拟融资。" : "使用现金。"),
      href: "/strategies/portfolios?code=" + encodeURIComponent(code),
      capability: "组合研究",
    })),
    {
      code: "周线",
      title: "周线稳涨回踩",
      group: "形态观察",
      cycle: "A 股 · 周线与日线",
      rule: "核对完整周线、回踩阶段与估值覆盖。尚未开放组合执行。",
      href: "/market/anomalies?signal=weekly",
      capability: "观察",
    },
    ...data.boards.map((b) => ({
      code: b.code,
      title: b.title,
      group: familyShortLabels[b.family],
      cycle:
        strategyProductLabels[b.product ?? "stock"] +
        " · " +
        (b.horizon_sessions?.join("–") ? b.horizon_sessions.join("–") + " 日" : (b.horizon ?? "按研究计划")),
      rule: boards[b.code].purpose + " " + boards[b.code].risk,
      href: boardPath(b.code),
      capability: "研究与人工确认",
    })),
    {
      code: "主观",
      title: "自主研究与持仓",
      group: "主观投资",
      cycle: "按研究计划",
      rule: "依据研究假设、反证与正式决定跟踪。实际持仓以确认账本的方法归属为准。",
      href: "/research/daily",
      capability: "研究、纸面对照、人工决策",
    },
    ...data.versions.map((v) => ({
      code: v.id,
      title: v.name + " · " + v.version,
      group: "登记版本",
      cycle: "按制品约定",
      rule: (v.enabled ? "已启用" : "已停用") + " · " + v.artifact,
      href: "/quant/strategies",
      capability: "按申请核验",
    })),
  ];
  const current = items.find((i) => i.code === selected);
  const runs = data.runs.filter((r) => r.strategy === selected);
  const matches = rows.filter((r) => r.code === selected || (selected === "主观" && r.source === "主观研究"));
  const visible = items.filter(
    (i) =>
      [i.code, strategyDisplayCode(i.code), i.title, i.group]
        .join(" ")
        .toLowerCase()
        .includes(search.trim().toLowerCase()) &&
      (filter === "全部" ||
        (filter === "自选" && pinned.includes(i.code)) ||
        (filter === "研究中" && data.research.some((r) => r.code === i.code)) ||
        i.group === filter ||
        data.runs.some(
          (r) =>
            r.strategy === i.code &&
            filter === "实盘跟踪",
        )),
  );
  return (
    <>
      <WorkspaceGroup className={current ? "hidden" : undefined} aria-label="策略筛选与扫描">
        {scan}
        <FilterPanel
          summary={`显示 ${visible.length} 项，共 ${items.length} 项`}
          active={[search.trim(), filter === "全部" ? "" : filter].filter(Boolean)}
          onReset={() => {
            setFilter("全部");
            setSearch("");
          }}
        >
          <FieldGroup layout="search" className="sm:grid-cols-2 sm:gap-6">
            <Field>
              <FieldLabel htmlFor="find">搜索编号、方法或版本</FieldLabel>
              <div className="relative">
                <Search
                  aria-hidden
                  className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground"
                />
                <Input
                  id="find"
                  className="pl-9"
                  type="search"
                  placeholder="请输入编号、方法或版本"
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                />
              </div>
            </Field>
            <SelectField
              label="运行状态或分类"
              value={filter}
              onChange={setFilter}
              options={Array.from(
                new Set(["全部", "自选", "研究中", "实盘跟踪", ...items.map((i) => i.group)]),
              ).map((value) => ({ value, label: value }))}
            />
          </FieldGroup>
        </FilterPanel>
      </WorkspaceGroup>
      {current && (
        <Card key={selected}>
          <CardHeader layout="toolbar">
            <div className="grid min-w-0 gap-1">
              <CardTitle ref={heading} tabIndex={-1}>
                {current.group === "登记版本" ? "" : strategyDisplayCode(current.code) + " · "}{current.title}
              </CardTitle>
              <CardDescription>
                {current.group} · {current.cycle}
              </CardDescription>
            </div>
            <Button
              variant="outline"
              size="sm"
              onClick={() => {
                setSelected(undefined);
                const target = trigger.current;
                requestAnimationFrame(() =>
                  focusItem(target?.isConnected ? target : document.getElementById("find")),
                );
              }}
            >
              返回列表
            </Button>
          </CardHeader>
          <CardContent>
            <Tabs defaultValue="概览">
              <TabsList level={2}>
                {["概览", "规则与版本", "信号与持仓", "验证", "运行与复盘"].map((t) => (
                  <TabsTrigger key={t} value={t}>
                    {t}
                  </TabsTrigger>
                ))}
              </TabsList>
              <TabsContent value="概览">
                <Button variant="outline" size="sm" onClick={() => togglePinned(current.code)}>
                  {pinned.includes(current.code) ? "移出自选" : "加入自选"}
                </Button>
                {current.capability} · {runs.length} 个运行实例 <Go href={current.href}>打开原始记录</Go>
                {data.benchmarks[current.code] && (
                  <Go href={"/strategies/portfolios?code=" + encodeURIComponent(current.code)}>加入组合草稿</Go>
                )}
              </TabsContent>
              <TabsContent value="规则与版本" className="break-all">
                {data.registry
                  ?.filter((m) => m.code === current.code)
                  .map((m) => (
                    <p key={m.code}>
                      {m.selection} · {m.allocation} · 共用{resonanceSeries}候选来源
                    </p>
                  ))}
                {current.rule}
                <Go href={current.href}>核对规则</Go>
              </TabsContent>
              <TabsContent value="信号与持仓">
                <SummaryTable
                  title="原始意见"
                  headers={["证券", "来源", "观察日", "意见"]}
                  rows={matches.map((m) => [instrumentLink(m.symbol), m.scope, m.day, m.blocked || m.side])}
                />
                <SummaryTable
                  title="成员持仓"
                  headers={["实例", "证券", "数量"]}
                  numeric={[2]}
                  rows={runs.flatMap((r) => r.positions.map((p) => [runLabel(r), instrumentLink(p.symbol), p.qty]))}
                />
              </TabsContent>
              <TabsContent value="验证">
                <Go href={current.href}>
                  查看验证依据
                </Go>
                <Go href="/strategies/validation">对照报告</Go>
              </TabsContent>
              <TabsContent value="运行与复盘">
                {runs.length ? (
                  runs.map((r) => (
                    <Go key={r.id} href={runLink(r)}>
                      {runLabel(r)} · {r.error || r.reason || "查看记录"}
                    </Go>
                  ))
                ) : (
                  <Go href={current.href}>查看来源与历史</Go>
                )}
              </TabsContent>
            </Tabs>
          </CardContent>
        </Card>
      )}
      <WorkspaceGroup className={current ? "hidden" : undefined} aria-label="策略分组与研究工具">
        {!visible.length && <EmptyState title="没有匹配的策略">可修改关键词或重置筛选。</EmptyState>}
        {Array.from(new Set(visible.map((i) => i.group))).map((group) => {
          const entries = visible.filter((i) => i.group === group);
          const sharedCycle = entries.every((item) => item.cycle === entries[0].cycle);
          const sharedCapability = entries.every((item) => item.capability === entries[0].capability);
          const showCapital =
            group === resonanceSeries && entries.some((item) => data.registry?.some((rule) => rule.code === item.code));
          const expanded =
            filter !== "全部" ||
            !!search ||
            open.includes(group) ||
            (group === resonanceSeries && !open.includes("收起共振"));
          const active = entries.filter(
            (i) => pinned.includes(i.code) || data.runs.some((r) => r.strategy === i.code),
          );
          return (
            <Card key={group}>
              <CardHeader className="p-0">
                <CardTitle asChild>
                  <h2>
                    <Button
                      className="h-auto min-h-14 xl:min-h-16 w-full justify-start gap-3 whitespace-normal rounded-lg px-[var(--panel-inset)] text-left text-base font-semibold disabled:opacity-100"
                      variant="ghost"
                      aria-expanded={expanded}
                      disabled={filter !== "全部" || !!search}
                      onClick={() =>
                        setOpen((prev) =>
                          group === resonanceSeries
                            ? expanded
                              ? [...prev, "收起共振"]
                              : prev.filter((c) => c !== "收起共振")
                            : expanded
                              ? prev.filter((c) => c !== group)
                              : [...prev, group],
                        )
                      }
                    >
                      {group}
                      <span className="text-sm font-normal tabular-nums text-muted-foreground">
                        {entries.length} 项
                      </span>
                      {(sharedCycle || sharedCapability) && (
                        <span className="hidden text-sm font-normal text-muted-foreground lg:inline">
                          {[sharedCycle && entries[0].cycle, sharedCapability && entries[0].capability]
                            .filter(Boolean)
                            .join("　/　")}
                        </span>
                      )}
                      {filter === "全部" && !search && (
                        <ChevronDown aria-hidden className={expanded ? "ml-auto rotate-180" : "ml-auto"} />
                      )}
                    </Button>
                  </h2>
                </CardTitle>
              </CardHeader>
              {(expanded || active.length > 0) && (
                <CardContent className="pt-0">
                  <SummaryTable
                    compact
                    title={group}
                    mobileColumns={3}
                    headers={[
                      "方法与版本",
                      "运行与检查",
                      "最近信号",
                      ...(sharedCycle ? [] : ["适用范围与节奏"]),
                      ...(sharedCapability ? [] : ["能力"]),
                      ...(showCapital ? ["资金方式"] : []),
                    ]}
                    rows={(expanded ? entries : active).map((i) => {
                      const active = data.runs.filter((r) => r.strategy === i.code);
                      const rule = data.registry?.find((entry) => entry.code === i.code);
                      const saved = pinned.includes(i.code);
                      return [
                        <div key={i.code} className="flex items-center gap-2">
                          <Button
                            variant="ghost"
                            size="icon"
                            className="hidden size-8 shrink-0 text-muted-foreground hover:text-primary lg:inline-flex"
                            aria-label={`${saved ? "移出自选" : "加入自选"} · ${i.title}`}
                            aria-pressed={saved}
                            onClick={() => togglePinned(i.code)}
                          >
                            <Star aria-hidden className={saved ? "fill-current text-primary" : undefined} />
                          </Button>
                          <Button
                            className="h-auto justify-start whitespace-normal px-0 py-0 text-left font-semibold max-lg:min-h-10"
                            variant={selected === i.code ? "secondary" : "link"}
                            onClick={(event) => {
                              trigger.current = event.currentTarget;
                              setSelected(i.code);
                              requestAnimationFrame(() => focusItem(heading.current));
                            }}
                          >
                            {i.group === "登记版本" ? "" : strategyDisplayCode(i.code) + " · "}
                            {i.title}
                          </Button>
                        </div>,
                        active
                          .map(
                            (r) => r.error || (r.paused ? "暂停" : runLabel(r) + " " + (r.due ?? "等待收盘")),
                          )
                          .join("、") ||
                          (data.benchmarks[i.code] ? (
                            <Badge key="idle" variant="secondary">
                              研究中
                            </Badge>
                          ) : (
                            "—"
                          )),
                        rows
                          .filter((r) => r.code === i.code)
                          .map((r) => r.day)
                          .sort()
                          .at(-1),
                        ...(sharedCycle ? [] : [i.cycle]),
                        ...(sharedCapability ? [] : [i.capability]),
                        ...(showCapital ? [rule ? (rule.financing ? "可融资" : "现金") : "—"] : []),
                      ];
                    })}
                  />
                </CardContent>
              )}
            </Card>
          );
        })}
        <PageSectionLinks
          label="研究工具"
          items={[
            { href: "/quant/routing", label: "市场路由" },
            { href: "/research/predictions", label: "预测研究" },
            { href: "/quant/factors", label: "因子目录" },
            { href: "/quant/strategies", label: "登记版本" },
          ]}
        />
      </WorkspaceGroup>
    </>
  );
}
