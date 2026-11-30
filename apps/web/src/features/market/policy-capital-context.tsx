import { useQuery } from "@tanstack/react-query";
import Link from "next/link";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { fetchPolicyCapitalNotices } from "@/lib/api/policy-capital";
import { formatChinaDateTime } from "@/lib/time";

export const policyCapitalHref = "/market/overview#policy-capital";

export function PolicyCapitalContext({ token, owner }: { token: string; owner: string }) {
  const latest = useQuery({
    queryKey: ["policy-capital-notices", owner, 1],
    queryFn: ({ signal }) => fetchPolicyCapitalNotices(token, 1, signal),
    staleTime: 5 * 60_000,
    retry: false,
  });
  const notice = latest.data?.items?.[0];
  return <Card>
    <CardHeader><CardTitle asChild><h2>政策资金背景</h2></CardTitle></CardHeader>
    <CardContent className="flex flex-wrap items-center justify-between gap-2 text-sm">
      <p className="text-muted-foreground">{notice ? `${formatChinaDateTime(notice.published_at)} · ${notice.title}`
        : latest.isPending ? "正在读取官方公告" : latest.data?.status === "empty" ? "近期扫描范围内暂无相关要闻" : "官方要闻暂不可用"}</p>
      <Button asChild size="sm" variant="outline"><Link href={policyCapitalHref}>查看政策资金监测</Link></Button>
    </CardContent>
  </Card>;
}
