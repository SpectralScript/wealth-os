import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";

import { InlineGroup } from "@/components/layout/inline-group";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { LoadingState } from "@/components/ui/feedback-state";
import { strategyDisplayCode } from "@/features/strategies/strategy-display";
import { fetchReversalStudy, type ReversalReview } from "@/lib/api/research-judgments";
import { formatChinaDateTime } from "@/lib/time";

import { ReversalCoreResult } from "./reversal-core-result";
import { downloadResearchJson } from "./research-download";
import type { JudgmentAccess } from "./research-evidence";
import { reversalNames } from "./reversal-plan-fields";
import { ReversalReplay } from "./reversal-replay";
import { ReversalCandidates, ReversalTimeline } from "./reversal-result";

const states = { research: "研究候选", cash: "现金观察", observe: "条件观察", source_unavailable: "来源当前不可用" };

export function ReversalSummary({ access, versionId, review }: { access: JudgmentAccess; versionId: string; review: ReversalReview }) {
  const [open, setOpen] = useState(false);
  const query = useQuery({ queryKey: ["residual-reversal-study", access.owner, access.id, versionId],
    queryFn: ({ signal }) => fetchReversalStudy(access.token, access.id, versionId, signal), enabled: open, retry: false });
  const current = query.data?.review ?? review;
  const unavailable = review.state === "source_unavailable" || current.state === "source_unavailable";
  return <section aria-label="个股残差反转" className="flex min-w-0 flex-col gap-3 border-t border-border pt-3 text-sm">
    <InlineGroup><h4 className="font-semibold">{strategyDisplayCode(current.scope)} · {reversalNames[current.scope]}</h4>
      <Badge variant={unavailable ? "destructive" : "outline"}>{unavailable ? states.source_unavailable : states[current.state]}</Badge>
      <span className="text-muted-foreground">{current.formed_on} · {current.model_count} 只可估计 · {unavailable ? 0 : current.candidate_count} 个候选</span>
    </InlineGroup>
    <InlineGroup align="stretch">
      <Button type="button" variant="outline" size="sm" aria-expanded={open} onClick={() => setOpen((previous) => !previous)}>
        {open ? "收起反转研究" : "查看反转研究"}
      </Button>
      <Button asChild variant="outline" size="sm"><Link href={`/research/projects/${access.id}?evidence=${current.evidence_id}#evidence`}>核对量价来源</Link></Button>
    </InlineGroup>
    {open ? <>
      {query.isPending ? <LoadingState>正在读取反转研究</LoadingState> : null}
      {query.isError ? <ApiErrorAlert error={query.error} onRetry={() => void query.refetch()} /> : null}
      {query.data ? <>
        {unavailable ? <Alert><AlertDescription>行情或已核实的事件资料暂不可用。仍可查看已保存的历史记录。</AlertDescription></Alert> : null}
        <p className="text-muted-foreground">{formatChinaDateTime(query.data.result.as_of)}（北京时间） · 市场基准 {query.data.result.benchmark}</p>
        {query.data.result.engine_version === "residual-reversal-v2"
          ? <ReversalCoreResult result={query.data.result} />
          : <ReversalCandidates result={query.data.result} />}
        <Button type="button" size="sm" variant="outline" className="w-fit" onClick={() =>
          downloadResearchJson(`残差反转研究-${current.formed_on}.json`, query.data)
        }>下载冻结研究</Button>
        {current.scope === "E2" || query.data.plan.events?.length ? <details>
          <summary className="cursor-pointer font-medium">事件与事前判断</summary>
          <ReversalTimeline events={query.data.plan.events ?? []} projectId={access.id} />
        </details> : null}
        {access.canManage && !unavailable ? <ReversalReplay access={access} versionId={versionId} study={query.data} /> : null}
      </> : null}
    </> : null}
  </section>;
}
