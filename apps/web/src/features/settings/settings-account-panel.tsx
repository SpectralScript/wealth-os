import Link from "next/link";

import { Button } from "@/components/ui/button";
import { EmptyActionGroup } from "@/components/ui/feedback-state";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import type { SettingsOverviewRead } from "@/types/settings";
import { PortfolioSetupDialog } from "@/features/trading/portfolio-setup-dialog";

import { SettingsAccountCreateDialog } from "./settings-account-create-dialog";
import { accountTypeText, formatDateTime, formatMoney } from "./settings-format";
import { SettingsEmptyState, SettingsSection } from "./settings-workspace-frame";

type SettingsAccountPanelProps = {
  accessToken: string;
  externalExecutionClosed?: boolean;
  onCreated: () => Promise<void> | void;
  overview: SettingsOverviewRead | null;
};

export function SettingsAccountPanel({
  accessToken,
  externalExecutionClosed = false,
  onCreated,
  overview,
}: SettingsAccountPanelProps) {
  if (!overview) {
    return null;
  }
  const canManage = overview.user.roles.some((role) => role === "admin" || role === "trader");

  return (
    <SettingsSection
      description={externalExecutionClosed
        ? "账本账户记录 WealthOS 内部现金和持仓归属，不配置券商连接、凭证或交易准入。"
        : "账本账户记录现金和持仓归属，不等同于券商连接；交易执行前应同时确认账本账户和连接状态。"}
      title="账本账户"
    >
      {overview.accounts.length > 0 ? (
        <div className="flex flex-col gap-3">
          <div className="flex justify-end">
            <SettingsAccountCreateDialog
              accessToken={accessToken}
              accounts={overview.accounts}
              canManage={canManage}
              onCreated={onCreated}
            />
          </div>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>账户</TableHead>
                <TableHead>账户分组</TableHead>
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
                  <TableCell>{formatMoney(account.cash_balance)}</TableCell>
                  <TableCell>{formatMoney(account.available_cash)}</TableCell>
                  <TableCell>{formatDateTime(account.updated_at)}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      ) : (
        <SettingsEmptyState title="暂无账本账户"
          action={
            <EmptyActionGroup label="账本账户恢复路径">
              <PortfolioSetupDialog accessToken={accessToken} compact onCreated={onCreated} />
              <Button asChild size="sm" variant="outline">
                <Link href="/trading/positions">查看账户与持仓</Link>
              </Button>
              {externalExecutionClosed ? null : (
                <Button asChild size="sm" variant="outline">
                  <Link href="/trading/plans">查看交易计划</Link>
                </Button>
              )}
            </EmptyActionGroup>
          }
        >
            {externalExecutionClosed
              ? "暂无账本账户。先创建组合和现金账户，再进入持仓、风险与复盘流程。"
              : "暂无账本账户。先创建模拟组合和现金账户，再进入持仓、计划、风控与复盘流程。"}
        </SettingsEmptyState>
      )}
    </SettingsSection>
  );
}
