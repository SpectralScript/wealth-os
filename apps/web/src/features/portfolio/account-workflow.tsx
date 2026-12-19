import { useContext, useEffect } from "react";

import { AccountNavigation } from "@/components/layout/account-navigation";

export function AccountWorkflow({
  account,
}: {
  account?: { id: string; portfolio_id: string };
}) {
  const setScope = useContext(AccountNavigation);
  const scope = account
    ? new URLSearchParams({ portfolio: account.portfolio_id, account: account.id }).toString()
    : "";
  useEffect(() => {
    setScope?.(scope);
    return () => setScope?.("");
  }, [scope, setScope]);
  return null;
}
