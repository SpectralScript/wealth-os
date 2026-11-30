"use client";

import { useMutation } from "@tanstack/react-query";
import dynamic from "next/dynamic";
import Link from "next/link";
import { useId, useState } from "react";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldDescription, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Textarea } from "@/components/ui/textarea";
import { downloadResearchJson } from "@/features/research/research-download";
import {
  fetchCertificationExample, fetchCertificationExport, registerCertification, submitCertification,
  type CertificationPlan, type CertificationSubmission, type StrategyEvidence,
} from "@/lib/api/strategy-versions";
import { strategyLabel } from "@/features/strategies/strategy-board-config";
import { formatChinaDateTime } from "@/lib/time";

import { certificationLabel, certificationLevels } from "./strategy-evidence-labels";

const Results = dynamic(() => import("./strategy-certification-result").then((module) => module.StrategyCertificationResult),
  { loading: () => <LoadingState>正在载入认证结果</LoadingState> });

const trialTemplate = [
  { code: "main", role: "primary" }, { code: "simple", role: "benchmark" },
  { code: "risk", role: "risk_benchmark" }, { code: "neighbor_a", role: "neighbor" },
  { code: "neighbor_b", role: "neighbor" }, { code: "without_filter", role: "ablation" },
  { code: "stress", role: "cost_stress" },
];

function draftPlan(current: StrategyEvidence["current"]) {
  const window = { start: "", end: "" };
  const fold = { train: window, validation: window, test: window };
  return {
    project_id: current?.assessment.project_id ?? "", sub_strategy: current?.assessment.routing_scope?.sub_strategy ?? "",
    objective: "", benchmark: "", risk_benchmark: "", universe: "", validation_type: "prospective",
    external_evidence_id: null, calendar_exchange: "SSE", calendar: [],
    folds: [fold, fold], holdout: window, forward: window,
    trials: trialTemplate.map((item) => ({ ...item, description: "", comparison_version_id: null, parameter_overrides: {} })),
    required_data: [],
    policy: {
      horizon: null, embargo: null, minimum_sessions: null, minimum_trades: null,
      minimum_daily_net: null, minimum_daily_excess: null, minimum_daily_risk_excess: null, maximum_drawdown: null,
      alpha: null, block: null, resamples: null, minimum_neighbor_fraction: null, maximum_top_trade_fraction: null,
      top_trades: null, extra_cost_bps: null, annual_risk_free: null, seed: null,
      objective: "incremental_return", minimum_drawdown_improvement: null, maximum_risk_vol_gap: null,
    },
  };
}

const draftPacket = { origin: "research_replay", calendar_reference_id: null, trials: {}, trades: [], stamps: [], receipts: [], support: {} };

export function StrategyCertificationPanel({ id, token, data, onSaved }: {
  id: string; token: string; data: StrategyEvidence; onSaved: () => void;
}) {
  const field = useId();
  const cert = data.certification;
  const [plan, setPlan] = useState("");
  const [packet, setPacket] = useState("");
  const [error, setError] = useState("");
  const register = useMutation({ mutationFn: (value: CertificationPlan) => registerCertification(token, id, value), onSuccess: onSaved });
  const evaluate = useMutation({ mutationFn: (value: CertificationSubmission) => submitCertification(token, id, value), onSuccess: onSaved });
  const demo = useMutation({ mutationFn: () => fetchCertificationExample(token, id) });
  const exportStudy = useMutation({
    mutationFn: () => fetchCertificationExport(token, id),
    onSuccess: (value) => downloadResearchJson("策略认证完整档案.json", value),
  });
  const registration = cert.registration;
  const finding = cert.finding;
  const busy = register.isPending || evaluate.isPending;
  const actualPacketTemplate = registration?.study.validation_type === "prospective"
    ? { ...draftPacket, origin: "managed" } : draftPacket;
  function read<T>(text: string, submit: (value: T) => void) {
    try {
      const value: unknown = JSON.parse(text);
      if (!value || typeof value !== "object" || Array.isArray(value)) {
        setError("请提交有效的 JSON 对象。");
        return;
      }
      setError("");
      submit(value as T);
    } catch { setError("请核对 JSON 格式。"); }
  }

  return <section aria-label="策略认证" className="flex min-w-0 flex-col gap-4">
    <Card>
      <CardHeader>
        <CardTitle asChild><h3>策略认证进度</h3></CardTitle>
        <CardDescription>等级依据当前可查证的材料。成熟候选还需正式验证和独立的人工风险复核。</CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-3">
        <ol className="flex flex-wrap gap-2" aria-label="认证等级">
          {(Object.keys(certificationLevels) as (keyof typeof certificationLevels)[]).map((level) => <li key={level} aria-current={cert.level === level ? "step" : undefined}>
            <Badge variant={cert.level === level ? "default" : "outline"}>{certificationLabel(level)}</Badge>
          </li>)}
        </ol>
        {cert.blockers.length > 0 && <ul className="grid gap-2 text-sm text-muted-foreground">
          {cert.blockers.map((item, i) => <li key={`${i}:${item}`}>{item}</li>)}
        </ul>}
        {!finding && <div><Button type="button" variant="outline" size="sm" disabled={demo.isPending}
          onClick={() => demo.data ? demo.reset() : demo.mutate()}>
          {demo.isPending ? "正在计算…" : demo.data ? "关闭合成示例" : "查看合成示例"}
        </Button></div>}
        {demo.isError && <ApiErrorAlert error={demo.error} onRetry={() => demo.mutate()} />}
      </CardContent>
    </Card>
    {demo.data && !finding && <Results finding={demo.data} />}
    <Card>
      <CardHeader><CardTitle asChild><h3>预注册方案</h3></CardTitle>
        <CardDescription>按固定交易日填写各窗口。结束日排除在窗口外，训练、验证和样本外之间预留标签持有期及隔离期。</CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        {registration ? <>
          <dl className="grid gap-3 sm:grid-cols-2 text-sm">
            <div><dt className="text-muted-foreground">冻结时间</dt><dd>{formatChinaDateTime(registration.registered_at)}</dd></div>
            <div><dt className="text-muted-foreground">子策略</dt><dd>{strategyLabel(registration.study.sub_strategy)}</dd></div>
            <div><dt className="text-muted-foreground">最终保留期</dt><dd>{registration.study.holdout.start} 至 {registration.study.holdout.end}</dd></div>
            <div><dt className="text-muted-foreground">前向期</dt><dd>{registration.study.forward.start} 至 {registration.study.forward.end}</dd></div>
            <div><dt className="text-muted-foreground">简单基准</dt><dd>{registration.study.benchmark}</dd></div>
            <div><dt className="text-muted-foreground">风险匹配基准</dt><dd>{registration.study.risk_benchmark}</dd></div>
          </dl>
          <div className="flex flex-wrap gap-2">
            <Button type="button" variant="outline" size="sm" onClick={() => downloadResearchJson("冻结认证方案.json", registration)}>下载冻结方案</Button>
            <Button asChild type="button" variant="outline" size="sm">
              <Link href={`/research/projects/${registration.study.project_id}`}>打开研究项目</Link>
            </Button>
          </div>
        </> : cert.can_manage ? <>
          <div className="flex flex-wrap gap-2">
            <Button type="button" size="sm" variant="outline" disabled={busy}
              onClick={() => setPlan(JSON.stringify(draftPlan(data.current), null, 2))}>载入空白方案</Button>
            <Button asChild type="button" size="sm" variant="outline"><Link href="/research/projects">选择研究项目</Link></Button>
          </div>
          <form className="flex flex-col gap-3" onSubmit={(event) => {
            event.preventDefault();
            if (plan.trim() && !busy) read<CertificationPlan>(plan, register.mutate);
          }}>
            <FieldGroup><Field>
              <FieldLabel htmlFor={`${field}-plan`}>预注册方案（JSON）</FieldLabel>
              <FieldDescription id={`${field}-plan-help`}>收益率和风险阈值用小数表示，额外费用用基点。每组对照只改一个参数，并记录该参数偏低和偏高的取值。方案冻结后保留历史，修改规则须登记新版本。</FieldDescription>
              <Textarea id={`${field}-plan`} aria-describedby={`${field}-plan-help`} disabled={busy}
                rows={8} className="font-mono text-xs" value={plan} onChange={(event) => { setPlan(event.target.value); setError(""); }} />
            </Field></FieldGroup>
            <div><Button type="submit" disabled={!plan.trim() || busy}>{register.isPending ? "正在冻结…" : "冻结认证方案"}</Button></div>
          </form>
        </> : <EmptyState title="暂无预注册">研究员可登记该策略版本的认证方案。</EmptyState>}
        {register.isError && <ApiErrorAlert error={register.error} />}
      </CardContent>
    </Card>
    {registration && cert.can_manage && !finding && <Card>
      <CardHeader><CardTitle asChild><h3>提交验证回执</h3></CardTitle>
        <CardDescription>同一冻结方案接收一次正式提交。各对照组须使用同一组预先锁定的交易日。正式方案在前向期结束后提交。</CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-3">
        <div><Button type="button" size="sm" variant="outline" disabled={busy}
          onClick={() => setPacket(JSON.stringify(actualPacketTemplate, null, 2))}>载入验证账本结构</Button></div>
        <form className="flex flex-col gap-3" onSubmit={(event) => {
          event.preventDefault();
          if (packet.trim() && !busy) read<CertificationSubmission>(packet, evaluate.mutate);
        }}>
          <FieldGroup><Field>
            <FieldLabel htmlFor={`${field}-packet`}>验证账本（JSON）</FieldLabel>
            <FieldDescription id={`${field}-packet-help`}>按比较组提供逐日净收益、交易执行记录、时点证据及情景数据。正式验证需要可知时点日历、原生归档编号和八项独立研究结论。</FieldDescription>
            <Textarea id={`${field}-packet`} aria-describedby={`${field}-packet-help`} disabled={busy}
              rows={8} className="font-mono text-xs" value={packet} onChange={(event) => { setPacket(event.target.value); setError(""); }} />
          </Field></FieldGroup>
          <div><Button type="submit" disabled={!packet.trim() || busy}>{evaluate.isPending ? "正在核验与计算…" : "提交并保存验证回执"}</Button></div>
        </form>
        {evaluate.isError && <ApiErrorAlert error={evaluate.error} />}
      </CardContent>
    </Card>}
    {error && <Alert variant="destructive"><AlertDescription>{error}</AlertDescription></Alert>}
    {finding && <>
      <div><Button type="button" variant="outline" disabled={exportStudy.isPending}
        onClick={() => exportStudy.mutate()}>{exportStudy.isPending ? "正在读取…" : "下载完整档案"}</Button></div>
      {exportStudy.isError && <ApiErrorAlert error={exportStudy.error} onRetry={() => exportStudy.mutate()} />}
      <Results key={finding.input_hash} finding={finding} registration={registration ?? undefined} />
    </>}
  </section>;
}
