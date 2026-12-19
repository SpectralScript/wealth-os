import "@testing-library/jest-dom/vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { expect, it, vi } from "vitest";

import { Pager, useCursorPager } from "./cursor-pager";
import { TablePagination } from "./table-pagination";

it("页码窗口只渲染相邻页，跳页拒绝越界并与外层业务表单隔离", () => {
  const change = vi.fn();
  const submit = vi.fn();
  render(<form onSubmit={submit}>
    <TablePagination label="明细" page={42} total={10000} pageSize={10} onPageChange={change} />
  </form>);
  expect(screen.getByRole("button", { name: "第 43 页" })).toHaveAttribute("aria-current", "page");
  fireEvent.click(screen.getByRole("button", { name: "第 44 页" }));
  expect(change).toHaveBeenCalledWith(43);
  expect(screen.queryByRole("combobox")).toBeNull();
  const jump = screen.getByLabelText("跳转到页码");
  fireEvent.change(jump, { target: { value: "1001" } });
  expect(screen.getByRole("button", { name: "跳转" })).toBeDisabled();
  fireEvent.keyDown(jump, { key: "Enter" });
  expect(change).toHaveBeenCalledTimes(1);
  expect(jump.closest("form")?.checkValidity()).toBe(true);
  fireEvent.change(jump, { target: { value: "900" } });
  fireEvent.keyDown(jump, { key: "Enter" });
  expect(change).toHaveBeenLastCalledWith(899);
  expect(submit).not.toHaveBeenCalled();
});

function CursorList({ pending = false }: { pending?: boolean }) {
  const [value, change, path] = useCursorPager();
  const next = value === "" ? "a" : value === "a" ? "b" : null;
  return <>{value || "起点"}{!pending && <Pager label="研究" path={path} next={next} onChange={change} />}</>;
}

it("游标列表加载时卸载分页栏仍能逐页返回，未知末页时仅展示可达页", () => {
  const { rerender } = render(<CursorList />);
  const click = (name: string) => fireEvent.click(screen.getByRole("button", { name }));
  expect(screen.queryByRole("button", { name: "末页" })).toBeNull();
  click("下一页");
  rerender(<CursorList pending />);
  rerender(<CursorList />);
  click("下一页");
  expect(screen.getByRole("button", { name: "下一页" })).toBeDisabled();
  expect(screen.getByRole("status")).toHaveTextContent("第 3 页，共 3 页");
  click("上一页");
  expect(screen.getByText("a")).toBeTruthy();
  click("首页");
  expect(screen.getByText("起点")).toBeTruthy();
});
