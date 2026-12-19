import { useStockLabel } from "@/features/market/stock-label";
import { ArrowRight, CalendarRange, Clock3, Layers3 } from "lucide-react";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { PagedItems } from "@/components/ui/paged-items";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import { factorObjectLabels } from "./factor-catalog-query";

type Daily = OpenApiSchemas["FactorDailySummary"];
type Study = OpenApiSchemas["FactorResearchRead"];

function PoolCodes({ codes }: { codes: string[] }) {
  const stockLabel = useStockLabel();
  const [query, setQuery] = useState("");
  const matches = codes.filter((code) => stockLabel(code).toUpperCase().includes(query.trim().toUpperCase()));
  return <div className="grid min-w-0 gap-3 border-t pt-3">
    <div className="flex flex-wrap items-center gap-3">
      <Input type="search" aria-label="搜索入池名称或代码" placeholder="输入名称或代码" className="sm:max-w-60"
        value={query} onChange={(event) => setQuery(event.target.value)} />
      <span className="text-sm tabular-nums text-muted-foreground">{matches.length} / {codes.length} 项</span>
    </div>
    <p className="text-sm text-muted-foreground">名单为报告选取的候选对象。每期仅使用因子值和远期收益均有效的配对。</p>
    {matches.length ? <PagedItems key={query} items={matches} label="入池名单" size={20}>
      {(visible) => <ul className="grid grid-cols-2 gap-2 sm:grid-cols-4 lg:grid-cols-5">
        {visible.map((code) => <li key={code} className="rounded-md bg-muted/60 px-2 py-1 font-mono text-sm [overflow-wrap:anywhere]">{stockLabel(code)}</li>)}
      </ul>}
    </PagedItems> : <span className="text-sm text-muted-foreground">没有匹配的入池标的</span>}
  </div>;
}

export function FactorIcScope({ daily, study }: { daily?: Daily; study?: Study }) {
  const stockLabel = useStockLabel();
  const [expanded, setExpanded] = useState(false);
  const result = study?.evaluation;
  const scope = study?.scope;
  const horizon = result?.horizon ?? daily?.horizon ?? scope?.horizon ?? (daily ? 20 : undefined);
  const holdout = result?.holdout_start ?? scope?.holdout_start;
  const start = holdout ?? result?.sample_start ?? daily?.sample_start ?? scope?.start;
  const end = result?.sample_end ?? daily?.sample_end ?? scope?.end;
  const first = result?.ic_series?.[0]?.cross_section ?? daily?.first_ic_date;
  const latest = result?.ic_series?.at(-1)?.cross_section ?? daily?.rank_dates?.at(-1);
  const last = result?.charts?.latest_pair_date ?? daily?.latest_pair_date;
  const object = scope?.object_type ?? daily?.object_type;
  const label = factorObjectLabels[object as keyof typeof factorObjectLabels] ?? "标的";
  const codes = [...new Set(scope?.group_codes?.length ? scope.group_codes : scope?.symbols ?? [])];
  const count = daily?.pool_count ?? (codes.length || undefined);
  const covered = result?.coverage?.covered_entity_count ?? daily?.covered_entity_count;
  const sampled = study?.sample_profile === "sampled" || daily?.state === "sampled";
  const wide = scope?.market_wide ?? daily?.market_wide;
  const pool = sampled ? "代表性样本" : wide ? "全市场" : study?.sample_profile === "recent" ? "近期样本"
    : count ? "指定范围" : "范围未提供";
  const preview = (daily?.pool_preview ?? codes).slice(0, 3);
  const expansion = daily?.expansion ?? study?.expansion;
  return <section aria-label="IC 评估口径" className="grid min-w-0 gap-3 border-b px-3 py-3 sm:px-4">
    <div className="grid min-w-0 gap-3 text-sm tabular-nums md:grid-cols-3 md:gap-5">
      <div className="grid min-w-0 content-start gap-1">
        <span className="flex items-center gap-2 text-xs text-muted-foreground"><CalendarRange aria-hidden className="size-4 text-primary" />
          {holdout ? "评估起点 · 留出样本" : "评估起点"}</span>
        <div className="flex flex-wrap items-center gap-x-2">
          <strong>{start ?? "—"}</strong>
          {end && <span className="text-muted-foreground">至 {end}（不含）</span>}
        </div>
        {first && <span className="text-xs text-muted-foreground">有效 IC 截面 {first}{latest && latest !== first && ` 至 ${latest}`}</span>}
      </div>
      <div className="grid min-w-0 content-start gap-1">
        <span className="flex items-center gap-2 text-xs text-muted-foreground"><Clock3 aria-hidden className="size-4 text-primary" />远期收益窗口</span>
        <div className="flex flex-wrap items-center gap-2 font-semibold">
          <span>因子日 T</span><ArrowRight className="size-4 text-primary" aria-hidden />
          <span>{horizon ? `预测未来 ${horizon} 个交易日` : "周期未提供"}</span>
        </div>
        <span className="text-xs text-muted-foreground">{last ? `最近成熟样本 ${last}（因子日）` : "最近成熟样本日期未提供"}</span>
      </div>
      <div className="grid min-w-0 content-start gap-1">
        <span className="flex items-center gap-2 text-xs text-muted-foreground"><Layers3 className="size-4 text-primary" aria-hidden />
          {object === "stock" ? "股票池" : `${label}范围`} · {pool}</span>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <strong>{count != null ? `入池 ${count.toLocaleString("zh-CN")} 项` : label}
            {covered != null && ` · 有效覆盖 ${covered.toLocaleString("zh-CN")} 项`}</strong>
          {codes.length > 0 && <Button type="button" size="sm" variant="outline" aria-expanded={expanded}
            onClick={() => setExpanded(!expanded)}>{expanded ? "收起名单" : "查看入池名单"}</Button>}
        </div>
        {preview.length > 0 && <span className="text-xs text-muted-foreground [overflow-wrap:anywhere]">{preview.map((code) => stockLabel(code)).join("、")}{count && count > preview.length ? " 等" : ""}</span>}
      </div>
    </div>
    {expanded && codes.length > 0 && <PoolCodes codes={codes} />}
    {expansion && <p role="status" className="text-sm text-muted-foreground">
      {expansion === "running" ? "后台正在准备扩大样本范围，结果就绪后自动更新。"
        : expansion === "limited" ? "全量数据超过读取上限，当前保留代表性样本。" : "扩大样本范围暂未完成，已保留当前结果。"}
    </p>}
  </section>;
}
