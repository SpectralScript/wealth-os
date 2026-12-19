import { useStockLabel } from "@/features/market/stock-label";
import { Fact, FactGrid } from "@/components/ui/fact-grid";

export function FactorEvaluationFacts({ result }: { result: Record<string, unknown> }) {
  const stockLabel = useStockLabel();
  const input = result.input as Record<string, unknown>;
  const summary = result.summary as Record<string, unknown>;
  const settings = input.parameters as Record<string, unknown>;
  const selection = input.selection as { symbols: string[]; start: string; end: string };
  return (
    <FactGrid columns={2} className="gap-3">
      <Fact label="实际因子">{String(input.factor)}</Fact>
      <Fact label="实际证券">{selection.symbols.map((code) => stockLabel(code)).join("、")}</Fact>
      <Fact label="实际样本区间">{selection.start} 至 {selection.end}（左闭右开）</Fact>
      <Fact label="实际收益周期">{String(settings.horizon)} 个交易日</Fact>
      <Fact label="有效配对数">{String(summary.paired_count)}</Fact>
      <Fact label="有效 IC 截面数">{String(summary.ic_section_count)}</Fact>
      <Fact label="实际收益标签">{String(input.label)}</Fact>
    </FactGrid>
  );
}
