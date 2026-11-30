"use client";

import { useState } from "react";

import { Fact } from "@/components/ui/fact-grid";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Field, FieldDescription, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { downloadResearchJson } from "@/features/research/research-download";
import { marketV5Label } from "@/features/market/market-mechanisms";
import type { CertificationFinding, CertificationRegistration } from "@/lib/api/strategy-versions";

const checkLabels = {
  net_edge: "成本后净优势", benchmark: "基准增量", risk_adjusted: "风险匹配增量",
  stability: "邻近参数稳定性", multiplicity: "多重检验与过拟合", cost_stress: "成本与滑点压力",
  concentration: "孤立盈利交易依赖", independent_confirmation: "独立样本外及前向验证",
} as const;
const roleLabels = {
  primary: "主策略", benchmark: "简单基准", risk_benchmark: "风险匹配基准",
  neighbor: "相邻参数", ablation: "消融比较", interaction: "交互比较", cost_stress: "成本压力",
} as const;
const origins = {
  synthetic: "合成示例", research_replay: "研究回放", managed: "受管归档",
} as const;
const pct = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 4 });
const scalar = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 3 });
const percent = (value: number | null) => value == null ? "—" : pct.format(value);
const number = (value: number | null) => value == null ? "—" : scalar.format(value);
const windowLabel = (code: string) => code === "forward" ? "前向" : code === "holdout" ? "最终保留"
  : code.startsWith("oos_") ? `滚动样本外 ${code.slice(4)}` : code;
const demoLabels: Record<string, string> = {
  main: "完整规则", simple: "简单动量基准", risk: "波动匹配基准",
  neighbor_a: "参数邻域一", neighbor_b: "参数邻域二", without_filter: "省略行业过滤", stress: "增加费用",
};

export function StrategyCertificationResult({ finding, registration }: {
  finding: CertificationFinding; registration?: CertificationRegistration;
}) {
  const summary = finding.report;
  const first = summary.paths[0];
  const [selected, select] = useState(first?.code ?? "");
  const [selectedWindow, setWindow] = useState(first?.segments[0]?.code ?? "");
  const labels = new Map(registration?.study.trials.map((item) => [item.code, item.description]));
  const trial = summary.paths.find((item) => item.code === selected);
  const window = trial?.segments.find((item) => item.code === selectedWindow);
  const name = (code: string) => labels.get(code) ?? (finding.origin === "synthetic" ? demoLabels[code] : null) ?? code;
  const trades = summary.trades;
  return <div className="flex min-w-0 flex-col gap-4">
    <Card>
      <CardHeader>
        <div className="flex flex-wrap items-center gap-2">
          <CardTitle asChild><h3>八项硬性审查</h3></CardTitle>
          <Badge variant="outline">{origins[finding.origin]}</Badge>
          <Badge variant="secondary">{summary.checks.filter((item) => item.passed).length}/{summary.checks.length} 通过</Badge>
        </div>
        <CardDescription>{finding.origin === "synthetic" ? "模拟日期与收益，仅展示计算和复核流程。"
          : "逐项核对冻结阈值。正式认证还需验证归档、结论和人工风险复核。"}</CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        <Table aria-label="认证硬性审查"><TableHeader><TableRow>
          <TableHead>审查项</TableHead><TableHead>结论</TableHead>
          <TableHead>观测值</TableHead><TableHead>阈值</TableHead><TableHead>依据</TableHead>
        </TableRow></TableHeader><TableBody>
          {summary.checks.map((check) => <TableRow key={check.code}>
            <TableCell>{checkLabels[check.code]}</TableCell>
            <TableCell><Badge variant={check.passed ? "secondary" : "destructive"}>{check.passed ? "通过" : "未通过"}</Badge></TableCell>
            <TableCell className="tabular-nums">{percent(check.observed)}</TableCell>
            <TableCell className="tabular-nums">{percent(check.threshold)}</TableCell>
            <TableCell className="min-w-44 whitespace-normal">{check.reason}</TableCell>
          </TableRow>)}
        </TableBody></Table>
        <dl className="grid gap-3 sm:grid-cols-3">
          <Fact label="分块净收益下界（日）" value={percent(summary.net_lower)} />
          <Fact label="分块净收益上界（日）" value={percent(summary.net_upper)} />
          <Fact label="时点数据问题" value={number(summary.point_in_time_issues.length)} />
        </dl>
        {summary.point_in_time_issues.length > 0 && <details>
          <summary className="cursor-pointer text-sm font-medium">查看时点数据缺口</summary>
          <ul className="mt-2 grid gap-2 text-sm text-muted-foreground">
            {summary.point_in_time_issues.map((issue, index) => <li className="break-words" key={`${index}:${issue}`}>{issue}</li>)}
          </ul>
        </details>}
      </CardContent>
    </Card>
    <Card>
      <CardHeader><CardTitle asChild><h3>分窗口对照</h3></CardTitle>
        <CardDescription>在相同交易日比较完整规则、基准、参数邻域、消融和压力组。</CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        <FieldGroup className="grid gap-3 sm:grid-cols-2">
          <Field><FieldLabel htmlFor="cert-compare-window">比较窗口</FieldLabel>
            <Select value={selectedWindow} onValueChange={setWindow}>
              <SelectTrigger id="cert-compare-window"><SelectValue /></SelectTrigger>
              <SelectContent><SelectGroup>{first?.segments.map((item) =>
                <SelectItem value={item.code} key={item.code}>{windowLabel(item.code)}</SelectItem>)}</SelectGroup></SelectContent>
            </Select>
          </Field>
          <Field><FieldLabel htmlFor="cert-compare-trial">查看组内细节</FieldLabel>
            <Select value={selected} onValueChange={select}>
              <SelectTrigger id="cert-compare-trial"><SelectValue /></SelectTrigger>
              <SelectContent><SelectGroup>{summary.paths.map((item) =>
                <SelectItem value={item.code} key={item.code}>{name(item.code)}</SelectItem>)}</SelectGroup></SelectContent>
            </Select>
          </Field>
        </FieldGroup>
        <Table aria-label="策略与对照组"><TableHeader><TableRow>
          <TableHead>比较组</TableHead><TableHead>累计净收益</TableHead><TableHead>日均基准增量</TableHead>
          <TableHead>最大回撤</TableHead><TableHead>校正概率</TableHead>
        </TableRow></TableHeader><TableBody>
          {summary.paths.map((path) => {
            const point = path.segments.find((item) => item.code === selectedWindow);
            const role = registration?.study.trials.find((item) => item.code === path.code)?.role;
            if (!point) return null;
            return <TableRow key={path.code} className="tabular-nums">
              <TableCell>{name(path.code)}{role && <span className="block text-xs text-muted-foreground">{roleLabels[role]}</span>}</TableCell>
              <TableCell>{percent(point.cumulative)}</TableCell><TableCell>{percent(point.benchmark_excess)}</TableCell>
              <TableCell>{percent(point.max_drawdown)}</TableCell><TableCell>{percent(path.adjusted_p)}</TableCell>
            </TableRow>;
          })}
        </TableBody></Table>
        {window && <dl className="grid gap-3 sm:grid-cols-3" aria-label="所选比较组绩效">
          <Fact label="样本交易日" value={number(window.sessions)} />
          <Fact label="年化收益" value={percent(window.annualized)} />
          <Fact label="年化波动" value={percent(window.volatility)} />
          <Fact label="95% 日度历史预期损失" value={percent(window.expected_shortfall)} />
          <Fact label="夏普比率" value={number(window.sharpe)} />
          <Fact label="索提诺比率" value={number(window.sortino)} />
          <Fact label="卡玛比率" value={number(window.calmar)} />
          <Fact label="市场 β" value={number(window.market_beta)} />
          <Fact label="风险匹配增量（日）" value={percent(window.risk_matched_excess)} />
          <Fact label="风险匹配波动差" value={percent(window.risk_vol_gap)} />
          <Fact label="日均换手" value={percent(window.mean_turnover)} />
          <Fact label="平均闲置现金比例" value={percent(window.mean_cash_weight)} />
          <Fact label="成交数量比例" value={percent(window.fill_ratio)} />
          <Fact label="成本率合计" value={percent(window.cost_rate_sum)} />
        </dl>}
      </CardContent>
    </Card>
    <Card>
      <CardHeader><CardTitle asChild><h3>已实现交易与分组稳定性</h3></CardTitle></CardHeader>
      <CardContent className="flex flex-col gap-4">
        <FieldDescription>主策略已平仓交易，行业和市场状态根据提交账本记录。</FieldDescription>
        <dl className="grid gap-3 sm:grid-cols-3">
          <Fact label="平仓交易数" value={number(trades.count)} />
          <Fact label="胜率" value={percent(trades.win_rate)} />
          <Fact label="平均盈亏比" value={number(trades.payoff)} />
          <Fact label="总获利与总亏损比" value={number(trades.profit_factor)} />
          <Fact label="单笔净期望" value={percent(trades.mean_net)} />
          <Fact label="按日期分块的单笔期望下界" value={percent(trades.lower_mean_net)} />
          <Fact label="头部交易盈利金额占比" value={percent(trades.top_gain_fraction)} />
          <Fact label="平均最大有利变动" value={percent(trades.mean_mfe)} />
          <Fact label="平均最大不利变动" value={percent(trades.mean_mae)} />
          <Fact label="平均持有交易日" value={number(trades.mean_held_sessions)} />
        </dl>
        {Object.entries({ year: "年度", industry: "行业", regime: "市场环境" }).map(([axis, title]) =>
          Object.keys(trades.breakdown[axis] ?? {}).length > 0 && <details key={axis}>
            <summary className="cursor-pointer text-sm font-medium">按{title}查看</summary>
            <Table aria-label={`按${title}分组`}><TableHeader><TableRow>
              <TableHead>{title}</TableHead><TableHead>交易数</TableHead><TableHead>单笔净期望</TableHead>
            </TableRow></TableHeader><TableBody>
              {Object.entries(trades.breakdown[axis]).map(([label, bucket]) => <TableRow key={label}>
                <TableCell>{axis === "regime" && /^M[0-6]$/.test(label) ? marketV5Label(label) : label}</TableCell>
                <TableCell>{number(bucket.count)}</TableCell><TableCell>{percent(bucket.mean_net)}</TableCell>
              </TableRow>)}
            </TableBody></Table>
          </details>)}
        <div><Button type="button" size="sm" variant="outline" onClick={() =>
          downloadResearchJson("策略认证回执.json", { registration, finding })}>导出验证回执</Button></div>
      </CardContent>
    </Card>
  </div>;
}
