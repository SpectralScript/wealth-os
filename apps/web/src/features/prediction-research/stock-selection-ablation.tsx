import { WorkspaceBoardTable } from "@/components/layout/workspace-board-table";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { FactGrid } from "@/components/ui/fact-grid";
import type { OpenApiSchemas } from "@/types/openapi.generated";
import { ModelMetricBars } from "./model-metric-bars";

type Report = OpenApiSchemas["StockSelectionAblationRead"];
const percent = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 2 });
const number = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 3 });
const names = { frozen: "冻结基线", deduplicated: "成交额去重", head_labels: "前排标签细分", industry: "行业相对特征" };

export function StockSelectionAblation({ report }: { report: Report }) {
  const rows = report.versions.map((version) => ({ ...version, name: names[version.model] }));
  return <Card id="s01-round-one" className="scroll-mt-4">
    <CardHeader>
      <CardTitle asChild><h2>第一轮独立对照</h2></CardTitle>
      <CardDescription>20 日模型的历史样本外对照。三个候选分别与同一冻结版本比较。</CardDescription>
    </CardHeader>
    <CardContent className="grid gap-4">
      <FactGrid facts={[
        { label: "样本外形成日", value: `${report.first_date} 至 ${report.last_date}` },
        { label: "成熟截面 / 有效配对", value: `${number.format(report.sections)} / ${number.format(report.pairs)}` },
        { label: "弱势截面 / 账户日", value: `${report.weak_sections} / ${report.weak_account_days}` },
        { label: "换仓次数 / 账户结算日", value: `${report.rebalances} / ${report.account_end}` },
      ]} />
      <div className="grid gap-4 lg:grid-cols-3">
        <ModelMetricBars label="前 60 名命中率" rows={rows.map((row) => ({ name: row.name, value: row.top60_precision }))} format={percent.format} />
        <ModelMetricBars label="同配额扣费后收益" rows={rows.map((row) => ({ name: row.name, value: row.net_return }))} format={percent.format} />
        <ModelMetricBars label="弱势日扣费后收益" rows={rows.map((row) => ({ name: row.name, value: row.weak_net_return }))} format={percent.format} />
      </div>
      <WorkspaceBoardTable label="第一轮版本对比" rows={rows} rowKey={(row) => row.model} columns={[
        { id: "version", label: "版本", render: (row) => row.name },
        { id: "features", label: "特征数", numeric: true, render: (row) => number.format(row.features) },
        { id: "precision", label: "前 60 名命中率", numeric: true, render: (row) => percent.format(row.top60_precision) },
        { id: "quintile", label: "前 60 名进入前 20%", numeric: true, render: (row) => percent.format(row.top60_quintile_rate) },
        { id: "weak", label: "弱势截面命中率", numeric: true, render: (row) => percent.format(row.weak_top60_precision) },
        { id: "coverage", label: "前 60 名报价覆盖", numeric: true, render: (row) => percent.format(row.top60_quote_coverage) },
        { id: "ic", label: "Rank IC", numeric: true, render: (row) => number.format(row.rank_ic) },
        { id: "net", label: "同配额扣费后收益", numeric: true, render: (row) => percent.format(row.net_return) },
        { id: "delta", label: "较基线（百分点）", numeric: true, render: (row) => number.format(row.net_delta * 100) },
        { id: "weak-net", label: "弱势日净收益", numeric: true, render: (row) => percent.format(row.weak_net_return) },
        { id: "drawdown", label: "最大回撤", numeric: true, render: (row) => percent.format(row.drawdown) },
        { id: "fees", label: "交易费用（元）", numeric: true, render: (row) => number.format(row.fees) },
        { id: "exposure", label: "实际暴露最大差", numeric: true, render: (row) => percent.format(row.exposure_gap) },
      ]} />
      <p className="text-sm font-medium">{report.conclusion}</p>
      <ul className="grid gap-1 text-sm text-muted-foreground">
        {report.evidence_notes.map((note) => <li key={note}>{note}</li>)}
      </ul>
    </CardContent>
  </Card>;
}
