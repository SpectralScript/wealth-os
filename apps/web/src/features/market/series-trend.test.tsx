import { render } from "@testing-library/react";
import { expect, it } from "vitest";

import { SeriesTrend } from "./series-trend";

it("收盘走势按输入顺序绘制，平盘保留水平线，缺失数据不绘制", () => {
  const { container, rerender } = render(<SeriesTrend area values={[100, 110, 100]} />);
  expect(container.querySelector("polyline")?.getAttribute("points")).toBe("2,28 48,4 94,28");
  rerender(<SeriesTrend values={[100, 100]} />);
  expect(container.querySelector("polyline")?.getAttribute("points")).toBe("2,16 94,16");
  for (const values of [[], [100], [100, NaN, 101]]) {
    rerender(<SeriesTrend values={values} />);
    expect(container.querySelector("svg")).toBeNull();
  }
});

it("指数相对走势共用幅度和零线，正负变化在两侧对称显示", () => {
  const { container } = render(<SeriesTrend values={[0, 0.05, -0.05]} extent={0.1} />);
  const ys = container.querySelector("polyline")!.getAttribute("points")!.split(" ").map(pair => Number(pair.split(",")[1]));
  expect(ys[0]).toBe(16);
  expect(ys[1]).toBeCloseTo(10);
  expect(ys[2]).toBeCloseTo(22);
});
