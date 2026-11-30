"use client";

import { useMutation, useQuery } from "@tanstack/react-query";
import dynamic from "next/dynamic";
import { useState } from "react";

import { PageHeader } from "@/components/layout/page-header";
import { PageStack } from "@/components/layout/page-layout";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldDescription, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { LoginRequiredState } from "@/features/auth/login-required-state";
import { useSession } from "@/features/auth/session-context";
import {
  type AdmissionBase, type AdmissionRequest, type AdmissionValuationSeed,
  fetchAdmissionExample, fetchAdmissionSeed, submitAdmission,
} from "@/lib/api/portfolio-admission";
import { formatChinaDateTime } from "@/lib/time";

const Result = dynamic(
  () => import("./portfolio-admission-result").then((value) => value.PortfolioAdmissionResult),
  { loading: () => <LoadingState>正在加载模拟结果</LoadingState> },
);

const limits = {
  trade_risk: "单笔风险预算",
  sector_limit: "单行业暴露上限",
  theme_limit: "单产业专题暴露上限",
  strategy_limit: "单策略或配置仓暴露上限",
  drawdown_limit: "组合当前回撤上限",
  daily_loss_limit: "单日净损失上限",
  minimum_turnover_value: "候选成交额门槛",
  stress_limit: "单个压力情景损失上限",
} as const;

type LimitKey = keyof typeof limits;
type Values = Partial<Record<LimitKey, string>>;
type Origin = AdmissionRequest["origin"];
type Mode = AdmissionRequest["inputs"]["mode"];
const limitKeys = Object.keys(limits) as LimitKey[];

function json(value: unknown) {
  return JSON.stringify(value, null, 2);
}

function emptyInputs(seed?: AdmissionValuationSeed): AdmissionRequest["inputs"] {
  return {
    mode: "active",
    cutoff: seed?.cutoff ?? "",
    opening_cash: seed?.opening_cash ?? "",
    available_cash: seed?.available_cash ?? null,
    positions: seed?.positions ?? [],
    market_state: "unknown",
    sessions: [],
    expected_sessions: [],
    scenarios: [],
    candidate: null,
  };
}

export function PortfolioAdmissionWorkspace({ base }: { base?: AdmissionBase }) {
  const session = useSession();
  return <PageStack>
    <PageHeader title="风控模拟"
      description="核对总风险、穿透暴露和压力损失。审核通过后，数量上限仅用于模拟复核。"
      actionItems={[{ href: "/risk/exposures", label: "固定风险记录", variant: "outline" }]} />
    {session.status === "loading" ? <LoadingState>正在恢复登录状态</LoadingState>
      : session.user && session.accessToken ? <Workspace key={`${session.user.id}:${base?.valuation_id}`}
        scope={session.user.id} token={session.accessToken} base={base} />
      : <LoginRequiredState>登录后载入组合风险组合数据。</LoginRequiredState>}
  </PageStack>;
}

function Workspace({ token, scope, base }: { token: string; scope: string; base?: AdmissionBase }) {
  const [origin, setOrigin] = useState<Origin>();
  const [mode, setMode] = useState<Mode>("active");
  const [inputs, setInputs] = useState("");
  const [evidence, setEvidence] = useState("");
  const [policy, setPolicy] = useState<Values>({});
  const [syntaxError, setSyntaxError] = useState(false);
  const [importError, setImportError] = useState<string>();
  const seed = useQuery({
    queryKey: ["risk-admission-base", scope, base],
    enabled: Boolean(base),
    queryFn: ({ signal }) => fetchAdmissionSeed(token, base!, signal),
    retry: false,
  });
  const evaluate = useMutation({ mutationFn: (request: AdmissionRequest) => submitAdmission(token, request) });
  function load(source: Origin, packet?: AdmissionRequest) {
    const next = packet?.inputs ?? emptyInputs(source === "frozen_valuation" ? seed.data : undefined);
    setOrigin(source);
    setMode(next.mode);
    setInputs(json(next));
    setEvidence(packet?.evidence ?? "");
    setPolicy(packet ? Object.fromEntries(limitKeys.map((key) => [
      key, key === "minimum_turnover_value" ? String(packet.policy[key]) : (Number(packet.policy[key]) * 100).toFixed(6).replace(/\.?0+$/, "") || "0",
    ])) : {});
    setSyntaxError(false);
    setImportError(undefined);
    evaluate.reset();
  }
  const example = useMutation({
    mutationFn: () => fetchAdmissionExample(token),
    onSuccess: (packet) => load("synthetic", packet),
  });
  async function importDraft(file: File) {
    try {
      if (file.size > 12 * 1024 * 1024) {
        setImportError("研究文件超过 12 MB，请缩小输入范围后重试。");
        return;
      }
      const data = JSON.parse(await file.text());
      const packet = (data?.request ?? data) as AdmissionRequest;
      if (!packet || !["synthetic", "user_research", "frozen_valuation"].includes(packet.origin)
        || !["active", "allocation"].includes(packet.inputs?.mode)
        || typeof packet.evidence !== "string" || !packet.policy
        || !limitKeys.every((key) => ["string", "number"].includes(typeof packet.policy[key]))) {
        setImportError("请使用本工作区导出的研究文件或同格式的组合数据。");
        return;
      }
      if (packet.origin === "frozen_valuation" && (!seed.data
        || base?.valuation_id !== packet.valuation?.valuation_id
        || base?.portfolio_id !== packet.valuation?.portfolio_id
        || base?.account_id !== packet.valuation?.account_id)) {
        setImportError("请从该文件对应的本人固定估值打开工作区后再导入。");
        return;
      }
      load(packet.origin, packet);
    } catch {
      setImportError("无法读取研究文件，请核对 JSON 格式。");
    }
  }

  function submit() {
    if (!origin || !evidence.trim() || !completePolicy || evaluate.isPending) return;
    let value: unknown;
    try {
      value = JSON.parse(inputs);
      if (typeof value !== "object" || value === null || Array.isArray(value)) {
        setSyntaxError(true);
        return;
      }
    } catch {
      setSyntaxError(true);
      return;
    }
    setSyntaxError(false);
    const rates = Object.fromEntries(limitKeys.map((key) => [
      key, key === "minimum_turnover_value" ? policy[key]! : (Number(policy[key]) / 100).toFixed(8),
    ])) as AdmissionRequest["policy"];
    evaluate.mutate({
      origin, evidence, policy: rates, valuation: origin === "frozen_valuation" ? base : null,
      inputs: { ...value, mode } as AdmissionRequest["inputs"],
    });
  }

  const completePolicy = limitKeys.every((key) => {
    const value = policy[key]?.trim() ?? "";
    return /^\d+(\.\d{1,6})?$/.test(value)
      && Number(value) <= (key === "minimum_turnover_value" ? 1e15 : 100);
  });
  const busy = example.isPending || evaluate.isPending;
  return <>
    <Card>
      <CardHeader>
        <CardTitle asChild><h2>组合数据</h2></CardTitle>
        <CardDescription>可用示例查看组合的共同风险，也可导入自己的组合数据。已保存的估值可从风险记录打开。</CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        <div className="flex flex-wrap gap-2">
          <Button type="button" variant={origin === "synthetic" ? "secondary" : "outline"}
            aria-pressed={origin === "synthetic"} onClick={() => example.mutate()} disabled={busy}>
            {example.isPending ? "正在载入…" : "载入合成示例"}
          </Button>
          <Button type="button" variant={origin === "user_research" ? "secondary" : "outline"}
            aria-pressed={origin === "user_research"} onClick={() => load("user_research")} disabled={busy}>
            自备组合数据
          </Button>
          {seed.data && <Button type="button" variant={origin === "frozen_valuation" ? "secondary" : "outline"}
            aria-pressed={origin === "frozen_valuation"} onClick={() => load("frozen_valuation")} disabled={busy}>
            载入 {formatChinaDateTime(seed.data.cutoff)} 估值
          </Button>}
        </div>
        <details>
          <summary className="cursor-pointer text-sm font-medium">导入研究文件</summary>
          <FieldGroup className="mt-3 max-w-sm"><Field>
            <FieldLabel htmlFor="admission-file">组合风控研究文件（JSON）</FieldLabel>
            <Input id="admission-file" type="file" accept=".json,application/json" disabled={busy}
              onChange={(event) => {
                const file = event.target.files?.[0];
                event.target.value = "";
                if (file) void importDraft(file);
              }} />
          </Field></FieldGroup>
        </details>
        {importError && <Alert variant="destructive"><AlertDescription>{importError}</AlertDescription></Alert>}
        {base && seed.isPending && <LoadingState>正在读取本人固定估值</LoadingState>}
        {seed.isError && <ApiErrorAlert error={seed.error} onRetry={() => void seed.refetch()} />}
        {example.isError && <ApiErrorAlert error={example.error} onRetry={() => example.mutate()} />}
        {!origin && <EmptyState title="请选择组合数据">合成示例包含基本面重估、行业 ETF 轮动和龙头动量三类策略持仓，以及七种压力情景。</EmptyState>}
        {origin === "frozen_valuation" && seed.data && <p className="text-sm text-muted-foreground">
          估值已提供现金及持仓市值。策略归属、穿透分类、净值路径及执行证据由研究者补充。
          {Object.entries(seed.data.symbols).map(([id, symbol]) => <span key={id} className="block break-all">
            {symbol} · {id}
          </span>)}
        </p>}
      </CardContent>
    </Card>
    {origin && <Card>
      <CardHeader>
        <CardTitle asChild><h2>模拟风险预算</h2></CardTitle>
        <CardDescription>{origin === "synthetic" ? "以下阈值属于合成示例。"
          : "请手动填写本次研究使用的风险预算。金额按人民币计，比例使用百分数。"}</CardDescription>
      </CardHeader>
      <CardContent>
        <form className="flex flex-col gap-5" onSubmit={(event) => { event.preventDefault(); submit(); }}>
          <FieldGroup className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            {limitKeys.map((key) => <Field key={key}>
              <FieldLabel htmlFor={`admission-${key}`}>
                {limits[key]}（{key === "minimum_turnover_value" ? "元" : "%"}）
              </FieldLabel>
              <Input id={`admission-${key}`} inputMode="decimal" disabled={busy} value={policy[key] ?? ""}
                onChange={(event) => { setPolicy({ ...policy, [key]: event.target.value }); evaluate.reset(); }} />
            </Field>)}
            <Field>
              <FieldLabel htmlFor="admission-mode">组合研究方式</FieldLabel>
              <Select value={mode} disabled={busy} onValueChange={(value: Mode) => { setMode(value); evaluate.reset(); }}>
                <SelectTrigger id="admission-mode" aria-describedby="admission-mode-help"><SelectValue /></SelectTrigger>
                <SelectContent><SelectGroup>
                  <SelectItem value="active">主动交易策略</SelectItem>
                  <SelectItem value="allocation">长期资产配置</SelectItem>
                </SelectGroup></SelectContent>
              </Select>
              <FieldDescription id="admission-mode-help">长期配置标的使用 ALLOC 分类，并单独填写风险预算。</FieldDescription>
            </Field>
            <Field className="sm:col-span-2 xl:col-span-3">
              <FieldLabel htmlFor="admission-evidence">研究来源与覆盖范围</FieldLabel>
              <Input id="admission-evidence" disabled={busy} value={evidence} maxLength={2400}
                onChange={(event) => { setEvidence(event.target.value); evaluate.reset(); }} />
            </Field>
          </FieldGroup>
          <details open={origin !== "synthetic"} className="flex flex-col gap-3">
            <summary className="cursor-pointer text-sm font-medium">持仓、时点路径、场景和执行输入</summary>
            <FieldGroup className="mt-3">
              <Field>
                <FieldLabel htmlFor="admission-inputs">组合研究输入（JSON）</FieldLabel>
                <FieldDescription id="admission-inputs-help">
                  成分使用观察截止时点已可用的单一快照。空标签数组表示已核查且没有归属，省略标签表示未知。
                  先载入合成示例可查看字段格式。逐日填写净值、可用时间和对应的完整交易日历，审核至少需要 20 个交易日。
                </FieldDescription>
                <Textarea id="admission-inputs" aria-describedby={syntaxError ? "admission-inputs-help admission-json-error" : "admission-inputs-help"}
                  aria-invalid={syntaxError || undefined} className="min-h-56 font-mono text-xs" disabled={busy}
                  value={inputs} onChange={(event) => { setInputs(event.target.value); setSyntaxError(false); evaluate.reset(); }} />
              </Field>
            </FieldGroup>
          </details>
          {syntaxError && <Alert variant="destructive" id="admission-json-error">
            <AlertDescription>输入需要是有效的 JSON 对象。</AlertDescription>
          </Alert>}
          <div><Button type="submit" disabled={busy || !completePolicy || !evidence.trim()}>
            {evaluate.isPending ? "正在计算…" : "评估组合风险"}
          </Button></div>
          {evaluate.isError && <ApiErrorAlert error={evaluate.error} />}
        </form>
      </CardContent>
    </Card>}
    {evaluate.data && <Result report={evaluate.data} />}
  </>;
}
