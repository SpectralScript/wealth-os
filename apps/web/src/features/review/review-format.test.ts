import { describe, expect, it } from "vitest";

import {
  brokerTypeText,
  formatMoney,
  formatQuantity,
  mistakeSeverityText,
  mistakeSeverityTone,
  mistakeSummaryText,
  mistakeTypeText,
  tradeSideText,
  tradeSummaryText,
} from "./review-format";

describe("复盘格式化", () => {
  it("将复盘金额和成交数量转换为日常可读格式", () => {
    expect(formatMoney("1200.0000")).toBe("1,200.00");
    expect(formatMoney("6.0000")).toBe("6.00");
    expect(formatQuantity("100.0000")).toBe("100");
    expect(formatQuantity("100.1234")).toBe("100.1234");
  });

  it("将交易方向和券商类型转换为中文展示", () => {
    expect(tradeSideText("buy")).toBe("买入");
    expect(tradeSideText("sell")).toBe("卖出");
    expect(tradeSideText("transfer")).toBe("transfer");
    expect(brokerTypeText("simulated")).toBe("本地模拟");
    expect(brokerTypeText("paper")).toBe("模拟券商");
  });

  it("将错误沉淀枚举转换为中文展示和状态色", () => {
    expect(mistakeTypeText("execution_delay")).toBe("执行延迟");
    expect(mistakeTypeText("risk_control")).toBe("风控遗漏");
    expect(mistakeSeverityText("high")).toBe("高");
    expect(mistakeSeverityText("medium")).toBe("中");
    expect(mistakeSeverityText("low")).toBe("低");
    expect(mistakeSeverityTone("high")).toBe("failed");
    expect(mistakeSeverityTone("medium")).toBe("degraded");
    expect(mistakeSeverityTone("low")).toBe("neutral");
  });

  it("生成交易复盘列表可读成交摘要", () => {
    expect(
      tradeSummaryText({
        market: "CN",
        price: "10.0000",
        quantity: "100.0000",
        side: "buy",
        symbol: "600000.SS",
      }),
    ).toBe("CN 600000.SS / 买入 / 100 @ 10.00");
  });

  it("将周期错误分布转换为中文摘要", () => {
    expect(mistakeSummaryText({ discipline: 1, execution_delay: "2", unknown_type: 0 })).toBe(
      "纪律偏差 1 项、执行延迟 2 项",
    );
    expect(mistakeSummaryText({})).toBe("暂无错误分布");
  });
});
