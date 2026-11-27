"use client";

import { useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import type { OpenApiSchemas } from "@/types/openapi.generated";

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
        P0 缺口 · {blocking.map((row) => row.definition.label).join("、")}
      </p> : null}
      <Table aria-label="市场环境核心因子">
        <TableHeader><TableRow className="bg-muted/30">
          <TableHead>核心因子</TableHead>
          <TableHead className="whitespace-nowrap">周期</TableHead>
          <TableHead className="whitespace-nowrap">优先级</TableHead>
          <TableHead className="whitespace-nowrap text-right">观测值 / 覆盖</TableHead>
          <TableHead className="whitespace-nowrap">状态</TableHead>
        </TableRow></TableHeader>
        <TableBody>{data.factors.map(({ definition, ...row }) => <TableRow key={definition.id}>
          <TableCell className="min-w-44">
            <span className="font-medium">{definition.label}</span>
            <span className="block break-all font-mono text-xs text-muted-foreground">{definition.id}</span>
            <span className="block text-xs text-muted-foreground">{definition.source}</span>
          </TableCell>
          <TableCell className="whitespace-nowrap">
            {definition.sessions === 1 && definition.unit === "ratio" ? "当日" : `${definition.sessions} 日`}
          </TableCell>
          <TableCell>{definition.priority}</TableCell>
          <TableCell className="whitespace-nowrap text-right tabular-nums">
            {definition.scope === "industry"
              ? `${row.observed} 个行业 · 最低 ${row.required}`
              : displayValue(row.value, definition.unit)}
          </TableCell>
          <TableCell className="whitespace-nowrap">
            <Badge variant={row.status === "invalid" ? "destructive" : "outline"}>{statusNames[row.status]}</Badge>
          </TableCell>
        </TableRow>)}</TableBody>
      </Table>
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
  return <Table aria-label="行业相对强度与持续率">
    <TableHeader><TableRow className="bg-muted/30">
      <TableHead>行业</TableHead>
      <TableHead className="whitespace-nowrap text-right">20 日超额</TableHead>
      <TableHead className="whitespace-nowrap text-right">10 日强势持续率</TableHead>
    </TableRow></TableHeader>
    <TableBody>{ordered.map((row) => <TableRow key={row.symbol}>
      <TableCell className="whitespace-nowrap">{row.name}</TableCell>
      <TableCell className="whitespace-nowrap text-right tabular-nums">
        {row.rs20.status === "available" ? displayValue(row.rs20.value, "points") : statusNames[row.rs20.status]}
      </TableCell>
      <TableCell className="whitespace-nowrap text-right tabular-nums">
        {row.persistence10.status === "available"
          ? displayValue(row.persistence10.value, "ratio") : statusNames[row.persistence10.status]}
      </TableCell>
    </TableRow>)}</TableBody>
  </Table>;
}
