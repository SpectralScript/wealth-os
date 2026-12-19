"use client";

import { instrumentLink } from "@/features/market/instrument-link";
import { ContentLayout } from "@/components/ui/content-layout";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { Fact, FactGrid } from "@/components/ui/fact-grid";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Card, CardContent } from "@/components/ui/card";
import { LoadingState } from "@/components/ui/feedback-state";
import { fetchBacktestProvenance } from "@/lib/api/program-runs";
import { formatChinaDateTime } from "@/lib/time";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import { JsonDownloadButton } from "./json-download-button";

type Provenance = OpenApiSchemas["BacktestProvenanceRead"];
const componentLabels = { features: "因子", labels: "标签", universes: "研究证券池" };

export function BacktestProvenance({ token, owner, runId }: {
  token: string;
  owner: string;
  runId: string;
}) {
  const [open, setOpen] = useState(false);
  const query = useQuery({
    queryKey: ["program-runs", owner, "backtest-provenance", runId],
    queryFn: ({ signal }) => fetchBacktestProvenance(token, runId, signal),
    enabled: open,
    retry: false,
    gcTime: 0,
  });
  return <Card>
    <CardContent>
      <details onToggle={(event) => setOpen(event.currentTarget.open)}>
        <summary className="w-fit cursor-pointer rounded-sm font-semibold focus-visible:outline-2">回测版本与来源</summary>
        {open ? <div className="pt-4">
          {query.isPending ? <LoadingState>正在核对回测版本链</LoadingState>
            : query.isError ? <ApiErrorAlert error={query.error} onRetry={() => void query.refetch()} />
            : <ProvenanceContent data={query.data} />}
        </div> : null}
      </details>
    </CardContent>
  </Card>;
}

function ProvenanceContent({ data }: { data: Provenance }) {
  const { strategy, market, execution, code } = data;
  const parameters = Object.entries(strategy.parameters);
  return <ContentLayout spacing="roomy">
    <section aria-label="策略与代码版本" className="flex flex-col gap-2">
      <h3 className="text-sm font-semibold">策略与代码版本</h3>
      <dl className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        <Fact label="策略版本">{strategy.name} · {strategy.version} · 修订 {strategy.revision}</Fact>
        <Fact label="策略时点">{formatChinaDateTime(strategy.logical_time)}</Fact>
        <Fact label="随机种子">策略 {strategy.random_seed} · 回放 {execution.random_seed}</Fact>
        <Fact label="策略实现摘要">{strategy.implementation_hash}</Fact>
        <Fact label="冻结策略申请">{strategy.snapshot_hash}</Fact>
        <Fact label="量化源码提交">{code.source_commit ?? "未登记"}</Fact>
        <Fact label="量化源码树摘要">{code.source_tree_sha256 ?? "未登记"}</Fact>
        <Fact label="策略适配器摘要">{strategy.code.adapter_hash ?? "未登记"}</Fact>
        <Fact label="回测适配器摘要">{code.adapter_hash ?? "未登记"}</Fact>
      </dl>
      {parameters.length ? <details>
        <summary className="cursor-pointer text-sm">冻结策略参数</summary>
        <dl className="mt-2 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {parameters.map(([key, value]) => <Fact key={key} label={key}>{value === null ? "空值" : String(value)}</Fact>)}
        </dl>
      </details> : null}
    </section>
    <section aria-label="数据版本" className="flex flex-col gap-2 border-t pt-4">
      <h3 className="text-sm font-semibold">数据版本</h3>
      <p className="text-sm text-muted-foreground">
        {market.policy === "archived_sse_main_v1" ? "归档行情" : "合成行情"} · {instrumentLink(market.asset_id)} · {market.first_session} 至 {market.last_session} · 固定回放无训练或测试切分
      </p>
      <FactGrid columns={2} className="gap-3">
        <Fact label="成交行情版本">{market.price_version}</Fact>
        <Fact label="回放行情快照">{market.market_snapshot_hash}</Fact>
      </FactGrid>
      {data.datasets.map((dataset) => <details key={dataset.slot} className="rounded-md border p-3">
        <summary className="cursor-pointer text-sm font-medium">{dataset.name} · {dataset.slot}</summary>
        <div className="mt-3 flex flex-col gap-3">
          <FactGrid columns={2} className="gap-3">
            <Fact label="数据集">{dataset.dataset_id}</Fact>
            <Fact label="数据快照">{dataset.snapshot_id}</Fact>
            <Fact label="数据区间">{dataset.start} 至 {dataset.end}</Fact>
            <Fact label="数据可知截止">{formatChinaDateTime(dataset.as_of)}</Fact>
          </FactGrid>
          {dataset.components?.length ? <FactGrid columns={2} className="gap-3">
            {dataset.components.map((item) => <Fact key={`${item.kind}/${item.name}`}
              label={`${componentLabels[item.kind]} · ${item.name}`}>
              <span className="block">{item.definition_hash ?? "未登记计算定义"}</span>
              {item.version_ids.map((version) => <span className="block" key={version}>{version}</span>)}
            </Fact>)}
          </FactGrid> : <p className="text-sm text-muted-foreground">{dataset.components
            ? "该快照未绑定独立的因子、标签或研究证券池版本。" : "组成项版本暂时无法读取。"}</p>}
        </div>
      </details>)}
    </section>
    <section aria-label="执行、成本与结果" className="flex flex-col gap-2 border-t pt-4">
      <h3 className="text-sm font-semibold">执行、成本与结果</h3>
      <dl className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        <Fact label="执行模型摘要">{execution.policy_hash}</Fact>
        <Fact label="交易制度及费用账本">{execution.rule_book_hash}</Fact>
        <Fact label="成交假设摘要">{execution.assumptions_hash}</Fact>
        <Fact label="滑点与成交量上限">{execution.slippage_bps} 基点 · {Number(execution.maximum_volume_participation).toLocaleString("zh-CN", { style: "percent" })}</Fact>
        <Fact label="原策略运行">{data.source_run_id}</Fact>
        <Fact label="回测运行">{data.run_id}</Fact>
        <Fact label="原生回测结果">{data.result_hash}</Fact>
      </dl>
    </section>
    <JsonDownloadButton label="下载版本与来源" load={async () => ({
      filename: `wealth-os-回测版本-${data.run_id}.json`, payload: data,
    })} />
  </ContentLayout>;
}
