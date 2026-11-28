import { Badge } from "@/components/ui/badge";
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import type { FusionDetail } from "@/lib/api/research-fusion";

const percent = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 2 });
const number = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 2 });
const pct = (value: number | null) => value == null ? "—" : percent.format(value);
const armLabel = { q: "Q · 纯量化", qh: "QH · 量化＋主观过滤", h: "H · 独立主观" };

export function FusionResults({ report, origin }: {
  report: NonNullable<FusionDetail["report"]>; origin: FusionDetail["result_origin"];
}) {
  return <section aria-label="平行纸面对照结果" className="flex min-w-0 flex-col gap-3">
    <div className="flex flex-wrap items-center gap-2">
      <h4 className="font-medium">三组纸面对照</h4>
      <Badge variant="outline">{origin === "synthetic" ? "合成样本" : "项目来源样本"}</Badge>
    </div>
    <dl className="grid gap-3 text-sm sm:grid-cols-3">
      {([
        ["观察 / 判断 / 共同风控否决", `${report.opportunities} / ${report.judgments} / ${report.risk_vetoes}`],
        ["QH 相对 Q 的账户净收益差", pct(report.incremental_net_return)],
        ["Q 入选而 QH 过滤", report.hybrid_filtered],
        ["Q 入选但缺少主观判断", report.hybrid_missing_judgment],
        ["过滤后错过的正收益", report.hybrid_positive_missed],
        ["过滤后避开的亏损", report.hybrid_negative_avoided],
        ["过滤结果待齐", report.hybrid_unknown],
      ] as const).map(([label, value]) => <div key={label}><dt className="text-muted-foreground">{label}</dt>
        <dd className="font-medium tabular-nums">{value}</dd></div>)}
    </dl>
    <Table aria-label="量化及主观方案比较">
      <TableCaption>最大回撤和最差 5% 日均收益使用三组各自同起始资金的账户路径。机会层的错过收益使用同一笔假设交易净收益。</TableCaption>
      <TableHeader><TableRow>{[
        "方案", "入选 / 日均", "已知入选净收益均值 / 样本",
        "错过正收益数 / 均值 / 未知", "主观耗时（分钟）", "纪律遵循率 / 最低单日",
        "尝试覆盖 / 偏离", "成本后组合净收益", "最大回撤", "尾部日均收益", "账户会话完整度",
      ].map((label) => <TableHead scope="col" key={label}>{label}</TableHead>)}</TableRow></TableHeader>
      <TableBody>{report.arms.map((row) => <TableRow key={row.arm}>
        <TableCell>{armLabel[row.arm]}</TableCell><TableCell>{row.selected} / {number.format(row.opportunities_per_session)}</TableCell>
        <TableCell>{pct(row.mean_selected_return)} / {row.selected_outcomes}</TableCell>
        <TableCell>{row.positive_missed} / {pct(row.missed_return_mean)} / {row.missed_unknown}</TableCell>
        <TableCell>{row.research_minutes}</TableCell><TableCell>{pct(row.discipline_rate)} / {pct(row.worst_discipline_day_rate)}</TableCell>
        <TableCell>{row.discipline_covered} / {row.discipline_violations}</TableCell>
        <TableCell>{pct(row.net_return)}</TableCell><TableCell>{pct(row.drawdown)}</TableCell><TableCell>{pct(row.tail_loss)}</TableCell>
        <TableCell>{row.complete_sessions} / {report.portfolio_sessions}</TableCell>
      </TableRow>)}</TableBody>
    </Table>
  </section>;
}
