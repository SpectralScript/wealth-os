import { WorkspaceBoardTable } from "@/components/layout/workspace-board-table";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { FactGrid } from "@/components/ui/fact-grid";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import type { OpenApiSchemas } from "@/types/openapi.generated";

type Forward = OpenApiSchemas["StockSelectionForwardRead"];
const number = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 3 });
const percent = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 2, signDisplay: "exceptZero" });
const variants = [
  { model: "frozen", name: "冻结基线", implementation: "原排序分数" },
  { model: "matched_frozen", name: "暴露匹配基线", implementation: "原排序分数，行业与市值配额" },
  { model: "candidate", name: "优化候选", implementation: "组内排序 75% ＋ 回归 25%" },
  { model: "matched_momentum", name: "同暴露动量对照", implementation: "20 日动量，使用相同配额" },
];
const states = {
  collecting: "前向证据积累中",
  execution_unverified: "排序样本已到齐，执行证据待复核",
  review: "达到登记复核门槛，待人工复核",
  no_increment: "本轮未观察到共同排序和净收益增量",
};

export function StockSelectionForward({ forward }: { forward: Forward }) {
  const report = forward.report;
  return <Card>
    <CardHeader>
      <CardTitle asChild><h2>优化前后对比</h2></CardTitle>
      <CardDescription>冻结后按申万一级行业和形成日市值三分组比较。账户统一采用 100 万元模拟本金、60 个等权目标名额和次日开盘执行。</CardDescription>
    </CardHeader>
    <CardContent className="grid gap-4">
      {report ? <>
        <FactGrid facts={[
          { label: "基线冻结截至", value: report.frozen_through },
          { label: "最近已同步行情", value: report.as_of },
          { label: "冻结分数复现股票", value: number.format(report.verified_securities) },
          { label: "前向形成 / 成熟截面", value: `${report.observations} / ${report.paired_ranking_dates}` },
          { label: "实用性结论", value: states[report.readiness] },
        ]} />
        <WorkspaceBoardTable label="S01 前向共同样本对比"
          rows={variants.map((row) => ({ ...row, ranking: report.ranking.find((m) => m.model === row.model),
            ledger: report.account.find((m) => m.model === row.model) }))} rowKey={(row) => row.model} columns={[
          { id: "model", label: "版本", render: (row) => row.name },
          { id: "implementation", label: "信号口径", render: (row) => row.implementation },
          { id: "rank", label: "前向 Rank IC", numeric: true, render: (row) => row.ranking?.rank_ic == null ? "—" : number.format(row.ranking.rank_ic) },
          { id: "pairs", label: "成熟配对", numeric: true, render: (row) => row.ranking?.pairs == null ? "—" : number.format(row.ranking.pairs) },
          { id: "net", label: "扣费后收益", numeric: true, render: (row) => row.ledger == null ? "—" : percent.format(row.ledger.net_return) },
          { id: "drawdown", label: "最大回撤", numeric: true, render: (row) => row.ledger == null ? "—" : percent.format(row.ledger.max_drawdown) },
          { id: "fees", label: "交易费用（元）", numeric: true, render: (row) => row.ledger == null ? "—" : number.format(row.ledger.fees) },
          { id: "orders", label: "成交 / 未成交", numeric: true, render: (row) => row.ledger == null ? "—"
            : `${number.format(row.ledger.filled_orders)} / ${number.format(row.ledger.blocked_orders)}` },
          { id: "capacity", label: "成交容量口径", render: (row) => row.ledger == null ? "—"
            : row.ledger.capacity_basis === "opening_auction" ? "开盘竞价成交量" : "滞后 ADV20 压力情景" },
        ]} />
        {report.blockers.length ? <ul className="grid gap-1 text-sm text-muted-foreground">
          {report.blockers.map((item) => <li key={item}>{item}</li>)}
        </ul> : null}
      </> : forward.state === "pending" ? <LoadingState>正在核对前向样本和冻结基线</LoadingState>
        : <EmptyState title="暂无前向对比结果">{forward.message}</EmptyState>}
    </CardContent>
  </Card>;
}
