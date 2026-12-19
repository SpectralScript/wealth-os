"use client";

import { useStockLabel } from "@/features/market/stock-label";
import { PagedItems } from "@/components/ui/paged-items";
import { ContentLayout } from "@/components/ui/content-layout";
import { useMutation, useQuery } from "@tanstack/react-query";
import dynamic from "next/dynamic";
import Link from "next/link";
import { useId, useState, type FormEvent } from "react";

import { InlineGroup } from "@/components/layout/inline-group";
import { InputField } from "@/components/ui/input-field";
import { SelectField } from "@/components/ui/select-field";
import { Fact, FactGrid } from "@/components/ui/fact-grid";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeading } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldGroup, FieldLabel, FieldLegend, FieldSet } from "@/components/ui/field";
import { Table, TableBody, TableCell, TableColumns, TableRow } from "@/components/ui/table";
import {
  readTrainingAttempt, recordTrainingReview, revealTrainingResult, sealTrainingJudgment,
  type TrainingAttempt, type TrainingJudgment, type TrainingOverview, type TrainingReview,
} from "@/lib/api/research-training";
import { marketV5Label, marketV5Names } from "@/features/market/market-mechanisms";
import { strategyLabel } from "@/features/strategies/strategy-board-config";
import { formatChinaDateTime } from "@/lib/time";

import { holdingLabel } from "../holding-labels";
import { TrainingText } from "./training-fields";
import { attributions, caseTypes, disciplines, options, origins, outcomes, states, trainingAttributionLabel, trainingErrors, trainingPct, type TrainingAccess } from "./training-labels";

const Chart = dynamic(() => import("./training-price-chart").then((module) => module.TrainingPriceChart), {
  loading: () => <LoadingState>正在加载可见行情</LoadingState>,
});

const markets = Object.keys(marketV5Names).map((value) => ({ value, label: marketV5Label(value) }));

const confidences = { low: "低", medium: "中", high: "高" } satisfies Record<TrainingJudgment["confidence"], string>;

export function TrainingAttemptPanel({ id, info, access, onChanged }: {
  id: string; info: TrainingOverview; access: TrainingAccess; onChanged: (result: TrainingAttempt) => void;
}) {
  const stockLabel = useStockLabel();
  const query = useQuery({
    queryKey: ["training-attempt", access.owner, id],
    queryFn: ({ signal }) => readTrainingAttempt(access.token, id, signal), retry: false,
  });
  const reveal = useMutation({
    mutationFn: () => revealTrainingResult(access.token, id), onSuccess: onChanged,
  });
  if (query.isPending) return <LoadingState>正在读取匿名资料</LoadingState>;
  if (query.isError) return <ApiErrorAlert error={query.error} onRetry={() => void query.refetch()} />;
  const attempt = query.data;
  const result = attempt.result;
  const window = result?.feedback?.find((entry) => entry.sessions === attempt.judgment?.feedback_sessions);
  const before = attempt.preview.prices;
  const allPrices = [...before, ...(result?.prices ?? [])];
  return <ContentLayout>
    <InlineGroup>
      <Badge variant="secondary">{states[attempt.state]}</Badge>
      <Badge variant="outline">{origins[attempt.origin]}</Badge>
      {attempt.strategy && <span className="text-sm">{strategyLabel(attempt.strategy, info.definitions.find((row) => row.code === attempt.strategy)?.title)}</span>}
    </InlineGroup>
    {attempt.current_source_available === false && <Alert><AlertDescription>项目来源当前不可用。已保存的判断和复盘可回查。</AlertDescription></Alert>}
    <Card>
      <CardHeading title="当时可见资料" />
      <CardContent layout="stack" spacing="compact">
        {attempt.preview.context && <p className="whitespace-pre-wrap break-words text-sm">{attempt.preview.context}</p>}
        {allPrices.length > 0 ? <>
          <Chart before={before} after={result?.prices} />
          <details className="text-sm">
            <summary className="cursor-pointer">查看收盘指数明细</summary>
            <p className="mt-1 text-muted-foreground">形成日记为 0，首个可见收盘价折算为 100。</p>
            <PagedItems items={allPrices} label="匿名相对收盘指数">{(visible) => (
              <Table aria-label="匿名相对收盘指数">
                <TableColumns columns={["相对交易日", "收盘指数"]} />
                <TableBody>{visible.map((point) => <TableRow key={point.session}>
                  <TableCell className="tabular-nums">{point.session}</TableCell><TableCell className="tabular-nums">{point.index}</TableCell>
                </TableRow>)}</TableBody>
              </Table>
            )}</PagedItems>
          </details>
        </> : <p className="text-sm text-muted-foreground">当前可见资料缺少可绘制的原价序列。可把资料缺口记录为不行动的依据。</p>}
      </CardContent>
    </Card>
    {attempt.state === "awaiting" && info.can_manage && attempt.current_source_available !== false &&
      <JudgmentForm id={id} info={info} access={access} onSaved={onChanged} />}
    {attempt.judgment && <Card>
      <CardHeading title="原始判断" />
      <CardContent>
        <FactGrid columns={2} className="gap-3">
          <Fact label="锁定时间">{formatChinaDateTime(attempt.judged_at)}</Fact>
          <Fact label="市场状态">{marketV5Label(attempt.judgment.market)}</Fact>
          <Fact label="行业主线">{attempt.judgment.sector}</Fact>
          <Fact label="策略路由">{strategyLabel(attempt.judgment.strategy)}</Fact>
          <Fact label="机会及依据">{attempt.judgment.thesis}</Fact>
          <Fact label="失败条件">{attempt.judgment.failure}</Fact>
          <Fact label="反馈窗口">{attempt.judgment.feedback_sessions} 个交易日</Fact>
          <Fact label="判断把握">{confidences[attempt.judgment.confidence]}</Fact>
        </FactGrid>
      </CardContent>
    </Card>}
    {attempt.state === "sealed" && info.can_manage && <ContentLayout spacing="tight">
      <Button type="button" className="self-start" onClick={() => reveal.mutate()} disabled={reveal.isPending}>解封后续结果</Button>
      {reveal.isError && <ApiErrorAlert error={reveal.error} />}
    </ContentLayout>}
    {result && <Card>
      <CardHeading title="后续结果" />
      <CardContent layout="stack" spacing="compact">
        <FactGrid columns={2} className="gap-3">
          <Fact label="结果分类">{outcomes[result.classification]}</Fact>
          <Fact label="对照窗口">{result.benchmark} · {result.horizon} 个交易日</Fact>
          {result.formed_at && <Fact label="原形成时点">{formatChinaDateTime(result.formed_at)}</Fact>}
          {result.symbol && <Fact label="原证券">{stockLabel(result.symbol)}</Fact>}
          <Fact label="成本后收益">{result.classification === "no_fill" ? "—" : trainingPct(result.execution?.net_return ?? result.example_net_return)}</Fact>
          <Fact label="成交费用">{result.execution?.fees != null ? `${result.execution.fees} 元` : trainingPct(result.example_fees)}</Fact>
          {result.execution && <>
            <Fact label="执行状态">{holdingLabel(result.execution.status)}
              {result.execution.reason ? ` · ${holdingLabel(result.execution.reason)}` : ""}</Fact>
            <Fact label="模拟入场">{formatChinaDateTime(result.execution.entry.filled_at)}</Fact>
            <Fact label="模拟退出">{formatChinaDateTime(result.execution.exit_at)}</Fact>
            <Fact label="成交／剩余数量">{result.execution.entry.quantity} / {result.execution.remaining}</Fact>
          </>}
        </FactGrid>
        {window && <FactGrid columns={2} className="gap-3">
          <Fact label="原判断的反馈窗口">{window.sessions} 个交易日 · {holdingLabel(window.state)}</Fact>
          <Fact label="最大有利／不利变动">
            {window.mfe_r != null ? `${window.mfe_r.toFixed(2)} R` : "—"} / {window.mae_r != null ? `${window.mae_r.toFixed(2)} R` : "—"}
          </Fact>
        </FactGrid>}
        {result.notes && <p className="text-sm text-muted-foreground">{result.notes}</p>}
        {result.source && <div className="flex flex-wrap gap-3 text-sm">
          <Link className="underline underline-offset-4" href={`/research/projects/${result.source.project_id}#holding-studies`}>原持有研究</Link>
          {result.evidence_id && <Link className="underline underline-offset-4"
            href={`/research/projects/${result.source.project_id}?evidence=${result.evidence_id}#evidence`}>回放资料来源</Link>}
        </div>}
      </CardContent>
    </Card>}
    {attempt.state === "revealed" && result && info.can_manage && <ReviewForm id={id} loss={result.classification === "loss"} access={access} onSaved={onChanged} />}
    {attempt.review && <Card>
      <CardHeading title="复盘记录" />
      <CardContent>
        <FactGrid columns={2} className="gap-3">
          <Fact label="案例类型">{caseTypes[attempt.review.case_type]}</Fact>
          <Fact label="执行纪律">{disciplines[attempt.review.discipline]}</Fact>
          <Fact label="归因">{attributions[attempt.review.attribution]}</Fact>
          <Fact label="结果与错误编码">{attempt.review.codes?.map(trainingAttributionLabel).join("、") || "未记录错误编码"}</Fact>
          <Fact label="过程复盘">{attempt.review.analysis}</Fact>
          <Fact label="下次改进">{attempt.review.improvement}</Fact>
        </FactGrid>
      </CardContent>
    </Card>}
  </ContentLayout>;
}

function JudgmentForm({ id, info, access, onSaved }: {
  id: string; info: TrainingOverview; access: TrainingAccess; onSaved: (result: TrainingAttempt) => void;
}) {
  const inputId = useId();
  const [market, setMarket] = useState<TrainingJudgment["market"] | "">("");
  const [strategy, setStrategy] = useState<TrainingJudgment["strategy"] | "">("");
  const [confidence, setConfidence] = useState<TrainingJudgment["confidence"] | "">("");
  const save = useMutation({
    mutationFn: (command: TrainingJudgment) => sealTrainingJudgment(access.token, id, command), onSuccess: onSaved,
  });
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!market || !strategy || !confidence || save.isPending) return;
    const values = new FormData(event.currentTarget);
    const text = (name: string) => String(values.get(name) ?? "").trim();
    save.mutate({ market, strategy, confidence, sector: text("sector"), thesis: text("thesis"),
      failure: text("failure"), feedback_sessions: Number(text("feedback")) });
  }
  return <Card>
    <CardHeading title="登记当时判断" />
    <CardContent>
      <form onSubmit={submit} className="flex flex-col gap-3">
        <FieldGroup layout="pair">
          <SelectField placeholder="请选择" label="市场状态" value={market} options={markets} onChange={(value) => setMarket(value as TrainingJudgment["market"])} disabled={save.isPending} />
          <SelectField placeholder="请选择" label="策略路由" value={strategy} options={[{ value: "cash", label: "现金观察" }, ...info.definitions.map((row) => ({ value: row.code, label: strategyLabel(row.code, row.title) }))]}
            onChange={(value) => setStrategy(value as TrainingJudgment["strategy"])} disabled={save.isPending} />
          <TrainingText label="行业主线及依据" name="sector" disabled={save.isPending} />
          <TrainingText label="候选机会及盈利机制" name="thesis" disabled={save.isPending} />
          <TrainingText label="失败条件" name="failure" disabled={save.isPending} />
          <ContentLayout spacing="compact">
            <InputField label="反馈窗口（交易日）" id={`${inputId}-feedback`} name="feedback" type="number" min={1} max={60} required disabled={save.isPending} />
            <SelectField placeholder="请选择" label="判断把握" value={confidence} options={options(confidences)}
              onChange={(value) => setConfidence(value as TrainingJudgment["confidence"])} disabled={save.isPending} />
          </ContentLayout>
        </FieldGroup>
        {save.isError && <ApiErrorAlert error={save.error} />}
        <Button type="submit" className="self-start" disabled={!market || !strategy || !confidence || save.isPending}>提交并锁定判断</Button>
      </form>
    </CardContent>
  </Card>;
}

function ReviewForm({ id, loss, access, onSaved }: {
  id: string; loss: boolean; access: TrainingAccess; onSaved: (result: TrainingAttempt) => void;
}) {
  const inputId = useId();
  const [caseType, setCaseType] = useState<TrainingReview["case_type"] | "">("");
  const [discipline, setDiscipline] = useState<TrainingReview["discipline"] | "">("");
  const [attribution, setAttribution] = useState<TrainingReview["attribution"] | "">("");
  const [codes, setCodes] = useState<NonNullable<TrainingReview["codes"]>>([]);
  const allowedNormalLoss = loss && discipline === "followed" && attribution === "market_variance";
  const save = useMutation({
    mutationFn: (command: TrainingReview) => recordTrainingReview(access.token, id, command), onSuccess: onSaved,
  });
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!caseType || !discipline || !attribution || save.isPending) return;
    const values = new FormData(event.currentTarget);
    const text = (name: string) => String(values.get(name) ?? "").trim();
    save.mutate({ case_type: caseType, discipline, attribution, codes,
      analysis: text("analysis"), improvement: text("improvement") });
  }
  return <Card>
    <CardHeading title="复盘当时的决策质量" />
    <CardContent>
      <form onSubmit={submit} className="flex flex-col gap-3">
        <FieldGroup layout="triple">
          <SelectField placeholder="请选择" label="案例类型" value={caseType} options={options(caseTypes)}
            onChange={(value) => setCaseType(value as TrainingReview["case_type"])} disabled={save.isPending} />
          <SelectField placeholder="请选择" label="执行纪律" value={discipline} options={options(disciplines)} onChange={(value) => {
            setDiscipline(value as TrainingReview["discipline"]);
            setCodes((previous) => previous.filter((code) => code !== "ERR14" && (code !== "ERR12" || value === "violated")));
          }} disabled={save.isPending} />
          <SelectField placeholder="请选择" label="主要归因" value={attribution} options={options(attributions)} onChange={(value) => {
            setAttribution(value as TrainingReview["attribution"]);
            setCodes((previous) => previous.filter((code) => code !== "ERR14"));
          }} disabled={save.isPending} />
        </FieldGroup>
        {loss && <Field className="flex-row items-center">
          <Checkbox id={`${inputId}-normal`} checked={codes.includes("ERR14")} disabled={!allowedNormalLoss || save.isPending}
            onCheckedChange={(checked) => setCodes(checked ? ["ERR14"] : [])} />
          <FieldLabel htmlFor={`${inputId}-normal`}>{trainingAttributionLabel("ERR14")}</FieldLabel>
        </Field>}
        <details className="text-sm">
          <summary className="cursor-pointer">登记研究或执行错误（{codes.filter((code) => code !== "ERR14").length} 项）</summary>
          <FieldSet className="mt-2 grid gap-2 sm:grid-cols-2">
            <FieldLegend className="sr-only">错误分类</FieldLegend>
            {(Object.keys(trainingErrors) as (keyof typeof trainingErrors)[]).filter((code) => code !== "ERR14").map((code) => {
              return <Field key={code} className="flex-row items-center">
                <Checkbox id={`${inputId}-${code}`} checked={codes.includes(code)}
                  disabled={save.isPending || codes.includes("ERR14") || (code === "ERR12" && discipline !== "violated")}
                  onCheckedChange={(checked) => setCodes((previous) => checked ? [...previous, code] : previous.filter((item) => item !== code))} />
                <FieldLabel htmlFor={`${inputId}-${code}`}>{trainingAttributionLabel(code)}</FieldLabel>
              </Field>;
            })}
          </FieldSet>
        </details>
        <FieldGroup layout="pair">
          <TrainingText label="过程复盘" name="analysis" help="以原始判断和当时可知资料为依据。" disabled={save.isPending} />
          <TrainingText label="下次改进" name="improvement" disabled={save.isPending} />
        </FieldGroup>
        {save.isError && <ApiErrorAlert error={save.error} />}
        <Button type="submit" className="self-start" disabled={!caseType || !discipline || !attribution || save.isPending}>保存复盘</Button>
      </form>
    </CardContent>
  </Card>;
}
