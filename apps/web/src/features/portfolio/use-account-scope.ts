import { useQuery } from "@tanstack/react-query";

import { fetchActualAccounts, fetchActualPortfolios } from "@/lib/api/portfolio-opening";

export function useAccountScope(
  { token, owner }: { token: string; owner: string },
  selection: { portfolio?: string; account?: string },
) {
  const portfolios = useQuery({
    queryKey: ["actual-portfolios", owner],
    queryFn: ({ signal }) => fetchActualPortfolios(token, signal),
    retry: false,
  });
  const portfolioOptions = portfolios.isError ? [] : (portfolios.data ?? []);
  const portfolio = selection.portfolio
    ? portfolioOptions.find((row) => row.id === selection.portfolio)
    : portfolioOptions[0];
  const accounts = useQuery({
    queryKey: ["actual-accounts", owner, portfolio?.id],
    queryFn: ({ signal }) => fetchActualAccounts(token, portfolio!.id, signal),
    enabled: Boolean(portfolio),
    retry: false,
  });
  // 深链失效时不回落到其他账户，避免把批次、估值或决定关联到错误账本。
  const accountOptions = accounts.isError
    ? []
    : (accounts.data ?? []).filter((row) => row.portfolio_id === portfolio?.id);
  const account = selection.account
    ? accountOptions.find((row) => row.id === selection.account)
    : accountOptions[0];
  return { portfolios, accounts, portfolioOptions, accountOptions, portfolio, account };
}
