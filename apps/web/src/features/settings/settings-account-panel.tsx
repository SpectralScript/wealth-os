import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import type { SettingsOverviewRead } from "@/types/settings";

import { accountTypeText, formatDateTime } from "./settings-format";
import { SettingsEmptyState, SettingsSection } from "./settings-workspace-frame";

type SettingsAccountPanelProps = {
  overview: SettingsOverviewRead | null;
};

export function SettingsAccountPanel({ overview }: SettingsAccountPanelProps) {
  if (!overview) {
    return null;
  }

  return (
    <SettingsSection
      description="账本账户记录组合下的现金和持仓归属，不等同于券商连接；交易执行前应同时确认账本账户和连接状态。"
      title="账本账户"
    >
      {overview.accounts.length > 0 ? (
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>账户</TableHead>
              <TableHead>组合</TableHead>
              <TableHead>类型</TableHead>
              <TableHead>币种</TableHead>
              <TableHead>现金余额</TableHead>
              <TableHead>可用现金</TableHead>
              <TableHead>最近更新</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {overview.accounts.map((account) => (
              <TableRow key={account.id}>
                <TableCell className="font-medium text-foreground">{account.name}</TableCell>
                <TableCell>{account.portfolio_name}</TableCell>
                <TableCell>{accountTypeText(account.account_type)}</TableCell>
                <TableCell>{account.currency}</TableCell>
                <TableCell>{account.cash_balance}</TableCell>
                <TableCell>{account.available_cash}</TableCell>
                <TableCell>{formatDateTime(account.updated_at)}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      ) : (
        <SettingsEmptyState>暂无账本账户。</SettingsEmptyState>
      )}
    </SettingsSection>
  );
}
