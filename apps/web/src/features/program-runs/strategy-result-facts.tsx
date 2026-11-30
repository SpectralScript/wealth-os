import { useState } from "react";

import { Fact } from "@/components/ui/fact-grid";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Pager } from "@/components/ui/cursor-pager";
import { EmptyState } from "@/components/ui/feedback-state";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";

import { strategyResultContract, strategyTargetUnits } from "./run-report-export";

const decisionNames: Record<string, string> = {
  hold: "保持",
  target_weights: "目标权重",
  target_quantities: "目标数量",
  buy: "买入意向",
  sell: "卖出意向",
};

type Signal = {
  signal_id: string;
  effective_at: string;
  kind: string;
  reason: string | null;
  targets: Record<string, string>;
};

const targetUnitLabels = {
  weight_fraction: "权重比值",
  asset_quantity: "资产数量单位",
};

export function StrategyResultFacts({ value }: { value: Record<string, unknown> }) {
  if (value.contract !== strategyResultContract || !Array.isArray(value.signals)) {
    return <Alert><AlertTitle>策略结果格式不可用</AlertTitle></Alert>;
  }
  const signals = value.signals as Signal[];
  const technicalSuccess = value.technical_status === "succeeded";
  const failure = value.failure as { code: string; stage: string } | null;
  const identity = value.fingerprint as Record<string, string>;
  return <section aria-label="策略技术结果" className="flex min-w-0 flex-col gap-4">
    <dl className="grid min-w-0 gap-3 text-sm sm:grid-cols-2">
      <Fact label="Runner 技术状态"><Badge variant={technicalSuccess ? "default" : "destructive"}>
        {technicalSuccess ? "技术执行成功" : "技术执行失败"}
      </Badge></Fact>
      <Fact label="逻辑时间">{String(value.logical_time)}</Fact>
      <Fact label="技术运行编号">{String(value.technical_run_id)}</Fact>
      <Fact label="技术记录摘要">{String(value.record_hash)}</Fact>
      <Fact label="策略实现摘要">{String(value.strategy_hash)}</Fact>
      {value.decision_hash ? <Fact label="决策摘要">{String(value.decision_hash)}</Fact> : null}
      <Fact label="固定输入摘要">{identity.input_bindings_hash}</Fact>
      <Fact label="Runner 环境摘要">{identity.environment_hash}</Fact>
    </dl>
    {failure ? <Alert variant="destructive">
      <AlertTitle>Runner 返回失败</AlertTitle>
      <AlertDescription>{failure.code} · {failure.stage}</AlertDescription>
    </Alert> : null}
    {signals.length ? <StrategySignalTable key={String(value.record_hash)} signals={signals} />
      : <EmptyState title="暂无研究信号">本次运行未产出研究信号。</EmptyState>}
  </section>;
}

function StrategySignalTable({ signals }: { signals: Signal[] }) {
  const [offset, setOffset] = useState(0);
  const pageSize = 10;
  const end = Math.min(offset + pageSize, signals.length);
  return (
    <section className="flex min-w-0 flex-col gap-3" aria-label="研究信号">
      <h4 className="text-base font-semibold">研究信号</h4>
      <p className="text-sm text-muted-foreground">
        目标值保留策略给定的精度，仅供研究。显示第 {offset + 1} 至 {end} 条，共 {signals.length} 条。
      </p>
      <Table aria-label="研究信号">
        <TableHeader><TableRow>
          <TableHead>决策</TableHead><TableHead>研究目标值与单位</TableHead><TableHead>信号证据</TableHead>
        </TableRow></TableHeader>
        <TableBody>
          {signals.slice(offset, end).map((signal) => {
            const unit = strategyTargetUnits[signal.kind];
            return <TableRow key={signal.signal_id}>
              <TableCell className="min-w-24 whitespace-normal">
                <p>{decisionNames[signal.kind] ?? signal.kind}</p>
                {signal.reason ? <p className="text-xs text-muted-foreground">{signal.reason}</p> : null}
              </TableCell>
              <TableCell className="min-w-24 whitespace-normal">
                {Object.keys(signal.targets).length ? <ul className="flex flex-col gap-1">
                  {Object.entries(signal.targets).map(([asset, target]) => (
                    <li key={asset} className="break-all">{asset} <span className="font-mono">{target}</span></li>
                  ))}
                </ul> : "—"}
                {unit ? <p className="text-xs text-muted-foreground">{targetUnitLabels[unit]}</p> : null}
              </TableCell>
              <TableCell className="min-w-28 whitespace-normal">
                <p className="break-all font-mono text-xs">{signal.signal_id}</p>
                <p className="break-all text-xs text-muted-foreground">{signal.effective_at}</p>
              </TableCell>
            </TableRow>;
          })}
        </TableBody>
      </Table>
      {signals.length > pageSize ? (
        <Pager cursor={offset ? String(offset) : ""} next={end < signals.length ? String(end) : null}
          onChange={(value) => setOffset(Number(value))} />
      ) : null}
    </section>
  );
}
