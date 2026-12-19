import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it } from "vitest";

import { ReportViews } from "./report-views";

afterEach(cleanup);

it("仅展示选中的报告，切换周期后回退到可用结果", async () => {
  const { rerender } = render(
    <ReportViews
      views={{
        预测解读: <p>预测摘要</p>,
        样本外对照: <p>验证窗口</p>,
        前向跟踪: null,
      }}
    />,
  );
  expect(screen.getByText("预测摘要")).toBeTruthy();
  expect(screen.queryByText("验证窗口")).toBeNull();
  fireEvent.pointerDown(screen.getByRole("combobox", { name: "报告内容" }), {
    button: 0,
    ctrlKey: false,
    pointerId: 1,
    pointerType: "mouse",
  });
  const option = await screen.findByRole("option", { name: "样本外对照" });
  expect(screen.queryByRole("option", { name: "前向跟踪" })).toBeNull();
  fireEvent.click(option);
  expect(screen.getByText("验证窗口")).toBeTruthy();
  expect(screen.queryByText("预测摘要")).toBeNull();
  rerender(<ReportViews views={{ 预测解读: <p>新周期</p>, 样本外对照: null }} />);
  expect(screen.getByText("新周期")).toBeTruthy();
  expect(screen.queryByRole("combobox")).toBeNull();
});
