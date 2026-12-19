"use client";

import { useStockLabel } from "@/features/market/stock-label";
import { useQuery } from "@tanstack/react-query";
import Link from "next/link";

import { ApiErrorAlert } from "@/components/ui/api-error";
import { Badge } from "@/components/ui/badge";
import { LoadingState } from "@/components/ui/feedback-state";
import { useSession } from "@/features/auth/session-context";
import { opportunityStates } from "@/features/research/daily/opportunity-labels";
import { readOpportunityQueue } from "@/lib/api/research-opportunities";
import { formatChinaDateTime } from "@/lib/time";

export function HomeOpportunities() {
  const stockLabel = useStockLabel();
  const { user, accessToken } = useSession();
  const owner = user && `${user.id}:${[...user.roles].sort().join(",")}`;
  const query = useQuery({
    queryKey: ["opportunity-queue", owner, "", "all", ""],
    enabled: Boolean(user && accessToken),
    queryFn: ({ signal }) => readOpportunityQueue(accessToken!, "", "", "", signal),
    retry: false,
    refetchInterval: 60_000,
  });
  if (query.isPending) return <LoadingState>读取研究机会</LoadingState>;
  if (query.isError) return <ApiErrorAlert error={query.error} onRetry={() => void query.refetch()} />;
  if (!query.data.items.length) {
    return <p className="text-sm text-muted-foreground"><strong className="mb-1 block font-medium text-foreground">暂无研究机会</strong>可从自选中挑选标的，在日常研究中登记判断和依据。</p>;
  }
  return (
    <ul className="grid gap-3">
      {query.data.items.slice(0, 4).map((row) => (
        <li key={row.id} className="flex flex-wrap items-center justify-between gap-2 border-t pt-3 first:border-0 first:pt-0">
          <div className="grid min-w-0 gap-1">
            <Link className="break-words text-sm font-semibold text-foreground hover:underline"
              href={"/research/daily?opportunity=" + encodeURIComponent(row.id)}>
              {row.headline}
            </Link>
            <span className="text-xs text-muted-foreground">{stockLabel(row.symbol)} · {formatChinaDateTime(row.updated_at)}</span>
          </div>
          <Badge variant="secondary">
            {row.holds_paper_slot && row.state === "invalidated" ? "假设失效 · 待核对退出" : opportunityStates[row.state]}
          </Badge>
        </li>
      ))}
    </ul>
  );
}
