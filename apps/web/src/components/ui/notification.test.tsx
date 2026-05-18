import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { NotificationProvider, useNotifications } from "./notification";

const sonnerMock = vi.hoisted(() => {
  const toast = Object.assign(vi.fn(), {
    error: vi.fn(),
    info: vi.fn(),
    success: vi.fn(),
  });

  return { toast };
});

vi.mock("sonner", () => ({
  Toaster: () => <div data-testid="sonner-toaster" />,
  toast: sonnerMock.toast,
}));

function NotificationHarness() {
  const { notify } = useNotifications();

  return (
    <button
      type="button"
      onClick={() => {
        notify({ message: "连接配置已保存。", variant: "success" });
        notify({ message: "同步任务失败。", variant: "error" });
      }}
    >
      触发通知
    </button>
  );
}

describe("NotificationProvider", () => {
  beforeEach(() => {
    sonnerMock.toast.mockClear();
    sonnerMock.toast.error.mockClear();
    sonnerMock.toast.info.mockClear();
    sonnerMock.toast.success.mockClear();
  });

  it("通过 shadcn sonner Toaster 展示通知并保留 5 秒持续时间", () => {
    render(
      <NotificationProvider>
        <NotificationHarness />
      </NotificationProvider>,
    );

    expect(screen.getByTestId("sonner-toaster")).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "触发通知" }));

    expect(sonnerMock.toast.success).toHaveBeenCalledWith("连接配置已保存。", {
      duration: 5000,
    });
    expect(sonnerMock.toast.error).toHaveBeenCalledWith("同步任务失败。", {
      duration: 5000,
    });
  });
});
