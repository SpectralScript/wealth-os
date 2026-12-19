import { ContentLayout } from "@/components/ui/content-layout";
import { useQuery } from "@tanstack/react-query";
import dynamic from "next/dynamic";
import Link from "next/link";
import { useRef, useState } from "react";

import { FactGrid } from "@/components/ui/fact-grid";
import { InlineGroup } from "@/components/layout/inline-group";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Pager, useCursorPager } from "@/components/ui/cursor-pager";
import {
  Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle, DialogTrigger,
} from "@/components/ui/dialog";
import { LoadingState } from "@/components/ui/feedback-state";
import { Separator } from "@/components/ui/separator";
import { marketV5Label } from "@/features/market/market-mechanisms";
import { strategyLabel } from "@/features/strategies/strategy-board-config";
import { fetchStrategyEvidence, type StrategyEvidence } from "@/lib/api/strategy-versions";
import { formatChinaDateTime } from "@/lib/time";

import { StrategyEvidenceForm } from "./strategy-evidence-form";
import {
  certificationLabel, edgeConditionLabels, edgeLayerLabels, familyLabels, outcomeLabels, revenueLabels, stageLabels,
  type EdgeConditions, type EdgeHypothesis, type EvidenceRevision,
} from "./strategy-evidence-labels";

const CertificationPanel = dynamic(() => import("./strategy-certification-panel").then((module) => module.StrategyCertificationPanel),
  { loading: () => <LoadingState>正在载入策略认证</LoadingState> });

const statusLabels = {
  unreviewed: "待建立复核",
  observe: "研究观察",
  candidate: "成熟策略候选",
  candidate_blocked: "候选资格待复核",
} satisfies Record<StrategyEvidence["status"], string>;

const stageStatus = { ...outcomeLabels, missing: "待补充证据", unavailable: "来源待复核" };

export function StrategyEvidencePanel({ token, owner, version }: {
  token: string; owner: string; version: { id: string; name: string; title: string; version: string };
}) {
  const { name, title, version: label } = version;
  return (
    <Dialog>
      <DialogTrigger asChild>
        <Button type="button" variant="outline" className="w-fit" aria-label={`实证复核 ${name} ${label}`}>
          实证复核
        </Button>
      </DialogTrigger>
      <DialogContent size="form">
        <DialogHeader>
          <DialogTitle>策略实证复核</DialogTitle>
          <DialogDescription>{title} · {label}</DialogDescription>
        </DialogHeader>
        <EvidenceReview token={token} owner={owner} id={version.id} />
      </DialogContent>
    </Dialog>
  );
}

function EvidenceReview({ token, owner, id }: { token: string; owner: string; id: string }) {
  const [before, setBefore, beforePath] = useCursorPager();
  const [editing, setEditing] = useState(false);
  const [showCertification, setShowCertification] = useState(false);
  const restoreEditFocus = useRef(false);
  const key = ["strategy-evidence-review", owner, id];
  const review = useQuery({
    queryKey: [...key, before],
    queryFn: ({ signal }) => fetchStrategyEvidence(token, id, before, signal),
    retry: false, gcTime: 0,
  });

  if (review.isPending) return <LoadingState>正在核对策略证据</LoadingState>;
  if (review.isError) return <ApiErrorAlert error={review.error} onRetry={() => void review.refetch()} />;

  const data = review.data;
  const current = data.current;
  const closeEditor = () => {
    restoreEditFocus.current = true;
    setEditing(false);
  };
  if (editing) return (
    <StrategyEvidenceForm token={token} owner={owner} id={id} current={current}
      certification={data.certification} allowedSources={data.revenue_sources_by_family} currentLayers={data.edge_layers} definitions={data.routing_definitions}
      queryKey={key} onCancel={closeEditor} onSaved={() => {
        setBefore("");
        closeEditor();
      }} />
  );

  return (
    <ContentLayout>
      <InlineGroup justify="between">
        <Badge variant={data.status === "candidate" ? "default" : "secondary"}>{statusLabels[data.status]}</Badge>
        <InlineGroup align="stretch">
          <Button type="button" variant="outline" disabled={review.isFetching} onClick={() => void review.refetch()}>
            刷新证据
          </Button>
          <Button type="button" variant={showCertification ? "secondary" : "outline"}
            aria-pressed={showCertification} onClick={() => setShowCertification(!showCertification)}>
            策略认证 · {certificationLabel(data.certification.level)}
          </Button>
          {data.can_review ? <Button type="button" onClick={() => setEditing(true)} ref={(node) => {
            if (node && restoreEditFocus.current) {
              restoreEditFocus.current = false;
              node.focus();
            }
          }}>
            {current ? "更新复核" : "建立复核"}
          </Button> : null}
        </InlineGroup>
      </InlineGroup>
      {showCertification ? <CertificationPanel token={token} id={id} data={data}
        onSaved={() => void review.refetch()} /> : <>
        {current ? <ReviewSummary revision={current} /> : (
          <p className="text-sm text-muted-foreground">从研究项目中关联结论，记录各环节的人工复核结果。</p>
        )}
        <ul className="divide-y" aria-label="实证验证环节">
          {data.stages.map((stage) => {
            const finding = current?.findings.find((item) => item.check.stage === stage.stage);
            return (
              <li className="flex min-w-0 flex-col gap-1.5 py-2" key={stage.stage}>
                <InlineGroup justify="between">
                  <span className="text-sm font-medium">{stageLabels[stage.stage]}</span>
                  <Badge variant={stage.outcome === "failed" ? "destructive" : "outline"}>{stageStatus[stage.outcome]}</Badge>
                </InlineGroup>
                {current && finding ? (
                  <Link className="w-fit break-words text-sm underline underline-offset-4"
                    href={`/research/projects/${current.assessment.project_id}?conclusion=${finding.check.conclusion_id}#conclusions`}>
                    {finding.title} · 第 {finding.conclusion_version} 版
                  </Link>
                ) : null}
                {stage.blockers.map((blocker, index) => <p key={`${index}:${blocker}`} className="text-sm text-muted-foreground">{blocker}</p>)}
              </li>
            );
          })}
        </ul>
        <section className="flex min-w-0 flex-col gap-2" aria-label="交易优势">
          <Separator />
          <h3 className="text-sm font-medium">交易优势</h3>
          {current?.assessment.edge_hypothesis
            ? <EdgeSummary hypothesis={current.assessment.edge_hypothesis} />
            : <p className="text-sm text-muted-foreground">待记录收益来源、交易条件和比较基准。</p>}
          <ul className="divide-y" aria-label="四层优势验证">
            {data.edge_layers.map((layer) => {
              const check = current?.assessment.edge_hypothesis?.checks.find((item) => item.layer === layer.layer);
              return <li className="flex min-w-0 flex-col gap-1.5 py-2" key={layer.layer}>
                <InlineGroup justify="between">
                  <span className="text-sm font-medium">{edgeLayerLabels[layer.layer]}</span>
                  <Badge variant={layer.outcome === "failed" ? "destructive" : "outline"}>{stageStatus[layer.outcome]}</Badge>
                </InlineGroup>
                {current && check && layer.conclusion_title ? <Link className="w-fit break-words text-sm underline underline-offset-4"
                  href={`/research/projects/${current.assessment.project_id}?conclusion=${check.conclusion_id}#conclusions`}>
                  {layer.conclusion_title}
                </Link> : null}
                {layer.blockers.map((blocker, index) => <p key={`${index}:${blocker}`} className="text-sm text-muted-foreground">{blocker}</p>)}
              </li>;
            })}
          </ul>
        </section>
        {data.history.length > 0 || before ? (
          <section className="flex min-w-0 flex-col gap-3" aria-label="历史复核">
            <Separator />
            <h3 className="text-sm font-medium">历史复核</h3>
            {data.history.map((revision) => <ReviewSummary key={revision.revision} revision={revision} history />)}
            {before || data.next_before ? <Pager label="策略证据" path={beforePath} next={data.next_before?.toString() ?? null}
              onChange={setBefore} disabled={review.isFetching} /> : null}
          </section>
        ) : null}
      </>}
    </ContentLayout>
  );
}

function ReviewSummary({ revision, history }: { revision: EvidenceRevision; history?: boolean }) {
  return <div className="flex min-w-0 flex-col gap-1 text-sm">
    <p className="break-words font-medium">{familyLabels[revision.assessment.family]} · {revision.project_title}</p>
    {revision.assessment.routing_scope ? <p className="text-muted-foreground">
      {strategyLabel(revision.assessment.routing_scope.sub_strategy)} · 适用 {revision.assessment.routing_scope.markets.map((code) => marketV5Label(code)).join("、")}
    </p> : null}
    <p className="text-muted-foreground">复核第 {revision.revision} 版 · {formatChinaDateTime(revision.recorded_at)}
      {history ? ` · ${revision.assessment.disposition === "candidate" ? "登记候选" : "研究观察"}` : ""}
    </p>
    <p className="whitespace-pre-wrap break-words">{revision.assessment.reason}</p>
    {history && revision.findings.length ? <ul className="flex min-w-0 flex-col gap-1">
      {revision.findings.map(({ check, title }) => <li key={check.stage} className="break-words text-muted-foreground">
        {stageLabels[check.stage]} · {outcomeLabels[check.outcome]} · {title}
      </li>)}
    </ul> : null}
    {history && revision.assessment.edge_hypothesis ? <EdgeSummary hypothesis={revision.assessment.edge_hypothesis} history /> : null}
  </div>;
}

function EdgeSummary({ hypothesis, history }: { hypothesis: EdgeHypothesis; history?: boolean }) {
  const fields = Object.keys(edgeConditionLabels) as (keyof EdgeConditions)[];
  return <details className="text-sm">
    <summary className="cursor-pointer font-medium">{revenueLabels[hypothesis.revenue_source]} · 查看交易条件</summary>
    <FactGrid columns={2} className="mt-2 gap-3">
      {fields.map((key) => <div key={key}>
        <dt className="font-medium">{edgeConditionLabels[key]}</dt>
        <dd className="whitespace-pre-wrap break-words text-muted-foreground">{hypothesis.conditions[key]}</dd>
      </div>)}
      <div>
        <dt className="font-medium">比较基准</dt>
        <dd className="whitespace-pre-wrap break-words text-muted-foreground">{hypothesis.benchmark}</dd>
      </div>
    </FactGrid>
    {history ? <ul className="mt-2 grid gap-1 text-muted-foreground">
      {hypothesis.checks.map(({ layer, outcome }) => <li key={layer}>{edgeLayerLabels[layer]} · {outcomeLabels[outcome]}</li>)}
    </ul> : null}
  </details>;
}
