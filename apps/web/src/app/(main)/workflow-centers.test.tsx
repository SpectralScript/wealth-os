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

vi.mock("@/features/market/market-overview", () => ({
  MarketOverview: ({
    accessToken,
    showIntro = true,
  }: {
    accessToken: string | null;
    showIntro?: boolean;
  }) => (
    <section>
      {showIntro ? <h1>市场规则</h1> : null}
      市场规则模块：{accessToken}
    </section>
  ),
}));
vi.mock("@/features/market/instrument-list", () => ({
  InstrumentList: ({ showIntro = true }: { showIntro?: boolean }) => (
    <section>{showIntro ? <h1>证券列表</h1> : null}证券库模块</section>
  ),
}));
vi.mock("@/features/watchlist/watchlist-overview", () => ({
  WatchlistOverview: ({ showIntro = true }: { showIntro?: boolean }) => (
    <section>{showIntro ? <h1>自选股</h1> : null}自选股模块</section>
  ),
}));
vi.mock("@/features/news/news-radar", () => ({
  NewsRadar: ({ showIntro = true }: { showIntro?: boolean }) => (
    <section>{showIntro ? <h1>新闻公告</h1> : null}新闻公告模块</section>
  ),
}));
vi.mock("@/features/strategy/strategy-center", () => ({
  StrategyCenter: ({ showIntro = true }: { showIntro?: boolean }) => (
    <section>{showIntro ? <h1>策略中心</h1> : null}策略模块</section>
  ),
}));
vi.mock("@/features/backtest/backtest-center", () => ({
  BacktestCenter: ({ showIntro = true }: { showIntro?: boolean }) => (
    <section>{showIntro ? <h1>回测中心</h1> : null}回测模块</section>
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
  ReviewCenter: ({ showIntro = true }: { showIntro?: boolean }) => (
    <section>{showIntro ? <h1>复盘记录</h1> : null}复盘模块</section>
  ),
}));
vi.mock("@/features/data/data-center", () => ({
  DataCenter: ({ showIntro = true }: { showIntro?: boolean }) => (
    <section>{showIntro ? <h1>行情同步</h1> : null}行情同步模块</section>
  ),
}));
vi.mock("@/features/market-data/market-data-overview", () => ({
  MarketDataOverview: ({ showIntro = true }: { showIntro?: boolean }) => (
    <section>{showIntro ? <h1>行情维护</h1> : null}行情维护模块</section>
  ),
}));
vi.mock("@/features/brokers/broker-status", () => ({
  BrokerStatus: ({ showIntro = true }: { showIntro?: boolean }) => (
    <section>{showIntro ? <h1>交易账户</h1> : null}交易账户模块</section>
  ),
}));
vi.mock("@/features/system/system-status", () => ({
  SystemStatus: ({ showIntro = true }: { showIntro?: boolean }) => (
    <section>{showIntro ? <h1>账户与服务</h1> : null}系统状态模块</section>
  ),
}));
vi.mock("@/features/auth/session-management", () => ({
  SessionManagement: () => <section>会话管理模块</section>,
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

  it("研究中心默认展示市场规则，并可切换到策略", () => {
    render(<ResearchPage />);

    const intro = screen.getByTestId("workflow-intro");
    expect(screen.getByRole("heading", { name: "研究中心" })).toBeTruthy();
    expect(screen.getByText("市场规则模块：access-token")).toBeTruthy();
    expect(screen.getByRole("combobox", { name: "选择工作区" })).toBeTruthy();
    expect(intro.contains(screen.getByRole("combobox", { name: "选择工作区" }))).toBe(true);
    expect(screen.queryByText("当前工作区")).toBeNull();
    expect(screen.getByText("交易日历、交易时段和规则版本")).toBeTruthy();
    expect(screen.queryByRole("heading", { name: "市场规则" })).toBeNull();

    routeMocks.tab = "strategies";
    render(<ResearchPage />);

    expect(screen.getByText("策略模块")).toBeTruthy();
    expect(screen.queryByRole("heading", { name: "策略中心" })).toBeNull();
  });

  it("交易中心把组合、订单和风险放在同一工作流", () => {
    routeMocks.tab = "orders";

    render(<TradingPage />);

    expect(screen.getByRole("heading", { name: "交易中心" })).toBeTruthy();
    expect(screen.getByRole("combobox", { name: "选择工作区" })).toBeTruthy();
    expect(screen.getByText("订单草稿、时间线和模拟订单")).toBeTruthy();
    expect(screen.getByText("订单模块")).toBeTruthy();
    expect(screen.queryByRole("heading", { name: "交易订单" })).toBeNull();
    expect(screen.queryByText("组合模块")).toBeNull();
  });

  it("复盘中心包含复盘记录和收益归因入口", () => {
    routeMocks.tab = "performance";

    render(<ReviewsPage />);

    expect(screen.getByRole("heading", { name: "复盘中心" })).toBeTruthy();
    expect(screen.getByRole("combobox", { name: "选择工作区" })).toBeTruthy();
    expect(screen.getByText("组合表现和交易结果归因")).toBeTruthy();
    expect(screen.getByText("复盘模块")).toBeTruthy();
    expect(screen.queryByRole("heading", { name: "复盘记录" })).toBeNull();
  });

  it("数据中心合并行情同步和行情维护", () => {
    routeMocks.tab = "quality";

    render(<DataPage />);

    expect(screen.getByRole("heading", { name: "数据中心" })).toBeTruthy();
    expect(screen.getByRole("combobox", { name: "选择工作区" })).toBeTruthy();
    expect(screen.getByText("日 K 更新、质量结果和异常提醒")).toBeTruthy();
    expect(screen.getByText("行情维护模块")).toBeTruthy();
    expect(screen.queryByRole("heading", { name: "行情维护" })).toBeNull();
  });

  it("设置中心合并账户、系统和会话管理", () => {
    routeMocks.tab = "sessions";

    render(<SettingsPage />);

    expect(screen.getByRole("heading", { name: "设置中心" })).toBeTruthy();
    expect(screen.getByRole("combobox", { name: "选择工作区" })).toBeTruthy();
    expect(screen.getByText("登录设备和本地会话安全")).toBeTruthy();
    expect(screen.getByText("会话管理模块")).toBeTruthy();
    expect(screen.queryByRole("heading", { name: "交易账户" })).toBeNull();
  });
});
