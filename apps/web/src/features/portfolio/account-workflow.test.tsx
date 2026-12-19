import { render, screen } from "@testing-library/react";
import { expect, it, vi } from "vitest";

import { AccountNavigation } from "@/components/layout/account-navigation";
import { accountHref, assetPages, decisionPages } from "@/components/layout/account-pages";

import { AccountWorkflow } from "./account-workflow";

it("资产与决策之间只传递当前账本，离开页面即清除", () => {
  const update = vi.fn();
  const view = render(
    <AccountNavigation.Provider value={update}>
      <AccountWorkflow account={{ id: "A&B", portfolio_id: "甲" }} />
    </AccountNavigation.Provider>,
  );
  const scope = new URLSearchParams({ portfolio: "甲", account: "A&B" }).toString();
  expect(update).toHaveBeenCalledWith(scope);
  expect(screen.queryByRole("navigation")).toBeNull();
  for (const { href } of [...assetPages,...decisionPages]) expect(accountHref(href, scope)).toBe(href + "?" + scope);
  expect(accountHref("/research/daily", scope)).toBe("/research/daily");
  expect(accountHref("/portfolio/resonance?mode=live", scope)).toBe("/portfolio/resonance?mode=live");
  view.unmount();
  expect(update).toHaveBeenLastCalledWith("");
});
