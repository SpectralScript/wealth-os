import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { Dialog } from "@/components/ui/dialog";
import {
  StandardDataDialogFrame,
  StandardDataFact,
} from "@/features/data-platform/standard-data-dialog-frame";

describe("标准数据统一模态框", () => {
  it.each([
    ["compact", "w-[min(720px,calc(100vw-2rem))]"],
    ["default", "w-[min(880px,calc(100vw-2rem))]"],
    ["wide", "w-[min(1120px,calc(100vw-2rem))]"],
  ] as const)("使用 %s 宽度时仍保持统一标题和滚动结构", (size, widthClass) => {
    render(
      <Dialog open>
        <StandardDataDialogFrame
          description="说明当前操作的用途和影响。"
          size={size}
          title="数据详情 · A 股日行情"
        >
          <p>模态框内容</p>
        </StandardDataDialogFrame>
      </Dialog>,
    );

    const dialog = screen.getByRole("dialog");
    expect(dialog.className).toContain(widthClass);
    expect(
      dialog.querySelector('[data-standard-data-dialog-surface="frame"]'),
    ).toBeTruthy();
    expect(within(dialog).getByText("标准数据")).toBeTruthy();
    expect(
      within(dialog).getByRole("heading", { name: "数据详情 · A 股日行情" }),
    ).toBeTruthy();
    expect(within(dialog).getByText("说明当前操作的用途和影响。")).toBeTruthy();
    expect(within(dialog).getByText("模态框内容")).toBeTruthy();
  });

  it("允许已有 Card 的业务面板直接作为唯一内容卡片", () => {
    render(
      <Dialog open>
        <StandardDataDialogFrame
          description="说明当前操作的用途和影响。"
          surface="child"
          title="更新数据 · A 股日行情"
        >
          <div data-testid="existing-surface">业务面板</div>
        </StandardDataDialogFrame>
      </Dialog>,
    );

    const dialog = screen.getByRole("dialog");
    expect(
      dialog.querySelector('[data-standard-data-dialog-surface="frame"]'),
    ).toBeNull();
    expect(within(dialog).getByTestId("existing-surface")).toBeTruthy();
  });

  it("统一摘要标签和值的高度、字号与行高", () => {
    render(
      <div>
        <StandardDataFact label="标准数据标识" mono>cn_a_daily_bars</StandardDataFact>
        <StandardDataFact label="保存方式">转换为标准数据后保存</StandardDataFact>
      </div>,
    );

    const identifier = screen.getByText("cn_a_daily_bars");
    const storageMode = screen.getByText("转换为标准数据后保存");
    expect(identifier.tagName).toBe("DD");
    expect(storageMode.tagName).toBe("DD");
    expect(identifier.className).toContain("text-sm");
    expect(identifier.className).toContain("leading-5");
    expect(storageMode.className).toContain("text-sm");
    expect(storageMode.className).toContain("leading-5");
  });
});
