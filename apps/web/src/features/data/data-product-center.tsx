"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { Archive, Boxes, CircleGauge, Database, Eye, Play, ShieldCheck } from "lucide-react";

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { StatusPill, type StatusTone } from "@/components/ui/status-pill";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { useNotifications } from "@/components/ui/notification";
import { LoginRequiredState } from "@/features/auth/login-required-state";
import {
  createDataProductRun,
  fetchDataPipelineLineage,
  fetchDataProductWorkspace,
} from "@/lib/api/data-products";
import { createRequestId } from "@/lib/api/core";
import type {
  DataPipelineLineageRead,
  DataPipelineRunRead,
  DataProductRead,
  DataProductWorkspaceRead,
  DatasetSnapshotRead,
} from "@/types/data-products";

import { formatDateTime } from "./data-format";
import {
  PipelineLineageDialog,
  PipelineRunForm,
  type PipelineDraft,
} from "./data-product-pipeline-controls";
import { DataWorkspaceFrame } from "./data-workspace-frame";

export type DataProductWorkspace = "products" | "runs" | "quality" | "snapshots";

type DataProductCenterProps = {
  accessToken: string | null;
  initialProductCode?: string | null;
  workspace: DataProductWorkspace;
};

const statusLabels: Record<string, string> = {
  active: "已启用",
  backfill: "历史回补",
  failed: "失败",
  not_evaluated: "未评估",
  not_ready: "未就绪",
  incremental: "增量同步",
  passed: "通过",
  production: "生产",
  production_ready: "生产就绪",
  queued: "等待执行",
  ready: "可用",
  research: "研究",
  research_ready: "研究就绪",
  running: "运行中",
  snapshot: "快照物化",
  succeeded: "成功",
};

function statusLabel(status: string | null | undefined) {
  return status ? (statusLabels[status] ?? status) : "暂无";
}

function statusTone(status: string | null | undefined): StatusTone {
  if (["active", "passed", "production_ready", "ready", "research_ready", "succeeded"].includes(status ?? "")) {
    return "ok";
  }
  if (["failed", "timed_out"].includes(status ?? "")) {
    return "failed";
  }
  if (["queued", "running"].includes(status ?? "")) {
    return "degraded";
  }
  return "neutral";
}

function productHref(code: string) {
  return `/data/products/${encodeURIComponent(code)}`;
}

function MetricCard({
  label,
  value,
  icon: Icon,
}: {
  label: string;
  value: number;
  icon: typeof Database;
}) {
  return (
    <Card>
      <CardContent className="flex items-center justify-between p-5">
        <div>
          <p className="text-sm text-muted-foreground">{label}</p>
          <p className="mt-1 text-2xl font-semibold tabular-nums">{value}</p>
        </div>
        <Icon className="size-5 text-muted-foreground" aria-hidden="true" />
      </CardContent>
    </Card>
  );
}

function ProductContract({ product }: { product: DataProductRead }) {
  return (
    <div className="grid gap-3 lg:grid-cols-3">
      <Card>
        <CardHeader className="pb-3">
          <CardTitle className="text-base">获取方式</CardTitle>
        </CardHeader>
        <CardContent className="flex flex-col gap-2 text-sm text-muted-foreground">
          <p>来源优先级：{product.provider_order.join(" → ")}</p>
          <p>支持模式：{product.acquisition_modes.join("、")}</p>
          <p>运行统一进入异步 Pipeline，并通过 outbox 投递给 Data Worker。</p>
        </CardContent>
      </Card>
      <Card>
        <CardHeader className="pb-3">
          <CardTitle className="text-base">存储方式</CardTitle>
        </CardHeader>
        <CardContent className="flex flex-col gap-2 text-sm text-muted-foreground">
          <p>标准格式：{product.storage_kind.toUpperCase()}</p>
          <p>时区：{product.timezone}</p>
          <p>分区与 manifest 按 hash 校验，Snapshot 创建后不可修改。</p>
        </CardContent>
      </Card>
      <Card>
        <CardHeader className="pb-3">
          <CardTitle className="text-base">使用方式</CardTitle>
        </CardHeader>
        <CardContent className="flex flex-col gap-2 text-sm text-muted-foreground">
          <p>研究读取 `research` Release 或显式 Snapshot ID。</p>
          <p>交易仅读取通过质量门的 `production` Release。</p>
          <p>任何消费方都不直接依赖数据源 SDK 或临时同步表。</p>
        </CardContent>
      </Card>
    </div>
  );
}

function ProductsPanel({
  draft,
  initialProductCode,
  onCreateAcquisition,
  onCreateSnapshot,
  onDraftChange,
  products,
  runningProductCode,
}: {
  draft: PipelineDraft;
  initialProductCode: string | null;
  onCreateAcquisition: (productCode: string) => Promise<void>;
  onCreateSnapshot: (productCode: string) => Promise<void>;
  onDraftChange: (draft: PipelineDraft) => void;
  products: DataProductRead[];
  runningProductCode: string | null;
}) {
  const selected =
    products.find((product) => product.code === initialProductCode) ?? products[0];
  if (!selected) {
    return <EmptyState>产品目录尚未注册数据产品。</EmptyState>;
  }

  return (
    <div className="flex flex-col gap-4">
      <Card>
        <CardHeader className="gap-3 sm:flex-row sm:items-start sm:justify-between">
          <div>
            <CardTitle>{selected.name}</CardTitle>
            <p className="mt-2 max-w-3xl text-sm text-muted-foreground">
              {selected.description}
            </p>
          </div>
          <Button
            disabled={runningProductCode === selected.code}
            onClick={() => void onCreateSnapshot(selected.code)}
          >
            <Play data-icon="inline-start" />
            {runningProductCode === selected.code ? "正在创建" : "生成研究快照"}
          </Button>
        </CardHeader>
        <CardContent className="flex flex-wrap gap-2">
          <StatusPill tone={statusTone(selected.readiness)}>
            {statusLabel(selected.readiness)}
          </StatusPill>
          <StatusPill tone={statusTone(selected.quality_status)}>
            质量：{statusLabel(selected.quality_status)}
          </StatusPill>
          <StatusPill tone={statusTone(selected.latest_run_status)}>
            最近运行：{statusLabel(selected.latest_run_status)}
          </StatusPill>
        </CardContent>
      </Card>

      <ProductContract product={selected} />

      <PipelineRunForm
        disabled={runningProductCode === selected.code}
        draft={draft}
        onChange={onDraftChange}
        onSubmit={() => void onCreateAcquisition(selected.code)}
        providerOrder={selected.provider_order}
        requiresSymbols={selected.entity_keys.includes("symbol")}
      />

      <Card>
        <CardHeader>
          <CardTitle className="text-base">产品目录</CardTitle>
        </CardHeader>
        <CardContent>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>数据产品</TableHead>
                <TableHead>市场 / 频率</TableHead>
                <TableHead>就绪状态</TableHead>
                <TableHead>最新快照</TableHead>
                <TableHead className="text-right">记录数</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {products.map((product) => (
                <TableRow key={product.code}>
                  <TableCell>
                    <Button asChild variant="link" className="h-auto justify-start p-0">
                      <Link href={productHref(product.code)}>{product.name}</Link>
                    </Button>
                    <p className="mt-1 font-mono text-xs text-muted-foreground">
                      {product.code} · v{product.version}
                    </p>
                  </TableCell>
                  <TableCell>{product.market ?? "跨市场"} / {product.frequency ?? "事件驱动"}</TableCell>
                  <TableCell>
                    <StatusPill tone={statusTone(product.readiness)}>
                      {statusLabel(product.readiness)}
                    </StatusPill>
                  </TableCell>
                  <TableCell>{formatDateTime(product.latest_snapshot_at)}</TableCell>
                  <TableCell className="text-right tabular-nums">
                    {product.row_count.toLocaleString("zh-CN")}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </CardContent>
      </Card>
    </div>
  );
}

function RunsPanel({
  onInspectLineage,
  runs,
}: {
  onInspectLineage: (runId: string) => Promise<void>;
  runs: DataPipelineRunRead[];
}) {
  if (!runs.length) {
    return <EmptyState>尚无数据产品 Pipeline 运行记录。请先在产品工作区生成快照。</EmptyState>;
  }
  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-base">Pipeline 运行</CardTitle>
      </CardHeader>
      <CardContent>
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>产品 / 模式</TableHead>
              <TableHead>状态</TableHead>
              <TableHead>发布目标</TableHead>
              <TableHead>创建时间</TableHead>
              <TableHead>结果</TableHead>
              <TableHead>血缘</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {runs.map((run) => (
              <TableRow key={run.id}>
                <TableCell>
                  <p className="font-medium">{run.product_code}</p>
                  <p className="text-xs text-muted-foreground">{statusLabel(run.mode)}</p>
                </TableCell>
                <TableCell>
                  <StatusPill tone={statusTone(run.status)}>
                    {statusLabel(run.status)}
                  </StatusPill>
                </TableCell>
                <TableCell>{statusLabel(run.release_alias)}</TableCell>
                <TableCell>{formatDateTime(run.created_at)}</TableCell>
                <TableCell className="max-w-xs text-muted-foreground">
                  {run.error_message ??
                    (typeof run.stats.row_count === "number"
                      ? `${run.stats.row_count.toLocaleString("zh-CN")} 行`
                      : "等待结果")}
                </TableCell>
                <TableCell>
                  <Button
                    onClick={() => void onInspectLineage(run.id)}
                    size="sm"
                    variant="outline"
                  >
                    <Eye data-icon="inline-start" />
                    查看
                  </Button>
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </CardContent>
    </Card>
  );
}

function SnapshotTable({ snapshots }: { snapshots: DatasetSnapshotRead[] }) {
  if (!snapshots.length) {
    return <EmptyState>尚无不可变 Snapshot。产品 Pipeline 完成后会在此保留版本。</EmptyState>;
  }
  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-base">不可变 Snapshot</CardTitle>
      </CardHeader>
      <CardContent>
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>产品 / Snapshot</TableHead>
              <TableHead>质量</TableHead>
              <TableHead>发布别名</TableHead>
              <TableHead>有效区间</TableHead>
              <TableHead className="text-right">记录数</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {snapshots.map((snapshot) => (
              <TableRow key={snapshot.id}>
                <TableCell>
                  <p className="font-medium">{snapshot.product_code}</p>
                  <p className="font-mono text-xs text-muted-foreground">
                    {snapshot.id.slice(0, 12)}
                  </p>
                </TableCell>
                <TableCell>
                  <StatusPill tone={statusTone(snapshot.quality_status)}>
                    {statusLabel(snapshot.quality_status)}
                  </StatusPill>
                </TableCell>
                <TableCell>
                  {snapshot.release_aliases.map(statusLabel).join("、") || "未发布"}
                </TableCell>
                <TableCell>
                  {snapshot.effective_start ?? "—"} 至 {snapshot.effective_end ?? "—"}
                </TableCell>
                <TableCell className="text-right tabular-nums">
                  {snapshot.row_count.toLocaleString("zh-CN")}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </CardContent>
    </Card>
  );
}

function QualityPanel({ snapshots }: { snapshots: DatasetSnapshotRead[] }) {
  const checks = snapshots.flatMap((snapshot) =>
    snapshot.findings.map((finding) => ({ snapshot, finding })),
  );
  if (!checks.length) {
    return <EmptyState>尚无 Snapshot 质量证据。质量检查会随 Pipeline 一同固化。</EmptyState>;
  }
  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-base">质量证据</CardTitle>
      </CardHeader>
      <CardContent>
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>检查项</TableHead>
              <TableHead>状态</TableHead>
              <TableHead>产品 / Snapshot</TableHead>
              <TableHead>证据</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {checks.map(({ snapshot, finding }, index) => (
              <TableRow key={`${snapshot.id}-${String(finding.check_code)}-${index}`}>
                <TableCell>{String(finding.message ?? finding.check_code ?? "质量检查")}</TableCell>
                <TableCell>
                  <StatusPill tone={statusTone(String(finding.status ?? ""))}>
                    {statusLabel(String(finding.status ?? ""))}
                  </StatusPill>
                </TableCell>
                <TableCell>
                  {snapshot.product_code}
                  <p className="font-mono text-xs text-muted-foreground">
                    {snapshot.id.slice(0, 12)}
                  </p>
                </TableCell>
                <TableCell className="font-mono text-xs text-muted-foreground">
                  {JSON.stringify(finding.evidence ?? {})}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </CardContent>
    </Card>
  );
}

export function DataProductCenter({
  accessToken,
  initialProductCode = null,
  workspace,
}: DataProductCenterProps) {
  const { notify } = useNotifications();
  const [data, setData] = useState<DataProductWorkspaceRead | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [runningProductCode, setRunningProductCode] = useState<string | null>(null);
  const [pipelineDraft, setPipelineDraft] = useState<PipelineDraft>({
    mode: "incremental",
    providerCode: "tushare",
    symbols: "",
    start: "",
    end: "",
  });
  const [lineage, setLineage] = useState<DataPipelineLineageRead | null>(null);
  const [lineageOpen, setLineageOpen] = useState(false);
  const [lineageLoading, setLineageLoading] = useState(false);

  const load = useCallback(async () => {
    if (!accessToken) {
      return;
    }
    setLoading(true);
    try {
      setData(await fetchDataProductWorkspace(accessToken));
      setError(null);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "数据产品工作区加载失败。");
    } finally {
      setLoading(false);
    }
  }, [accessToken]);

  useEffect(() => {
    void load();
  }, [load]);

  const hasActiveRun = useMemo(
    () => data?.runs.some((run) => ["queued", "running"].includes(run.status)) ?? false,
    [data?.runs],
  );

  useEffect(() => {
    if (!hasActiveRun) {
      return;
    }
    const timer = window.setInterval(() => void load(), 15_000);
    return () => window.clearInterval(timer);
  }, [hasActiveRun, load]);

  async function createResearchSnapshot(productCode: string) {
    if (!accessToken) {
      return;
    }
    setRunningProductCode(productCode);
    try {
      await createDataProductRun(
        accessToken,
        productCode,
        {
          mode: "snapshot",
          release_alias: "research",
          release_reason: "由数据产品工作区生成研究快照",
        },
        createRequestId(),
      );
      notify({
        message:
          "Pipeline 已进入队列。Data Worker 将生成 Parquet、质量证据、Snapshot 与 research Release。",
        variant: "success",
      });
      await load();
    } catch (cause) {
      notify({
        message:
          cause instanceof Error ? `创建 Pipeline 失败：${cause.message}` : "创建 Pipeline 失败，请稍后重试。",
        variant: "error",
      });
    } finally {
      setRunningProductCode(null);
    }
  }

  async function createAcquisitionPipeline(productCode: string) {
    if (!accessToken) {
      return;
    }
    const symbols = pipelineDraft.symbols
      .split(/[,，\s]+/)
      .map((symbol) => symbol.trim().toUpperCase())
      .filter(Boolean);
    const product = data?.products.find((item) => item.code === productCode);
    const requiresSymbols = product?.entity_keys.includes("symbol") ?? true;
    if (requiresSymbols && !symbols.length) {
      notify({ message: "请至少填写一个证券代码。", variant: "error" });
      return;
    }
    if (
      pipelineDraft.mode === "incremental" &&
      !product?.latest_snapshot_id &&
      !pipelineDraft.start
    ) {
      notify({
        message: "首次增量同步必须选择开始日期；后续运行可从最新 Snapshot 继续。",
        variant: "error",
      });
      return;
    }
    if (
      pipelineDraft.mode === "backfill" &&
      (!pipelineDraft.start || !pipelineDraft.end)
    ) {
      notify({ message: "历史回补必须选择开始日期和结束日期。", variant: "error" });
      return;
    }
    if (
      pipelineDraft.start &&
      pipelineDraft.end &&
      pipelineDraft.start > pipelineDraft.end
    ) {
      notify({ message: "开始日期不能晚于结束日期。", variant: "error" });
      return;
    }

    setRunningProductCode(productCode);
    try {
      await createDataProductRun(
        accessToken,
        productCode,
        {
          mode: pipelineDraft.mode,
          provider_code: pipelineDraft.providerCode,
          start: pipelineDraft.start || null,
          end: pipelineDraft.end || null,
          symbols: requiresSymbols ? symbols : [],
          release_alias: "research",
          release_reason: "由数据产品工作区获取并发布研究数据",
        },
        createRequestId(),
      );
      notify({
        message:
          "获取 Pipeline 已进入队列。RawObject、canonical Parquet、质量结果与 Snapshot 将保持可追溯。",
        variant: "success",
      });
      await load();
    } catch (cause) {
      notify({
        message:
          cause instanceof Error
            ? `创建获取 Pipeline 失败：${cause.message}`
            : "创建获取 Pipeline 失败，请稍后重试。",
        variant: "error",
      });
    } finally {
      setRunningProductCode(null);
    }
  }

  async function inspectLineage(runId: string) {
    if (!accessToken) {
      return;
    }
    setLineage(null);
    setLineageOpen(true);
    setLineageLoading(true);
    try {
      setLineage(await fetchDataPipelineLineage(accessToken, runId));
    } catch (cause) {
      setLineageOpen(false);
      notify({
        message:
          cause instanceof Error ? `加载血缘失败：${cause.message}` : "加载血缘失败。",
        variant: "error",
      });
    } finally {
      setLineageLoading(false);
    }
  }

  if (!accessToken) {
    return (
      <LoginRequiredState>
        登录后可管理数据产品、Pipeline 和 Snapshot。
      </LoginRequiredState>
    );
  }
  if (!data && loading) {
    return <LoadingState>正在加载数据产品目录与运行状态…</LoadingState>;
  }

  return (
    <DataWorkspaceFrame
      description={
        workspace === "products"
          ? "以契约管理数据获取、标准存储、质量门与消费方式。"
          : workspace === "runs"
            ? "跟踪异步 Pipeline、幂等任务、执行步骤与失败证据。"
            : workspace === "quality"
              ? "质量结果随 Snapshot 固化，不依赖事后临时计算。"
              : "管理不可变 Snapshot 与 research/production 发布代次。"
      }
      title={
        workspace === "products"
          ? "数据产品"
          : workspace === "runs"
            ? "Pipeline 运行"
            : workspace === "quality"
              ? "数据质量"
              : "Snapshot 与发布"
      }
    >
      {error ? <EmptyState title="加载失败">{error}</EmptyState> : null}
      {data ? (
        <div className="flex flex-col gap-4">
          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
            <MetricCard label="数据产品" value={data.summary.product_count} icon={Boxes} />
            <MetricCard label="已就绪" value={data.summary.ready_count} icon={ShieldCheck} />
            <MetricCard label="运行中" value={data.summary.running_count} icon={CircleGauge} />
            <MetricCard label="Snapshot" value={data.summary.snapshot_count} icon={Archive} />
          </div>
          {workspace === "products" ? (
            <ProductsPanel
              draft={pipelineDraft}
              initialProductCode={initialProductCode}
              onCreateAcquisition={createAcquisitionPipeline}
              onCreateSnapshot={createResearchSnapshot}
              onDraftChange={setPipelineDraft}
              products={data.products}
              runningProductCode={runningProductCode}
            />
          ) : null}
          {workspace === "runs" ? (
            <RunsPanel onInspectLineage={inspectLineage} runs={data.runs} />
          ) : null}
          {workspace === "quality" ? <QualityPanel snapshots={data.snapshots} /> : null}
          {workspace === "snapshots" ? <SnapshotTable snapshots={data.snapshots} /> : null}
        </div>
      ) : null}
      <PipelineLineageDialog
        lineage={lineage}
        loading={lineageLoading}
        onOpenChange={setLineageOpen}
        open={lineageOpen}
      />
    </DataWorkspaceFrame>
  );
}
