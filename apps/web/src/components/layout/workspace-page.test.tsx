import { render, screen, within } from "@testing-library/react";
import { expect, it } from "vitest";

import { InlineGroup } from "./inline-group";
import { PageSectionLinks } from "./page-section-links";
import { WorkspacePage } from "./workspace-page";

it("工作区按标题、导航和内容的顺序排列，嵌入时沿用外层标题", () => {
  const { container } = render(
    <WorkspacePage
      title="投资研究"
      actionItems={[{ href: "/home", label: "返回工作台" }]}
      navigation={
        <PageSectionLinks
          label="研究导航"
          variant="tabs"
          activeHref="/research/daily"
          items={[{ href: "/research/daily", label: "日常研究" }]}
        />
      }
    >
      <WorkspacePage title="研究详情" embedded>
        <InlineGroup role="group" aria-label="当前范围">
          全部市场
        </InlineGroup>
      </WorkspacePage>
    </WorkspacePage>,
  );
  expect(screen.getAllByRole("heading", { level: 1 })).toHaveLength(1);
  expect(screen.getByRole("heading", { name: "投资研究" })).toBeTruthy();
  expect(screen.getByRole("link", { name: "返回工作台" }).getAttribute("href")).toBe("/home");
  const action = screen.getByRole("link", { name: "返回工作台" });
  expect(action.closest('[data-slot="card"]')).toBeTruthy();
  const nav = screen.getByRole("navigation", { name: "研究导航" });
  expect(within(nav).getByRole("link").getAttribute("aria-current")).toBe("page");
  expect(container.firstElementChild?.children[1]).toBe(nav);
  expect(screen.getByRole("group", { name: "当前范围" }).textContent).toBe("全部市场");
});

it("跨页面操作组放入独立内容区，保留导航语义", () => {
  render(<PageSectionLinks label="研究工具" items={[{ href: "/quant/routing", label: "策略路由" }]} />);
  const link = within(screen.getByRole("navigation", { name: "研究工具" })).getByRole("link");
  expect(link.closest('[data-slot="card"]')).toBeTruthy();
  expect(link.getAttribute("href")).toBe("/quant/routing");
});

it("切换操作和状态时标题始终复用同一张卡片", () => {
  const view = render(<WorkspacePage title="策略运行"><div>历史回放</div></WorkspacePage>);
  const card = screen.getByRole("heading", { level: 1 }).closest('[data-slot="card"]');
  expect(card?.hasAttribute("data-workspace-header")).toBe(true);
  for (const actions of [false, null, <span key="action">市场驾驶舱</span>]) {
    view.rerender(
      <WorkspacePage title="策略运行" actions={actions} actionItems={[]}>
        <div>历史回放</div>
      </WorkspacePage>,
    );
    expect(screen.getByRole("heading", { level: 1 }).closest('[data-slot="card"]')).toBe(card);
    expect(view.container.querySelectorAll("[data-workspace-header]")).toHaveLength(1);
  }
});
