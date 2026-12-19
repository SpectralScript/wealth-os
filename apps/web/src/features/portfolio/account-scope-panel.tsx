import type { ReactNode } from "react";

import type { AccountPath } from "@/components/layout/account-pages";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Card, CardContent } from "@/components/ui/card";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { FieldGroup } from "@/components/ui/field";

import { AccountSelect } from "./account-select";
import { AccountWorkflow } from "./account-workflow";
import type { useAccountScope } from "./use-account-scope";

type Scope = ReturnType<typeof useAccountScope>;
type Selection = { portfolio: string | undefined; account: string | undefined };

export function AccountScopeFields({
  scope,
  prefix,
  onChange,
}: {
  scope: Scope;
  prefix: string;
  onChange: (next: Selection) => void;
}) {
  return (
    <FieldGroup layout="pair">
      <AccountSelect
        id={prefix + "-portfolio"}
        label="真实组合"
        value={scope.portfolio?.id}
        options={scope.portfolioOptions}
        onChange={(portfolio) => onChange({ portfolio, account: undefined })}
      />
      <AccountSelect
        id={prefix + "-account"}
        label="真实账户"
        value={scope.account?.id}
        options={scope.accountOptions}
        onChange={(account) => onChange({ portfolio: scope.portfolio?.id, account })}
      />
    </FieldGroup>
  );
}

export function AccountScopePanel({
  scope,
  current,
  selection,
  onChange,
  prefix,
  children,
}: {
  scope: Scope;
  current: AccountPath;
  selection: Partial<Selection>;
  onChange: (next: Selection) => void;
  prefix: string;
  children: ReactNode;
}) {
  const { portfolios, accounts, portfolioOptions, portfolio, account } = scope;
  return (
    <>
      <AccountWorkflow account={account} />
      {portfolios.isPending && <LoadingState>正在读取真实组合</LoadingState>}
      {portfolios.isError && (
        <ApiErrorAlert error={portfolios.error} onRetry={() => void portfolios.refetch()} />
      )}
      {portfolios.isSuccess && !portfolioOptions.length && children}
      {portfolioOptions.length > 0 && (
        <Card density="compact">
          <CardContent>
            <AccountScopeFields scope={scope} prefix={prefix} onChange={onChange} />
          </CardContent>
        </Card>
      )}
      {portfolioOptions.length > 0 && selection.portfolio && !portfolio && !portfolios.isFetching && (
        <EmptyState title="未找到所选组合">请重新选择本人组合。</EmptyState>
      )}
      {portfolio && accounts.isPending && <LoadingState>正在读取真实账户</LoadingState>}
      {portfolio && accounts.isError && (
        <ApiErrorAlert error={accounts.error} onRetry={() => void accounts.refetch()} />
      )}
      {portfolio && accounts.isSuccess && !account && !accounts.isFetching && (
        <EmptyState
          title={selection.account ? "未找到所选账户" : "当前组合暂无账户"}
          actionItems={
            current === "/portfolio/accounts"
              ? undefined
              : [{ href: "/portfolio/accounts", label: "前往组合账户" }]
          }
        >
          {selection.account ? "请重新选择当前组合内的账户。" : "请选择其他组合或登记真实账户。"}
        </EmptyState>
      )}
    </>
  );
}
