"use client";

import { Button } from "@/components/ui/button";
import { DataTable } from "@/components/ui/data-table";
import {
  Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle, DialogTrigger,
} from "@/components/ui/dialog";
import { EmptyState } from "@/components/ui/feedback-state";
import { TableCell, TableHead, TableRow } from "@/components/ui/table";
import type { OpenApiSchemas } from "@/types/openapi.generated";

type Industry = OpenApiSchemas["MarketVolumeIndustryRead"];
type Rank = Industry & { rank: number };

const ratio = new Intl.NumberFormat("zh-CN", { minimumFractionDigits: 2, maximumFractionDigits: 4 });
const percent = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 1 });
const columns = [
  { id: "rank", label: "排名", value: (row: Rank) => row.rank, numeric: true },
  { id: "industry", label: "申万行业", value: (row: Rank) => row.name },
  { id: "ratio", label: "行业量比", value: (row: Rank) => row.volume_ratio, numeric: true,
    firstDirection: "descending" },
  { id: "breakout", label: "行业放量占比", value: (row: Rank) => row.breakout_ratio, numeric: true,
    firstDirection: "descending" },
  { id: "breakoutMembers", label: "放量股数", value: (row: Rank) => row.breakout_members, numeric: true,
    firstDirection: "descending" },
  { id: "covered", label: "有效成分股", value: (row: Rank) => row.analyzed_members, numeric: true,
    firstDirection: "descending" },
] as const;

export function MarketVolumeIndustryRanking({ industries, tradeDate, level }: {
  industries: readonly Industry[];
  tradeDate: string;
  level: 1 | 2;
}) {
  const rows = industries.map((industry, index) => ({ ...industry, rank: index + 1 }));
  const industryLabel = level === 2 ? "二级行业" : "一级行业";
  return <Dialog>
    <DialogTrigger asChild>
      <Button type="button" variant="outline" size="sm">{industryLabel}放量榜（{rows.length}）</Button>
    </DialogTrigger>
    <DialogContent size="wide" bodyClassName="p-4 sm:p-5">
      <DialogHeader>
        <DialogTitle>申万{industryLabel}放量榜</DialogTitle>
        <DialogDescription>{tradeDate} 收盘 · 量比大于 1.00 倍</DialogDescription>
      </DialogHeader>
      {rows.length ? <DataTable aria-label="行业放量排名" scrollLabel="滚动查看行业放量排名"
        columns={columns} rows={rows} density="compact" initialSort={{ column: "rank", direction: "ascending" }}>
        {(ranked) => ranked.map((row) => <TableRow key={row.code}>
          <TableCell numeric>{row.rank}</TableCell>
          <TableHead scope="row" className="whitespace-nowrap">{row.name}</TableHead>
          <TableCell numeric>{ratio.format(row.volume_ratio)} 倍</TableCell>
          <TableCell numeric>{percent.format(row.breakout_ratio)}</TableCell>
          <TableCell numeric>{row.breakout_members}</TableCell>
          <TableCell numeric>{row.analyzed_members} / {row.total_members}</TableCell>
        </TableRow>)}
      </DataTable> : <EmptyState title="当日没有行业量比大于 1.00 倍" />}
    </DialogContent>
  </Dialog>;
}
