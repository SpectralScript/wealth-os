"use client";

import { useState, type ReactNode } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/feedback-state";
import { StatusPill, type StatusTone } from "@/components/ui/status-pill";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { ValueTrack } from "@/components/visualization/value-track";
import { cn } from "@/lib/utils";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import { marketV5Label } from "./market-mechanisms";
import { marketRiskTriggerNames } from "./market-monitor-client";

type Regime = OpenApiSchemas["MarketRegimeV5Read"];
type Rule = OpenApiSchemas["RegimeRuleRead"];
type BadgeState = readonly [label: string, tone: StatusTone];
export const globalRegimeCodes = ["M1", "M2", "M3", "M4", "M5", "M6"] as const;
export const localRegimeCodes = ["M2", "M4", "M5"] as const;
const transitions = {
  stable: "状态延续", confirming: "候选确认中", confirmed: "切换已确认",
  hysteresis: "处于广度缓冲区", missing: "证据未齐", risk_override: "风险即时否决",
};
const descriptions = {
  M1: "指数上行，市场参与度和上涨行业覆盖较广。",
  M2: "部分行业趋势和相对领先地位具有持续性。",
  M3: "整体方向偏弱或分歧，行业排名和强势席位更换较快。",
  M4: "较深回撤之后，新低家数减少，广度与短期价格改善。",
  M5: "中短期趋势向下，市场广度偏弱，修复条件尚未成立。",
  M6: "独立风控识别到系统性压力，立即暂停新增研究机会。",
} satisfies Record<(typeof globalRegimeCodes)[number], string>;
const operators = { gt: "＞", lt: "＜", ge: "≥", le: "≤" };
const percentage = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 2 });
const daily = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 4 });
const number = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 4 });

function value(value: number | null | undefined, unit: Rule["unit"] = "percent") {
  if (value == null) return "待齐";
  if (unit === "number") return number.format(value);
  if (unit === "points") return `${number.format(value * 100)} 个百分点`;
  return unit === "daily_rate" ? `${daily.format(value)}／日` : percentage.format(value);
}

function verdict(passed: boolean | null): BadgeState {
  return passed == null ? ["待核对", "neutral"] : passed ? ["满足", "ok"] : ["未满足", "neutral"];
}

function ruleStatus(rules: Rule[]): BadgeState {
  if (rules.some((rule) => rule.passed === false)) return ["未满足", "neutral"];
  return !rules.length || rules.some((rule) => rule.passed == null) ? ["证据待齐", "degraded"] : ["当日命中", "ok"];
}

type StateTab = { code: string; name: string; rules: Rule[]; status?: BadgeState; description?: string; extra?: ReactNode };

export function RegimeRules({ entries, active, label, compact = false }: {
  entries: StateTab[]; active?: string; label: string; compact?: boolean;
}) {
  const [focused, setFocused] = useState<string>();
  const selected = entries.find(({ code }) => code === focused) ?? entries.find(({ code }) => code === active) ?? entries[0];
  if (!selected) return null;
  return <Tabs value={selected.code} onValueChange={setFocused} className="min-w-0">
    <TabsList aria-label={label} className={cn("grid h-auto w-full gap-1.5 bg-transparent p-0",
      compact ? "grid-cols-1 sm:grid-cols-3" : "grid-cols-2 lg:grid-cols-3")}>
      {entries.map(({ code, name, rules, status }) => {
        const [text, tone] = status ?? ruleStatus(rules);
        return <TabsTrigger key={code} value={code} className="grid min-w-0 justify-items-start gap-1 whitespace-normal rounded-md border border-border px-2.5 py-2 text-left data-[state=active]:border-primary data-[state=active]:bg-primary/5">
          <span className="min-w-0 break-words text-xs font-semibold sm:text-sm">{name}</span>
          <StatusPill tone={tone}>{text}</StatusPill>
        </TabsTrigger>;
      })}
    </TabsList>
    <TabsContent value={selected.code} className="mt-3 min-w-0">
      {selected.description ? <p className="mb-2 text-sm text-muted-foreground">{selected.description}</p> : null}
      {selected.rules.length ? <Table aria-label={`${selected.name}判断条件`}>
        <TableHeader><TableRow><TableHead scope="col">判断条件</TableHead><TableHead scope="col" numeric>当前值</TableHead>
          <TableHead scope="col" className="w-px whitespace-nowrap">结果</TableHead></TableRow></TableHeader>
        <TableBody>{selected.rules.map((rule, index) => {
          const [text, tone] = verdict(rule.passed);
          return <TableRow key={`${rule.label}:${index}`}>
            <TableHead scope="row" className="h-auto whitespace-normal py-2.5 text-sm font-medium text-foreground">
              {rule.label}{rule.operator ? <span className="whitespace-nowrap text-muted-foreground"> {operators[rule.operator]} {value(rule.threshold, rule.unit)}</span> : null}
              {rule.note ? <p className="mt-0.5 text-xs font-normal text-muted-foreground">{rule.note}</p> : null}
            </TableHead>
            <TableCell numeric>{rule.operator ? value(rule.observed, rule.unit) : "—"}</TableCell>
            <TableCell className="whitespace-nowrap"><StatusPill tone={tone}>{text}</StatusPill></TableCell>
          </TableRow>;
        })}</TableBody>
      </Table> : <EmptyState title="当前快照缺少逐项判定证据" />}
      {selected.extra}
    </TabsContent>
  </Tabs>;
}

function RiskVetoConditions({ rules, triggers }: { rules: Regime["risk_rules"]; triggers: readonly string[] }) {
  if (!rules) return <p className="mt-2 text-sm text-muted-foreground"><a className="underline" href="#market-risk-title">查看独立风险规则与数据覆盖</a></p>;
  const entries = [
    ["limit_down", `跌停占比 ≥ ${value(rules.limit_down_ratio)}，限价数据覆盖 ≥ ${value(rules.limit_coverage)}`],
    ["extreme_down", `日收益 ≤ ${value(rules.extreme_return_cutoff)} 的股票占比 ≥ ${value(rules.extreme_down_ratio)}`],
    ["gap_correlation", `低开占比 ≥ ${value(rules.gap_down_ratio)} 且相关性 ≥ ${value(rules.correlation, "number")}。低开按 ${value(rules.gap_down_cutoff)} 判定，开盘缺口及相关性覆盖分别至少 ${value(rules.limit_coverage)}、${value(rules.correlation_coverage)}`],
    ["drawdown", `宽基处于高波动下行，且距 60 日高点回撤 ≤ ${value(rules.drawdown60)}`],
  ];
  return <div className="mt-3 grid gap-2">
    <p className="text-sm font-medium">任一硬性条件触发即否决</p>
    <ul className="grid gap-1.5 text-sm text-muted-foreground">{entries.map(([key, condition]) => <li key={key} className="flex flex-wrap items-center gap-2">
      <span>{condition}</span>{triggers.includes(key) ? <StatusPill tone="failed">已触发</StatusPill> : null}
    </li>)}</ul>
    <Button asChild size="sm" variant="outline" className="w-fit"><a href="#market-risk-title">查看风险指标与样本</a></Button>
  </div>;
}

export function MarketRegimeDecision({ data, tradeDate, status, triggers = [] }: {
  data: Regime; tradeDate?: string | null; status?: OpenApiSchemas["MarketEnvironmentRead"]["status"];
  triggers?: readonly string[];
}) {
  const veto = data.market === "M6" || data.transition === "risk_override";
  const pending = !veto && data.transition === "missing";
  const confirming = !veto && data.transition === "confirming";
  const live = !status || status === "ok" || status === "incomplete";
  const breadth = data.measurements.breadth[20]?.ratio;
  const entry = data.thresholds.strong_breadth20;
  const blocked = veto || data.dimensions?.risk === "high" || data.dimensions?.risk === "unknown";
  const riskDisplay = veto ? "暂停新增研究机会" : blocked ? "等待风险复核" : "由策略路由复核";
  const current = pending ? "市场状态待核对" : marketV5Label(data.market);
  const entries = globalRegimeCodes.map((code): StateTab => {
    const rules = Object.values(data.rules?.[code] ?? {});
    const isActive = data.market === code;
    const isHit = data.labels.includes(code) && (data.transition !== "hysteresis" || !isActive) &&
      (!rules.length || rules.every(({ passed }) => passed === true));
    const status: BadgeState = isActive && veto ? ["即时否决", "failed"]
      : isActive && (!live || confirming || pending) ? ["此前已确认", "neutral"]
      : isActive ? [data.transition === "hysteresis" ? "缓冲保留" : "当前已确认", "ok"]
      : confirming && data.proposed === code ? ["候选确认中", "degraded"]
      : isHit ? ["当日命中", "ok"] : ruleStatus(rules);
    return { code, name: marketV5Label(code), description: descriptions[code], rules, status,
      extra: code === "M6" ? <RiskVetoConditions rules={data.risk_rules} triggers={triggers} /> : undefined };
  });
  return <Card asChild variant="flat">
    <section id="market-global-regime" aria-labelledby="market-global-title" className="scroll-mt-24">
      <CardHeader className={cn("border-b", veto ? "bg-danger/5" : "bg-muted/30")}>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <CardTitle asChild><h3 id="market-global-title">全市场状态</h3></CardTitle>
          {tradeDate ? <time dateTime={tradeDate} className="text-xs tabular-nums text-muted-foreground">{tradeDate} 收盘</time> : null}
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <p className="text-xl font-semibold">{current}</p>
          <StatusPill tone={veto ? "failed" : confirming || pending ? "degraded" : "neutral"}>{transitions[data.transition]}</StatusPill>
          {!live || status === "incomplete" ? <Badge variant="outline">{!live ? "收盘快照待更新" : "部分收盘证据未齐"}</Badge> : null}
        </div>
        {pending && data.market !== "M0" ? <CardDescription>最近已确认 {marketV5Label(data.market)}</CardDescription> : null}
        {confirming && data.market !== "M0" ? <CardDescription>候选确认期间沿用最近的已确认状态。</CardDescription> : null}
        {data.labels.some((code) => code !== data.market) ? <div className="flex flex-wrap items-center gap-2 text-xs">
          <span className="text-muted-foreground">{veto ? "同日其他观察结论" : "同时命中"}</span>
          {data.labels.filter((code) => code !== data.market).map((code) => <Badge key={code} variant="outline">{marketV5Label(code)}</Badge>)}
        </div> : null}
      </CardHeader>
      <CardContent className="grid min-w-0 gap-4">
        <dl className="grid gap-3 border-b border-border pb-3 text-sm md:grid-cols-3">
          <div><dt className="text-xs text-muted-foreground">当日候选与跨日确认</dt>
            <dd className="mt-1 grid gap-1">
              <span className="font-medium">{marketV5Label(data.proposed)}</span>
              {confirming ? <><span className="text-xs text-muted-foreground">已连续满足 {data.candidate_days}／{data.confirmation_days} 个交易日</span>
                <ValueTrack value={data.candidate_days} scale={data.confirmation_days} /></>
                : <span className="text-xs text-muted-foreground">{veto ? "硬性风险立即生效" : `切换通常需要连续 ${data.confirmation_days} 个交易日`}</span>}
            </dd>
          </div>
          <div><dt className="text-xs text-muted-foreground">普涨广度缓冲</dt>
            <dd className="mt-1 grid gap-1">
              <span className="font-medium tabular-nums">当前 {value(breadth)}</span>
              {breadth != null ? <ValueTrack value={breadth} scale={1} /> : null}
              <span className="text-xs text-muted-foreground">进入 ≥ {value(entry)}，缓冲下界 {value(data.broad_exit_breadth20)}。其余条件仍须满足。</span>
            </dd>
          </div>
          <div><dt className="text-xs text-muted-foreground">风险约束</dt>
            <dd className="mt-1 grid gap-1">
              <span className="font-medium">{riskDisplay}</span>
              {triggers.length ? <span className="text-xs text-muted-foreground">{triggers.map((key) => marketRiskTriggerNames[key]).filter(Boolean).join("、")}</span> : null}
            </dd>
          </div>
        </dl>
        <RegimeRules entries={entries} active={confirming ? data.proposed : data.market} label="六大市场环境判定" />
        <p className="text-xs leading-5 text-muted-foreground">多项条件可在同日满足。硬性风险优先，其余主状态按普涨、修复、持续下跌、结构性牛市、快速轮动依次取首项。阈值为固定研究基线，仍待样本外验证及含成本的无缓冲对照。<span className="block break-all">模型版本 {data.version}</span></p>
      </CardContent>
    </section>
  </Card>;
}
