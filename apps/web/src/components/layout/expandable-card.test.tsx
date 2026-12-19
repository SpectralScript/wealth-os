import { fireEvent, render, screen, within } from "@testing-library/react";
import { expect, it, vi } from "vitest";

import { ActionLink } from "./action-link";
import { ExpandableCard } from "./expandable-card";

it("折叠时保留摘要，展开按钮关联明细且不会提交外层表单", () => {
  const submit = vi.fn();
  render(
    <form onSubmit={submit}>
      <ExpandableCard title="运行检查" description="2 个实例" action="运行明细">
        <ActionLink href="/strategies/signals">核对信号</ActionLink>
      </ExpandableCard>
    </form>,
  );
  const button = screen.getByRole("button", { name: "查看运行明细" });
  const panel = document.getElementById(button.getAttribute("aria-controls")!)!;
  expect(button.getAttribute("aria-expanded")).toBe("false");
  expect(panel.hidden).toBe(true);
  expect(screen.getByText("2 个实例")).toBeTruthy();
  fireEvent.click(button);
  expect(button.getAttribute("aria-expanded")).toBe("true");
  expect(within(panel).getByRole("link", { name: "核对信号" }).getAttribute("href")).toBe("/strategies/signals");
  fireEvent.click(screen.getByRole("button", { name: "收起运行明细" }));
  expect(panel.hidden).toBe(true);
  expect(submit).not.toHaveBeenCalled();
});
