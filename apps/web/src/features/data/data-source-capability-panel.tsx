import { Database } from "lucide-react";

import { EmptyState } from "@/components/ui/feedback-state";
import { StatusPill, type StatusTone } from "@/components/ui/status-pill";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import type {
  DataProviderCatalogItemRead,
  DataProviderCatalogRead,
} from "@/types/datahub";

import { datasetLabel } from "./data-format";
import { DataSourceSectionTitle } from "./data-source-section";

export function DataSourceCapabilityPanel({
  catalog,
  provider,
}: {
  catalog: DataProviderCatalogRead;
  provider: DataProviderCatalogItemRead;
}) {
  if (provider.capabilities.length === 0) {
    return (
      <section className="flex flex-col gap-3" aria-label="能力矩阵">
        <DataSourceSectionTitle icon={Database} title="能力矩阵" />
        <EmptyState title="暂无能力信息">
          当前数据源还没有维护结构化能力矩阵。
        </EmptyState>
      </section>
    );
  }

  return (
    <section className="flex flex-col gap-3" aria-label="能力矩阵">
      <div className="flex flex-col gap-1">
        <DataSourceSectionTitle icon={Database} title="能力矩阵" />
        <p className="text-xs leading-5 text-muted-foreground">
          展示当前已接入的数据项和后续扩展计划，用于判断主源、备用源和同步执行方式。
        </p>
      </div>
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>数据项</TableHead>
            <TableHead>市场/类别</TableHead>
            <TableHead>状态</TableHead>
            <TableHead>角色</TableHead>
            <TableHead>Provider API</TableHead>
            <TableHead>执行方式</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {provider.capabilities.map((capability) => (
            <TableRow key={`${provider.code}-${capability.dataset}`}>
              <TableCell>
                <span className="font-medium">
                  {capabilityDatasetName(catalog, capability.dataset)}
                </span>
                {capability.notes ? (
                  <p className="mt-1 text-xs text-muted-foreground">{capability.notes}</p>
                ) : null}
              </TableCell>
              <TableCell>
                {capability.market ?? "通用"} / {capability.category}
              </TableCell>
              <TableCell>
                <StatusPill tone={toneForCapabilityStatus(capability.status)}>
                  {capabilityStatusText(capability.status)}
                </StatusPill>
              </TableCell>
              <TableCell>{capabilityRoleText(capability.role)}</TableCell>
              <TableCell>{capability.provider_api ?? "待定"}</TableCell>
              <TableCell>{capabilityExecutionModeText(capability.execution_mode)}</TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </section>
  );
}

function capabilityDatasetName(catalog: DataProviderCatalogRead, dataset: string) {
  return catalog.datasets.find((item) => item.code === dataset)?.name ?? datasetLabel(dataset);
}

function capabilityStatusText(status: string) {
  const labels: Record<string, string> = {
    available: "已接入",
    planned: "规划中",
    unavailable: "不可用",
  };
  return labels[status] ?? status;
}

function toneForCapabilityStatus(status: string): StatusTone {
  if (status === "available") {
    return "ok";
  }
  if (status === "planned") {
    return "neutral";
  }
  return "degraded";
}

function capabilityRoleText(role: string) {
  const labels: Record<string, string> = {
    primary: "主源",
    fallback: "备用源",
    candidate: "候选源",
  };
  return labels[role] ?? role;
}

function capabilityExecutionModeText(mode: string) {
  const labels: Record<string, string> = {
    execute_now: "立即执行",
    queued: "排队任务",
    manual: "手动接入",
  };
  return labels[mode] ?? mode;
}
