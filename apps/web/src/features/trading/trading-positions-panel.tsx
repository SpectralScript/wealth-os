import { Card, CardContent } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/feedback-state";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import type { TradingOverviewRead } from "@/types/trading";

import { formatPercent } from "./trading-format";
import { TradingSection } from "./trading-workspace-frame";

type TradingPositionsPanelProps = {
  overview: TradingOverviewRead;
};

export function TradingPositionsPanel({ overview }: TradingPositionsPanelProps) {
  return (
    <>
      <TradingSection
        description="统一查看交易账户的现金余额、可用资金和账户属性。"
        title="资金概况"
      >
        <div className="grid gap-3 lg:grid-cols-3">
          {overview.accounts.map((account) => (
            <Card className="bg-muted/20 shadow-none" key={account.id}>
              <CardContent className="p-4">
                <p className="text-sm font-semibold text-foreground">{account.name}</p>
                <p className="mt-1 text-xs text-muted-foreground">
                  {account.account_type} · {account.currency}
                </p>
                <div className="mt-4 grid gap-2 text-sm">
                  <p className="flex justify-between gap-3">
                    <span className="text-muted-foreground">现金余额</span>
                    <span className="font-medium text-foreground">{account.cash_balance}</span>
                  </p>
                  <p className="flex justify-between gap-3">
                    <span className="text-muted-foreground">可用现金</span>
                    <span className="font-medium text-foreground">{account.available_cash}</span>
                  </p>
                </div>
              </CardContent>
            </Card>
          ))}
          {overview.accounts.length === 0 ? (
            <EmptyState>暂无账户资金记录。</EmptyState>
          ) : null}
        </div>
      </TradingSection>

      <TradingSection
        description="以交易可用性为核心展示持仓数量、可用持仓、成本、价格和市值。"
        title="持仓明细"
      >
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>证券</TableHead>
              <TableHead>市场</TableHead>
              <TableHead>行业</TableHead>
              <TableHead>数量</TableHead>
              <TableHead>可卖</TableHead>
              <TableHead>成本</TableHead>
              <TableHead>最新价</TableHead>
              <TableHead>市值</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {overview.positions.map((position) => (
              <TableRow key={position.id}>
                <TableCell className="font-medium text-foreground">{position.symbol}</TableCell>
                <TableCell>{position.market}</TableCell>
                <TableCell>{position.industry ?? "未分类"}</TableCell>
                <TableCell>{position.quantity}</TableCell>
                <TableCell>{position.available_quantity}</TableCell>
                <TableCell>{position.average_cost}</TableCell>
                <TableCell>{position.last_price}</TableCell>
                <TableCell>{position.market_value}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
        {overview.positions.length === 0 ? (
          <EmptyState>暂无持仓记录。</EmptyState>
        ) : null}
      </TradingSection>

      <TradingSection title="暴露结构">
        <div className="grid gap-4 lg:grid-cols-2">
          <ExposureList title="市场暴露" values={overview.portfolio_summary?.market_exposure ?? {}} />
          <ExposureList title="行业暴露" values={overview.portfolio_summary?.industry_exposure ?? {}} />
        </div>
      </TradingSection>
    </>
  );
}

function ExposureList({ title, values }: { title: string; values: Record<string, string> }) {
  const entries = Object.entries(values).sort(([left], [right]) =>
    left.localeCompare(right, "zh-Hans-CN"),
  );
  return (
    <Card className="bg-muted/20 shadow-none">
      <CardContent className="p-4">
        <h4 className="text-sm font-semibold text-foreground">{title}</h4>
        <div className="mt-3 flex flex-col gap-2">
          {entries.map(([label, value]) => (
            <div className="flex items-center justify-between gap-4 text-sm" key={label}>
              <span className="font-medium text-foreground">{label}</span>
              <span className="text-muted-foreground">{formatPercent(value)}</span>
            </div>
          ))}
          {entries.length === 0 ? (
            <EmptyState>暂无暴露数据。</EmptyState>
          ) : null}
        </div>
      </CardContent>
    </Card>
  );
}
