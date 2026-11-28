"use client";

import { useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Field, FieldLabel } from "@/components/ui/field";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { downloadResearchJson } from "@/features/research/research-download";
import type { AdmissionRead } from "@/lib/api/portfolio-admission";
import { formatChinaDateTime } from "@/lib/time";

const ratio = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 2 });
const integer = new Intl.NumberFormat("zh-CN");
const amount = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 2 });
const pct = (value: number | string | null) => value == null ? "—" : ratio.format(Number(value));

const layers = {
  systemic: "系统性风险", portfolio: "组合净值风险", common_driver: "共同驱动力风险",
  strategy: "策略或配置仓风险", execution: "单笔及执行风险",
};
const axes = {
  instrument: "直接持有证券", security: "穿透后证券", issuer: "发行主体", sector: "一级行业",
  theme: "产业专题", style: "风格", strategy: "策略与现金", event: "共同事件",
} as const;
const statuses = { pass: "通过", veto: "否决", unknown: "缺证据" };
const modes = { cash: "现金观察", eligible_for_review: "可进入模拟复核", allocation_review: "可进入长期配置复核" };
const origins = { synthetic: "合成示例", user_research: "自备研究输入", frozen_valuation: "本人固定估值与研究输入" };
const quantities: Record<string, string> = {
  cash: "可用现金与交易费用", trade_risk: "计划风险与跳空损失", strategy: "策略或配置仓暴露",
  sector: "一级行业暴露", theme: "产业专题暴露", liquidity: "压力后可执行数量", stress: "压力损失预算",
};
const reasons: Record<string, string> = {
  systemic_veto: "系统性风险触发否决",
  systemic_unverified: "缺少系统性风险证据",
  candidate_market_veto: "候选的市场适配被否决",
  candidate_market_unverified: "候选的市场适配尚未核实",
  market_stress_missing: "缺少有冲击的全市场情景",
  stress_budget: "已有组合压力损失超限",
  stress_coverage: "压力情景覆盖不足",
  drawdown_budget: "当前组合回撤超限",
  daily_loss_budget: "当日组合净损失超限",
  nav_unverified: "观察日缺少已可用净值",
  nav_coverage: "净值日历不完整或少于 20 个交易日",
  sector_budget: "已有一级行业暴露超限",
  theme_budget: "已有产业专题暴露超限",
  sector_quantity: "一级行业额度不足一手",
  theme_quantity: "产业专题额度不足一手",
  sector_unverified: "已有一级行业覆盖不足",
  theme_unverified: "已有产业专题覆盖不足",
  candidate_sector_unverified: "候选缺少完整一级行业映射",
  candidate_theme_unverified: "候选缺少完整产业专题映射",
  unclassified_strategy: "持仓缺少策略或配置仓归属",
  sleeve_mismatch: "候选归属与研究方式不一致",
  strategy_veto: "策略健康或独立审核否决",
  strategy_unverified: "策略健康或独立审核尚未完成",
  strategy_budget: "策略或配置仓额度不足",
  execution_veto: "候选可成交性被否决",
  execution_unverified: "交易规则和可成交性尚未核实",
  liquidity_unverified: "缺少成交额或可执行数量",
  liquidity_minimum: "候选成交额低于门槛",
  candidate_stress_unverified: "候选压力传导证据覆盖不足",
  locked_loss_understated: "无法卖出情景的损失超过已登记跳空预算",
  cash_quantity: "可用现金不足一手",
  trade_risk_quantity: "单笔风险预算不足一手",
  liquidity_quantity: "可执行数量不足一手",
  stress_quantity: "压力损失额度不足一手",
  no_candidate: "当前底稿只包含组合观察",
};

export function PortfolioAdmissionResult({ report }: { report: AdmissionRead }) {
  const result = report.result;
  const stats = result.statistics;
  return <section aria-label="组合风控模拟结果" className="flex min-w-0 flex-col gap-4">
    <Card>
      <CardHeader>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <CardTitle asChild><h2>独立风险审核</h2></CardTitle>
          <Button size="sm" variant="outline"
            onClick={() => downloadResearchJson("wealth-atlas-组合风控模拟.json", report)}>导出研究底稿与结果</Button>
        </div>
        <CardDescription>{origins[report.request.origin]} · {formatChinaDateTime(report.request.inputs.cutoff)}</CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        <div role="status" className="flex flex-wrap items-center gap-3">
          <Badge variant={result.mode === "cash" ? "secondary" : "default"}>{modes[result.mode]}</Badge>
          <p className="font-medium tabular-nums">模拟新增上限 {integer.format(result.maximum_quantity)} 份</p>
          {result.assumed_sell_delay_sessions != null && <p className="text-sm text-muted-foreground">
            情景最早可卖延后 {result.assumed_sell_delay_sessions} 个交易日
          </p>}
        </div>
        <Table aria-label="风险审核">
          <TableHeader><TableRow><TableHead>风险层</TableHead><TableHead>审核</TableHead><TableHead>复核依据</TableHead></TableRow></TableHeader>
          <TableBody>{result.gates.map((gate) => <TableRow key={gate.layer}>
            <TableCell>{layers[gate.layer]}</TableCell>
            <TableCell><Badge variant={gate.status === "veto" ? "destructive" : "outline"}>{statuses[gate.status]}</Badge></TableCell>
            <TableCell className="whitespace-normal">{gate.reasons.map((code) => reasons[code] ?? code).join(" · ") || "—"}</TableCell>
          </TableRow>)}</TableBody>
        </Table>
        {Object.keys(result.quantity_limits).length > 0 && <dl className="grid gap-3 sm:grid-cols-3" aria-label="各项数量约束">
          {Object.entries(result.quantity_limits).map(([key, value]) => <Metric key={key} label={quantities[key] ?? key} value={`${integer.format(value)} 份`} />)}
        </dl>}
      </CardContent>
    </Card>
    <Exposure result={result} />
    <Card>
      <CardHeader><CardTitle asChild><h2>压力情景</h2></CardTitle>
        <CardDescription>同一成分命中同一情景的多个条件时，损失只计一次。覆盖不足时，已知损失可能低估总损失。</CardDescription>
      </CardHeader>
      <CardContent>
        {result.scenarios.length === 0 ? <p className="text-sm text-muted-foreground">请补充全市场及相关风险驱动的情景。</p>
          : <Table aria-label="压力情景">
            <TableHeader><TableRow>
              <TableHead>情景</TableHead><TableHead>组合损失</TableHead><TableHead>损失金额（元）</TableHead>
              <TableHead>覆盖率</TableHead><TableHead>候选损失率</TableHead>
              <TableHead>可执行数量系数</TableHead><TableHead>假设无法卖出</TableHead>
            </TableRow></TableHeader>
            <TableBody>{result.scenarios.map((row) => <TableRow key={row.code} className="tabular-nums">
              <TableCell>{row.code}</TableCell><TableCell>{pct(row.loss_ratio)}</TableCell>
              <TableCell>{amount.format(Number(row.monetary_loss))}</TableCell><TableCell>{pct(row.coverage)}</TableCell>
              <TableCell>{pct(row.candidate_loss)}</TableCell><TableCell>{pct(row.liquidity_multiplier)}</TableCell>
              <TableCell>{row.locked_sessions} 日</TableCell>
            </TableRow>)}</TableBody>
          </Table>}
        {result.scenarios.length > 0 && <details className="mt-4">
          <summary className="cursor-pointer text-sm font-medium">查看各持仓的压力损失贡献</summary>
          <div className="mt-3 flex flex-col gap-3">
            {result.scenarios.map((row) => <div key={row.code}>
              <h3 className="text-sm font-medium">{row.code}</h3>
              <p className="text-sm text-muted-foreground">
                {Object.entries(row.contributions).filter(([, value]) => Number(value) > 0)
                  .map(([label, value]) => `${label} ${amount.format(Number(value))} 元`).join(" · ") || "已覆盖持仓暂无损失贡献。"}
              </p>
            </div>)}
          </div>
        </details>}
      </CardContent>
    </Card>
    <Card>
      <CardHeader><CardTitle asChild><h2>组合净值与现金</h2></CardTitle>
        <CardDescription>{stats.observations} 个已可用日度观测。尾部损失及市场 β 至少需要 20 个有效观测。现金机会成本使用每日现金权重与基准、现金收益差。</CardDescription>
      </CardHeader>
      <CardContent><dl className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Metric label="历史最大回撤" value={pct(stats.max_drawdown)} />
        <Metric label="年化波动率" value={pct(stats.annualized_volatility)} />
        <Metric label="年化下行波动" value={pct(stats.downside_deviation)} />
        <Metric label="日度 95% 历史预期损失" value={pct(stats.expected_shortfall_95)} />
        <Metric label="市场 β" value={stats.market_beta == null ? "—" : amount.format(stats.market_beta)} />
        <Metric label="日均换手" value={pct(stats.mean_turnover)} />
        <Metric label="现金占净值" value={pct(stats.cash_ratio)} />
        <Metric label="区间现金机会成本（算术累计）" value={pct(stats.cash_opportunity_cost)} />
      </dl></CardContent>
    </Card>
  </section>;
}

function Exposure({ result }: { result: AdmissionRead["result"] }) {
  const [axis, setAxis] = useState<keyof typeof axes>("theme");
  const [page, setPage] = useState(0);
  const [overlapPage, setOverlapPage] = useState(0);
  const rows = Object.entries(result.exposure[axis] ?? {}).sort((a, b) => Number(b[1]) - Number(a[1]));
  const overlaps = Object.entries(result.position_overlap);
  const start = page * 20;
  const overlapStart = overlapPage * 20;
  return <Card>
    <CardHeader><CardTitle asChild><h2>共同风险暴露</h2></CardTitle>
      <CardDescription>权重以组合净值为分母。产业专题、风格及事件允许多重归属。</CardDescription>
    </CardHeader>
    <CardContent className="flex flex-col gap-4">
      <Field className="max-w-xs">
        <FieldLabel htmlFor="exposure-axis">暴露维度</FieldLabel>
        <Select value={axis} onValueChange={(value: keyof typeof axes) => { setAxis(value); setPage(0); }}>
          <SelectTrigger id="exposure-axis"><SelectValue /></SelectTrigger>
          <SelectContent><SelectGroup>{Object.entries(axes).map(([key, label]) =>
            <SelectItem key={key} value={key}>{label}</SelectItem>)}</SelectGroup></SelectContent>
        </Select>
      </Field>
      {result.unknown[axis] !== undefined && <p className="text-sm text-muted-foreground">未覆盖净值 {pct(result.unknown[axis])}</p>}
      <Table aria-label={axes[axis]}>
        <TableHeader><TableRow><TableHead>{axes[axis]}</TableHead><TableHead>净值权重</TableHead></TableRow></TableHeader>
        <TableBody>{rows.slice(start, start + 20).map(([label, weight]) =>
          <TableRow key={label}><TableCell>{label}</TableCell><TableCell className="tabular-nums">{pct(weight)}</TableCell></TableRow>
        )}{rows.length === 0 && <TableRow><TableCell colSpan={2}>暂无已识别暴露。</TableCell></TableRow>}</TableBody>
      </Table>
      {rows.length > 20 && <div className="flex gap-2">
        <Button size="sm" variant="outline" disabled={!page} onClick={() => setPage(page - 1)}>上一页</Button>
        <Button size="sm" variant="outline" disabled={start + 20 >= rows.length} onClick={() => setPage(page + 1)}>下一页</Button>
      </div>}
      {overlaps.length > 0 && <details>
        <summary className="cursor-pointer text-sm font-medium">查看同一证券的多路暴露（{overlaps.length} 项）</summary>
        <div className="mt-3 max-h-72 overflow-y-auto">
          <Table aria-label="重叠穿透暴露">
            <TableHeader><TableRow><TableHead>穿透后证券</TableHead><TableHead>直接持仓贡献</TableHead></TableRow></TableHeader>
            <TableBody>{overlaps.slice(overlapStart, overlapStart + 20).map(([security, holdings]) => <TableRow key={security}>
              <TableCell>{security}</TableCell>
              <TableCell className="whitespace-normal tabular-nums">{Object.entries(holdings).map(([holding, weight]) => `${holding} ${pct(weight)}`).join(" · ")}</TableCell>
            </TableRow>)}</TableBody>
          </Table>
        </div>
        {overlaps.length > 20 && <div className="mt-2 flex gap-2">
          <Button size="sm" variant="outline" disabled={!overlapPage}
            onClick={() => setOverlapPage(overlapPage - 1)}>重叠暴露上一页</Button>
          <Button size="sm" variant="outline" disabled={overlapStart + 20 >= overlaps.length}
            onClick={() => setOverlapPage(overlapPage + 1)}>重叠暴露下一页</Button>
        </div>}
      </details>}
    </CardContent>
  </Card>;
}

function Metric({ label, value }: { label: string; value: string }) {
  return <div><dt className="text-sm text-muted-foreground">{label}</dt><dd className="font-medium tabular-nums">{value}</dd></div>;
}
