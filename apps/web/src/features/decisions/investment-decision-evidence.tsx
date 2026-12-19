import { instrumentLink } from "@/features/market/instrument-link";
import { ActionLink } from "@/components/layout/action-link";
import { ContentLayout } from "@/components/ui/content-layout";
import Link from "next/link";

import { opportunityStates } from "@/features/research/daily/opportunity-labels";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeading } from "@/components/ui/card";
import type { DecisionPreview } from "@/lib/api/investment-decisions";
import { formatChinaDateTime } from "@/lib/time";

import { AdjustmentProposalResult } from "./adjustment-proposal-result";

export const outcomeLabel = { approved: "接受", rejected: "拒绝", deferred: "推迟" };
export const lifecycleLabel = { current: "当前决定", withdrawn: "已撤回", superseded: "已取代" };
export const scenarioLabel = { minimum_variance: "降低波动方案", limited_turnover: "低换手方案" };
const operationLabel = { "factor.evaluate": "因子评估", "strategy.run": "策略运行", "backtest.fixed": "固定回测" };

export function OpportunityEvidence({ item }: { item: DecisionPreview["evidence"]["opportunity"] }) {
  if (!item) return null;
  return <div className="grid gap-1 text-sm">
    <strong>{instrumentLink(item.symbol)} · {item.headline} · 第 {item.revision} 版</strong>
    <p>{formatChinaDateTime(item.recorded_at)} · {opportunityStates[item.state]} · {item.reason}</p>
    <p>原始假设 · 第 {item.hypothesis_version} 版 · {item.thesis}</p>
    <p>反方观点 · {item.counterargument}</p>
    <p>证伪条件 · {item.falsification}</p>
    <ActionLink href={`/research/daily?opportunity=${item.id}`}>查看机会最新进展</ActionLink>
  </div>;
}

export function InvestmentDecisionEvidence({ preview, anchor = "decision-preview-proposal" }: { preview: DecisionPreview; anchor?: string }) {
  const { evidence, evidence_hash: hash } = preview;
  const { proposal, research, quant } = evidence;
  return <ContentLayout>
    <Card>
      <CardHeading title="研究与量化证据" />
      <CardContent layout="stack" spacing="compact">
        <OpportunityEvidence item={evidence.opportunity} />
        {research ? <div className="flex flex-col items-start gap-2">
          <Button asChild variant="outline" size="sm"><Link
            href={`/research/projects/${research.project_id}?conclusion=${research.conclusion.id}`}>
            <span className="whitespace-normal text-left">研究结论 · {research.conclusion.title}（第 {research.conclusion.version} 版）</span>
          </Link></Button>
          <p className="break-words text-sm">{research.conclusion.summary}</p>
          <p className="break-words text-sm text-muted-foreground">失效条件 · {research.conclusion.invalidation_condition}</p>
          <details className="text-sm">
            <summary className="cursor-pointer">正反证据</summary>
            <ul className="mt-2 flex flex-col gap-2">
              {research.conclusion.evidence.map((item) => <li key={item.id} className="break-words">
                <strong>{item.direction === "support" ? "支持" : "反对"} · {item.title}</strong>
                <p>{item.statement}</p>
              </li>)}
            </ul>
          </details>
        </div> : <p className="text-sm text-muted-foreground">本次未附研究结论。</p>}
        {quant ? <div className="flex flex-col items-start gap-2">
          <Button asChild variant="outline" size="sm"><Link href={`/tasks/runs?runId=${quant.run_id}#run-detail`}>
            {operationLabel[quant.operation]} · {formatChinaDateTime(quant.known_at)}
          </Link></Button>
          <p className="break-all text-xs text-muted-foreground">量化制品 {quant.artifact_hash}</p>
        </div> : <p className="text-sm text-muted-foreground">本次未附独立量化运行。</p>}
        <details className="text-sm">
          <summary className="cursor-pointer">决定证据摘要</summary>
          <code className="break-all">{hash}</code>
        </details>
      </CardContent>
    </Card>
    <AdjustmentProposalResult anchor={anchor} decisionLink={false} report={proposal} portfolio={evidence.portfolio_id} account={evidence.account_id} />
  </ContentLayout>;
}
