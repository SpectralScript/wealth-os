import { useSecurityLabel } from "@/features/market/stock-label";
import { instrumentLink } from "@/features/market/instrument-link";
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Card, CardContent, CardHeading } from "@/components/ui/card";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { LoadingState } from "@/components/ui/feedback-state";
import { SelectField } from "@/components/ui/select-field";
import { AccountScopeFields } from "@/features/portfolio/account-scope-panel";
import { useAccountScope } from "@/features/portfolio/use-account-scope";
import { MethodAllocations } from "@/features/portfolio/method-allocations";
import { readMethods, type ActualAccount } from "@/lib/api/portfolio-opening";
import { getJson } from "@/lib/api/core";
import { pct, money } from "@/features/resonance/model";
import { formatChinaDateTime } from "@/lib/time";
import { SummaryTable } from "@/components/ui/summary-table";
import { Go } from "./shared";
import { path } from "./model";

type Props = { token: string; owner: string; write: boolean };
export function Actual({ owner, token, write }: Props) {
  const [portfolio, selectPortfolio] = useState("");
  const [account, selectAccount] = useState("");
  const scope = useAccountScope({ owner, token }, { portfolio, account });
  const error = scope.portfolios.error || scope.accounts.error;
  return (
    <Card>
      <CardHeading title="真实账户与方法归属"
        description="按已确认账本拆分主观、量化与未分配批次。实际损益独立核对，不与纸面实验相加。" />
      <CardContent layout="grid" spacing="compact">
        {error ? (
          <ApiErrorAlert error={error} />
        ) : scope.portfolios.isLoading || scope.accounts.isLoading ? (
          <LoadingState>读取本人账户</LoadingState>
        ) : (
          <>
            {scope.portfolioOptions.length > 0 && (
              <AccountScopeFields
                scope={scope}
                prefix="strategy-actual"
                onChange={(next) => {
                  selectPortfolio(next.portfolio ?? "");
                  selectAccount(next.account ?? "");
                }}
              />
            )}
            {scope.account ? (
              <Book key={scope.account.id} {...{ owner, token, write }} account={scope.account} />
            ) : (
              <Go href="/portfolio/accounts">查看账户与持仓</Go>
            )}
          </>
        )}
      </CardContent>
    </Card>
  );
}

function Book({ account, owner, token, write }: Props & { account: ActualAccount }) {
  const data = useQuery({
    queryKey: ["methods", owner, account.id, null],
    retry: false,
    queryFn: ({ signal }) => readMethods(account, token, null, signal),
  });
  if (data.error) return <ApiErrorAlert error={data.error} />;
  if (!data.data) return <LoadingState>读取已确认批次</LoadingState>;
  const lots = data.data.items.filter((i) => i.kind === "lot" && Number(i.quantity) > 0);
  const etfs = Array.from(
    new Set(lots.map((l) => l.symbol).filter((s) => /^(5\d{5}\.SH|1[56]\d{4}\.SZ)$/.test(s))),
  );
  const direct = new Set(lots.map((l) => l.symbol));
  return (
    <>
      <SummaryTable
        title="实际账本"
        headers={["归属", "现金", "持仓成本", "已实现损益（" + account.currency + "）"]}
        numeric={[1, 2, 3]}
        rows={data.data.totals.map((t) => [
          { manual: "主观投资", quant: "量化交易", unassigned: "未分配" }[t.method],
          money(Number(t.cash)),
          money(Number(t.cost)),
          money(Number(t.realized)),
        ])}
      />
      <MethodAllocations account={account} owner={owner} token={token} canWrite={write} />
      {etfs.length > 0 && <Lookthrough {...{ owner, token, etfs, direct }} />}
      <Go
        href={
          "/reviews/decisions?" + new URLSearchParams({ portfolio: account.portfolio_id, account: account.id })
        }
      >
        复核实际成交与未成交原因
      </Go>
    </>
  );
}
type Disclosure = { version: string; period: string; known: string; weights: Record<string, number> };
function Lookthrough({
  owner,
  token,
  etfs,
  direct,
}: {
  owner: string;
  token: string;
  etfs: string[];
  direct: Set<string>;
}) {
  const stockLabel = useSecurityLabel();
  const [symbol, choose] = useState(etfs[0]);
  const [ref, bind] = useState("");
  const refs = useQuery({
    queryKey: ["etf-versions", owner],
    queryFn: ({ signal }) => getJson<{ id: string; label: string }[]>(path + "/etf/versions/list", token, signal),
  });
  const read = useQuery({
    queryKey: ["etf-weights", owner, ref, symbol],
    queryFn: ({ signal }) => getJson<Disclosure>(path + "/etf/" + ref + "/" + symbol, token, signal),
    enabled: !!ref && etfs.includes(symbol),
    retry: false,
  });
  const d = read.data;
  return (
    <>
      <SelectField
        label="ETF 股票部分穿透"
        options={etfs.map((value) => ({ label: stockLabel(value), value }))}
        description={instrumentLink(symbol)}
        value={symbol}
        onChange={choose}
      />
      {refs.data?.length ? (
        <SelectField
          label="本人固定披露版本"
          placeholder="选择已核验的版本"
          value={ref}
          options={refs.data.map((r) => ({ value: r.id, label: r.label + " · " + r.id.slice(0, 8) }))}
          onChange={bind}
        />
      ) : (
        <Go href="/data/assets">检查完整持仓披露与固定版本</Go>
      )}
      {refs.error && <ApiErrorAlert error={refs.error} />}
      {read.isLoading && <LoadingState>核验股票成分</LoadingState>}
      {read.error ? (
        <ApiErrorAlert error={read.error} />
      ) : (
        d && (
          <>
            <p>
              报告期 {d.period} · 已知于 {formatChinaDateTime(d.known)} · {d.version.slice(0, 16)}
              。仅为披露股票部分内的权重，不代表今日整只基金。
            </p>
            <SummaryTable
              title="与直接持仓重叠"
              headers={["成分", "股票部分权重", "直接持有"]}
              numeric={[1]}
              rows={Object.entries(d.weights)
                .sort((a, b) => Number(direct.has(b[0])) - Number(direct.has(a[0])) || b[1] - a[1])
                .map(([code, w]) => [instrumentLink(code), pct(w), direct.has(code) ? "是" : "否"])}
            />
          </>
        )
      )}
    </>
  );
}
