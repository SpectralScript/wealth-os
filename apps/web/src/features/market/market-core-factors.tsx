"use client";

import { useState } from "react";

import { Badge } from "@/components/ui/badge";
import { TableCell, TableRow } from "@/components/ui/table";
import { DataTable } from "@/components/ui/data-table";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import { coreFactorPriorityLabels } from "./market-mechanisms";
import { formatMarketNumber, formatMarketPercent } from "./market-monitor-client";

type FactorSet = OpenApiSchemas["MarketCoreFactorsRead"];
type Definition = OpenApiSchemas["MarketCoreFactorDefinitionRead"];

const statusNames = { available: "可用", missing: "待补齐", invalid: "越界" } as const;
const percent = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 2 });

function displayValue(value: number | null, unit: Definition["unit"]) {
  if (value == null) return "—";
  switch (unit) {
    case "return": return formatMarketPercent(value);
    case "per_day": return `${formatMarketPercent(value)}/日`;
    case "ratio": return percent.format(value);
    case "points": return `${formatMarketNumber(value * 100, true)} 个百分点`;
    case "multiple": return `${formatMarketNumber(value)} 倍`;
    case "decimal": return formatMarketNumber(value);
  }
}

export function MarketCoreFactors({ data }: { data: FactorSet }) {
  const [open, setOpen] = useState(false);
  const [industriesOpen, setIndustriesOpen] = useState(false);
  const available = data.factors.filter((row) => row.status === "available").length;
  const blocking = data.factors.filter((row) => data.blocking_factors.includes(row.definition.id));
  return <details className="min-w-0 text-sm" onToggle={(event) => setOpen(event.currentTarget.open)}>
    <summary className="cursor-pointer font-medium">
      核心因子 <span className="ml-2 text-xs font-normal text-muted-foreground">{available}/{data.factors.length} 项可用</span>
    </summary>
    {open ? <div className="mt-3 grid min-w-0 gap-3">
      {blocking.length ? <p className="text-sm text-muted-foreground">
        必需因子缺口 · {blocking.map((row) => row.definition.label).join("、")}
      </p> : null}
      <DataTable aria-label="市场环境核心因子" rows={data.factors} headerRowClassName="bg-muted/30"
        columns={[
          { label: "核心因子", value: r => r.definition.label },
          { label: "周期", value: r => r.definition.sessions, className: "whitespace-nowrap" },
          { label: "优先级", value: r => r.definition.priority, className: "whitespace-nowrap" },
          { label: "观测值 / 覆盖", value: r => r.definition.scope === "industry" ? null : r.value, className: "whitespace-nowrap text-right" },
          { label: "状态", value: r => statusNames[r.status], className: "whitespace-nowrap" },
        ]}>
        {(shown) => shown.map(({ definition, ...row }) => <TableRow key={definition.id}>
            <TableCell className="min-w-44">
              <span className="font-medium">{definition.label}</span>
              <span className="block break-all font-mono text-xs text-muted-foreground">{definition.id}</span>
              <span className="block text-xs text-muted-foreground">{definition.source}</span>
            </TableCell>
            <TableCell className="whitespace-nowrap">
              {definition.sessions === 1 && definition.unit === "ratio" ? "当日" : `${definition.sessions} 日`}
            </TableCell>
            <TableCell>{coreFactorPriorityLabels[definition.priority]}</TableCell>
            <TableCell className="whitespace-nowrap text-right tabular-nums">
              {definition.scope === "industry"
                ? `${row.observed} 个行业 · 最低 ${row.required}`
                : displayValue(row.value, definition.unit)}
            </TableCell>
            <TableCell className="whitespace-nowrap">
              <Badge variant={row.status === "invalid" ? "destructive" : "outline"}>{statusNames[row.status]}</Badge>
            </TableCell>
          </TableRow>)}
      </DataTable>
      {data.industries.length ? <details onToggle={(event) => setIndustriesOpen(event.currentTarget.open)}>
        <summary className="cursor-pointer font-medium">行业因子明细</summary>
        {industriesOpen ? <IndustryFactors rows={data.industries} /> : null}
      </details> : null}
    </div> : null}
  </details>;
}

function IndustryFactors({ rows }: { rows: FactorSet["industries"] }) {
  const ordered = [...rows].sort((a, b) =>
    (b.rs20.value ?? -Infinity) - (a.rs20.value ?? -Infinity) || a.symbol.localeCompare(b.symbol),
  );
  return <DataTable aria-label="行业相对强度与持续率" rows={ordered} pageSize={15} initialSort={{ column: 1, direction: "descending" }} headerRowClassName="bg-muted/30"
    columns={[
      { label: "行业", value: r => r.name },
      { label: "20 日超额", value: r => r.rs20.status === "available" ? r.rs20.value : null, className: "whitespace-nowrap text-right" },
      { label: "10 日强势持续率", value: r => r.persistence10.status === "available" ? r.persistence10.value : null, className: "whitespace-nowrap text-right" },
    ]}>
    {(shown) => shown.map((row) => <TableRow key={row.symbol}>
        <TableCell className="whitespace-nowrap">{row.name}</TableCell>
        <TableCell className="whitespace-nowrap text-right tabular-nums">
          {row.rs20.status === "available" ? displayValue(row.rs20.value, "points") : statusNames[row.rs20.status]}
        </TableCell>
        <TableCell className="whitespace-nowrap text-right tabular-nums">
          {row.persistence10.status === "available"
            ? displayValue(row.persistence10.value, "ratio") : statusNames[row.persistence10.status]}
        </TableCell>
      </TableRow>)}
  </DataTable>;
}
