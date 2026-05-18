import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const routeMocks = vi.hoisted(() => ({
  tab: null as string | null,
}));

vi.mock("next/navigation", () => ({
  useRouter: () => ({
    push: vi.fn(),
  }),
  useSearchParams: () => ({
    get: (key: string) => (key === "tab" ? routeMocks.tab : null),
  }),
}));

vi.mock("@/components/layout/main-shell", () => ({
  MainShell: ({ children }: { children: React.ReactNode }) => (
    <main data-testid="main-shell">{children}</main>
  ),
}));

vi.mock("@/features/auth/session-context", () => ({
  useSession: () => ({ accessToken: "access-token" }),
}));

vi.mock("@/features/trading/trading-center", () => ({
  TradingCenter: ({
    accessToken,
    showIntro = true,
    workspace = "overview",
  }: {
    accessToken: string | null;
    showIntro?: boolean;
    workspace?: string;
  }) => (
    <section>
      {showIntro ? <h1>交易中心</h1> : null}
      交易 {workspace} 模块：{accessToken}
    </section>
  ),
}));

vi.mock("@/features/research/research-center", () => ({
  ResearchCenter: ({
    accessToken,
    showIntro = true,
    workspace = "overview",
  }: {
    accessToken: string | null;
    showIntro?: boolean;
    workspace?: string;
  }) => (
    <section>
      {showIntro ? <h1>研究中心</h1> : null}
      研究 {workspace} 模块：{accessToken}
    </section>
  ),
}));
vi.mock("@/features/portfolio/portfolio-overview", () => ({
  PortfolioOverview: ({ showIntro = true }: { showIntro?: boolean }) => (
    <section>{showIntro ? <h1>组合总览</h1> : null}组合模块</section>
  ),
}));
vi.mock("@/features/orders/order-center", () => ({
  OrderCenter: ({ showIntro = true }: { showIntro?: boolean }) => (
    <section>{showIntro ? <h1>交易订单</h1> : null}订单模块</section>
  ),
}));
vi.mock("@/features/risk/risk-center", () => ({
  RiskCenter: ({ showIntro = true }: { showIntro?: boolean }) => (
    <section>{showIntro ? <h1>风险检查</h1> : null}风险模块</section>
  ),
}));
vi.mock("@/features/review/review-center", () => ({
  ReviewCenter: ({
    showIntro = true,
    workspace = "overview",
  }: {
    showIntro?: boolean;
    workspace?: string;
  }) => (
    <section>
      {showIntro ? <h1>每日复盘</h1> : null}
      复盘 {workspace} 模块
    </section>
  ),
}));
vi.mock("@/features/data/data-center", () => ({
  DataCenter: ({
    showIntro = true,
      workspace = "overview",
    }: {
      showIntro?: boolean;
      workspace?: string;
    }) => (
    <section>
      {showIntro ? <h1>DataHub 数据控制面</h1> : null}
      DataHub {workspace} 模块
    </section>
  ),
}));
vi.mock("@/features/market-data/market-data-overview", () => ({
  MarketDataOverview: ({ showIntro = true }: { showIntro?: boolean }) => (
    <section>{showIntro ? <h1>行情维护</h1> : null}行情维护模块</section>
  ),
}));
vi.mock("@/features/settings/settings-center", () => ({
  SettingsCenter: ({
    showIntro = true,
    workspace = "overview",
  }: {
    showIntro?: boolean;
    workspace?: string;
  }) => (
    <section>
      {showIntro ? <h1>设置中心</h1> : null}
      设置 {workspace} 模块
    </section>
  ),
}));

import DataPage from "./data/page";
import ResearchPage from "./research/page";
import ReviewsPage from "./reviews/page";
import SettingsPage from "./settings/page";
import TradingPage from "./trading/page";

describe("工作流中心页面", () => {
  beforeEach(() => {
    routeMocks.tab = null;
  });

  it("研究中心默认展示研究概览，并拆分为清晰的研究工作区", () => {
    render(<ResearchPage />);

    const intro = screen.getByTestId("workflow-intro");
    expect(screen.getByRole("heading", { name: "研究中心" })).toBeTruthy();
    expect(screen.getByText("研究 overview 模块：access-token")).toBeTruthy();
    expect(screen.getByRole("combobox", { name: "选择工作区" })).toBeTruthy();
    expect(intro.contains(screen.getByRole("combobox", { name: "选择工作区" }))).toBe(true);
    expect(screen.queryByText("当前工作区")).toBeNull();
    expect(screen.getByText("覆盖范围、待处理线索和验证概况")).toBeTruthy();

    routeMocks.tab = "strategies";
    render(<ResearchPage />);

    expect(screen.getByText("研究 strategy-validation 模块：access-token")).toBeTruthy();
    expect(screen.getByText("策略版本、运行记录和回测验证")).toBeTruthy();

    routeMocks.tab = "signal-desk";
    render(<ResearchPage />);

    expect(screen.getByText("研究 signal-desk 模块：access-token")).toBeTruthy();
    expect(screen.getByText("策略信号、处理状态和交易候选")).toBeTruthy();
  });

  it("交易中心把组合、订单和风险放在同一工作流", () => {
    routeMocks.tab = "orders";

    render(<TradingPage />);

    expect(screen.getByRole("heading", { name: "交易中心" })).toBeTruthy();
    expect(screen.getByRole("combobox", { name: "选择工作区" })).toBeTruthy();
    expect(screen.getByText("交易意图、预检查和人工确认")).toBeTruthy();
    expect(screen.getByText("交易 plans 模块：access-token")).toBeTruthy();
    expect(screen.queryByRole("heading", { name: "交易订单" })).toBeNull();
    expect(screen.queryByText("组合模块")).toBeNull();
  });

  it("复盘中心拆分为总览、每日复盘、交易归因和绩效分析工作区", () => {
    routeMocks.tab = "performance";

    render(<ReviewsPage />);

    expect(screen.getByRole("heading", { name: "复盘中心" })).toBeTruthy();
    expect(screen.getByRole("combobox", { name: "选择工作区" })).toBeTruthy();
    expect(screen.getByText("绩效归因、费用拆解和周期总结")).toBeTruthy();
    expect(screen.getByText("复盘 performance 模块")).toBeTruthy();
    expect(screen.queryByRole("heading", { name: "每日复盘" })).toBeNull();

    routeMocks.tab = "trades";
    render(<ReviewsPage />);

    expect(screen.getByText("成交复盘、执行偏差和错误沉淀")).toBeTruthy();
    expect(screen.getByText("复盘 trades 模块")).toBeTruthy();
  });

  it("数据中心将 DataHub 数据控制面拆为多个工作区", () => {
    routeMocks.tab = "sources";

    const { rerender } = render(<DataPage />);

    expect(screen.getByRole("heading", { name: "数据中心" })).toBeTruthy();
    expect(screen.getByRole("combobox", { name: "选择工作区" })).toBeTruthy();
    expect(screen.getByText("连接配置、主备来源和健康状态")).toBeTruthy();
    expect(screen.getByText("DataHub sources 模块")).toBeTruthy();

    routeMocks.tab = "sync";
    rerender(<DataPage />);

    expect(screen.getByText("数据初始化、按需同步和任务记录")).toBeTruthy();
    expect(screen.getByText("DataHub sync 模块")).toBeTruthy();
    expect(screen.queryByRole("heading", { name: "行情维护" })).toBeNull();
    expect(screen.queryByText("行情维护模块")).toBeNull();
  });

  it("设置中心按概览、账户安全、交易接入和系统运行拆分", () => {
    routeMocks.tab = "account-security";

    render(<SettingsPage />);

    expect(screen.getByRole("heading", { name: "设置中心" })).toBeTruthy();
    expect(screen.getByRole("combobox", { name: "选择工作区" })).toBeTruthy();
    expect(screen.getByText("用户身份、角色权限和登录会话")).toBeTruthy();
    expect(screen.getByText("设置 account-security 模块")).toBeTruthy();
    expect(screen.queryByRole("heading", { name: "交易账户" })).toBeNull();

    routeMocks.tab = "brokers";
    render(<SettingsPage />);

    expect(screen.getByText("账本账户、券商连接和交易保护")).toBeTruthy();
    expect(screen.getByText("设置 trading-access 模块")).toBeTruthy();

    routeMocks.tab = null;
    render(<SettingsPage />);

    expect(screen.getByText("账户安全、交易接入和系统运行的统一状态")).toBeTruthy();
    expect(screen.getByText("设置 overview 模块")).toBeTruthy();
  });
});
