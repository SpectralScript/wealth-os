import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const routeMocks = vi.hoisted(() => ({
  pathname: "/dashboard",
  searchParams: new URLSearchParams(),
}));

vi.mock("next/navigation", () => ({
  usePathname: () => routeMocks.pathname,
  useRouter: () => ({
    push: vi.fn(),
  }),
  useSearchParams: () => routeMocks.searchParams,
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
    initialDraftSource,
    showIntro = true,
    workspace = "overview",
  }: {
    accessToken: string | null;
    initialDraftSource?: {
      limitPrice?: string | null;
      market?: string | null;
      quantity?: string | null;
      side?: string | null;
      sourceId?: string | null;
      sourceType?: string | null;
      symbol?: string | null;
    };
    showIntro?: boolean;
    workspace?: string;
  }) => (
    <section>
      {showIntro ? <h1>交易</h1> : null}
      交易 {workspace} 模块：{accessToken}
      {initialDraftSource ? (
        <span>
          来源：{initialDraftSource.sourceType ?? "无"} / {initialDraftSource.sourceId ?? "无"} /{" "}
          {initialDraftSource.market ?? "无"} / {initialDraftSource.symbol ?? "无"} /{" "}
          {initialDraftSource.side ?? "无"} / {initialDraftSource.quantity ?? "无"} /{" "}
          {initialDraftSource.limitPrice ?? "无"}
        </span>
      ) : null}
    </section>
  ),
}));

vi.mock("@/features/research/research-center", () => ({
  ResearchCenter: ({
    accessToken,
    initialSignalId = null,
    showIntro = true,
    workspace = "overview",
  }: {
    accessToken: string | null;
    initialSignalId?: string | null;
    showIntro?: boolean;
    workspace?: string;
  }) => (
    <section>
      {showIntro ? <h1>研究</h1> : null}
      研究 {workspace} 模块：{accessToken}
      {initialSignalId ? <span>信号：{initialSignalId}</span> : null}
    </section>
  ),
}));
vi.mock("@/features/review/review-center", () => ({
  ReviewCenter: ({
    initialTradeId,
    showIntro = true,
    workspace = "overview",
  }: {
    initialTradeId?: string | null;
    showIntro?: boolean;
    workspace?: string;
  }) => (
    <section>
      {showIntro ? <h1>每日复盘</h1> : null}
      复盘 {workspace} 模块
      {initialTradeId ? <span>成交：{initialTradeId}</span> : null}
    </section>
  ),
}));
vi.mock("@/features/data/data-center", () => ({
  DataCenter: ({
    initialItemCode = null,
    initialProviderCode = null,
    showIntro = true,
    workspace = "items",
  }: {
    initialItemCode?: string | null;
    initialProviderCode?: string | null;
    showIntro?: boolean;
    workspace?: string;
  }) => (
    <section>
      {showIntro ? <h1>数据</h1> : null}
      DataHub {workspace} 模块：item={initialItemCode ?? "无"} provider=
      {initialProviderCode ?? "无"}
    </section>
  ),
}));
vi.mock("@/features/data/data-product-center", () => ({
  DataProductCenter: ({
    initialProductCode = null,
    workspace = "products",
  }: {
    initialProductCode?: string | null;
    workspace?: string;
  }) => (
    <section>
      数据产品 {workspace} 模块：product={initialProductCode ?? "无"}
    </section>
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
      {showIntro ? <h1>设置</h1> : null}
      设置 {workspace} 模块
    </section>
  ),
}));

import DataPage from "./data/page";
import ResearchPage from "./research/page";
import ReviewsPage from "./reviews/page";
import SettingsPage from "./settings/page";
import TradingPage from "./trading/page";

describe("中心页面", () => {
  beforeEach(() => {
    routeMocks.pathname = "/dashboard";
    routeMocks.searchParams = new URLSearchParams();
  });

  it("研究默认展示研究概览，并由外层侧边栏负责切换入口", () => {
    render(<ResearchPage />);

    const intro = screen.getByTestId("workflow-intro");
    const oldAreaTerm = "工作" + "区";
    const oldFlowTerm = "工作" + "流";
    expect(screen.getByRole("heading", { name: "研究" })).toBeTruthy();
    expect(screen.getByText("研究 overview 模块：access-token")).toBeTruthy();
    expect(screen.queryByRole("combobox")).toBeNull();
    expect(intro.textContent).not.toContain(oldAreaTerm);
    expect(intro.textContent).not.toContain(oldFlowTerm);
    expect(screen.queryByText(`当前${oldAreaTerm}`)).toBeNull();
    expect(screen.queryByText("覆盖范围、待处理线索和验证概况")).toBeNull();

    routeMocks.pathname = "/research/strategy-validation";
    render(<ResearchPage />);

    expect(screen.getByText("研究 strategy-validation 模块：access-token")).toBeTruthy();
    expect(screen.queryByText("策略版本、运行记录和回测验证")).toBeNull();

    routeMocks.pathname = "/research/data-context";
    render(<ResearchPage />);

    expect(screen.getByText("研究 data-context 模块：access-token")).toBeTruthy();
    expect(screen.queryByText("宏观、资金流、来源修订和质量问题")).toBeNull();

    routeMocks.pathname = "/research/signal-desk";
    routeMocks.searchParams = new URLSearchParams("signal_id=signal-1");
    render(<ResearchPage />);

    expect(screen.getByText("研究 signal-desk 模块：access-token")).toBeTruthy();
    expect(screen.getByText("信号：signal-1")).toBeTruthy();
    expect(screen.queryByText("策略信号、处理状态和交易候选")).toBeNull();
  });

  it("交易把组合、订单和风险放在同一入口下", () => {
    routeMocks.pathname = "/trading/plans";

    render(<TradingPage />);

    expect(screen.getByRole("heading", { name: "交易" })).toBeTruthy();
    expect(screen.queryByRole("combobox")).toBeNull();
    expect(screen.queryByText("交易意图、预检查和人工确认")).toBeNull();
    expect(screen.getByText("交易 plans 模块：access-token")).toBeTruthy();
    expect(screen.queryByRole("heading", { name: "交易计划" })).toBeNull();
    expect(screen.queryByText("组合模块")).toBeNull();
  });

  it("交易计划接收研究信号来源参数用于预填草稿", () => {
    routeMocks.pathname = "/trading/plans";
    routeMocks.searchParams = new URLSearchParams(
      "source_type=signal&source_id=signal-1&market=CN&symbol=600000.SS&side=buy&quantity=1000&limit_price=10.50",
    );

    render(<TradingPage />);

    expect(screen.getByText("交易 plans 模块：access-token")).toBeTruthy();
    expect(screen.getByText("来源：signal / signal-1 / CN / 600000.SS / buy / 1000 / 10.50")).toBeTruthy();
  });

  it("交易支持目标组合与再平衡独立入口", () => {
    routeMocks.pathname = "/trading/rebalance";

    render(<TradingPage />);

    expect(screen.getByText("交易 rebalance 模块：access-token")).toBeTruthy();
  });

  it("复盘拆分为总览、每日复盘、交易复盘和绩效分析内容", () => {
    routeMocks.pathname = "/reviews/performance";

    render(<ReviewsPage />);

    expect(screen.getByRole("heading", { name: "复盘" })).toBeTruthy();
    expect(screen.queryByRole("combobox")).toBeNull();
    expect(screen.queryByText("绩效归因、费用拆解和周期总结")).toBeNull();
    expect(screen.getByText("复盘 performance 模块")).toBeTruthy();
    expect(screen.queryByRole("heading", { name: "每日复盘" })).toBeNull();

    routeMocks.pathname = "/reviews/trades";
    routeMocks.searchParams = new URLSearchParams("trade_id=trade-1");
    render(<ReviewsPage />);

    expect(screen.queryByText("成交复盘、执行偏差和错误沉淀")).toBeNull();
    expect(screen.getByText("复盘 trades 模块")).toBeTruthy();
    expect(screen.getByText("成交：trade-1")).toBeTruthy();
  });

  it("数据将 DataHub 能力拆为多个内容页", () => {
    routeMocks.pathname = "/data/sources";

    const { rerender } = render(<DataPage />);

    expect(screen.getByRole("heading", { name: "数据" })).toBeTruthy();
    expect(screen.queryByRole("combobox")).toBeNull();
    expect(screen.queryByText("连接配置、主备来源和健康状态")).toBeNull();
    expect(screen.getByText(/DataHub sources 模块/)).toBeTruthy();

    routeMocks.pathname = "/data/runs";
    rerender(<DataPage />);

    expect(screen.queryByText("数据初始化、按需同步和任务记录")).toBeNull();
    expect(screen.getByText(/数据产品 runs 模块/)).toBeTruthy();
    expect(screen.queryByRole("heading", { name: "行情维护" })).toBeNull();
    expect(screen.queryByText("行情维护模块")).toBeNull();

    routeMocks.pathname = "/data/invalid";
    rerender(<DataPage />);

    expect(screen.getByText(/数据产品 products 模块/)).toBeTruthy();
    expect(screen.queryByText(/数据产品 invalid 模块/)).toBeNull();
  });

  it("数据页面把数据项和数据源深链参数传给 DataHub", () => {
    routeMocks.pathname = "/data/sources/tushare";

    render(<DataPage />);

    expect(
      screen.getByText("DataHub sources 模块：item=无 provider=tushare"),
    ).toBeTruthy();
  });

  it("设置按概览、账户安全、交易接入和系统运行拆分", () => {
    routeMocks.pathname = "/settings/account-security";

    render(<SettingsPage />);

    expect(screen.getByRole("heading", { name: "设置" })).toBeTruthy();
    expect(screen.queryByRole("combobox")).toBeNull();
    expect(screen.queryByText("用户身份、角色权限和登录会话")).toBeNull();
    expect(screen.getByText("设置 account-security 模块")).toBeTruthy();
    expect(screen.queryByRole("heading", { name: "交易接入" })).toBeNull();

    routeMocks.pathname = "/settings/trading-access";
    render(<SettingsPage />);

    expect(screen.queryByText("账本账户、券商连接和交易保护")).toBeNull();
    expect(screen.getByText("设置 trading-access 模块")).toBeTruthy();

    routeMocks.pathname = "/settings";
    render(<SettingsPage />);

    expect(screen.queryByText("账户安全、交易接入和系统运行的统一状态")).toBeNull();
    expect(screen.getByText("设置 overview 模块")).toBeTruthy();
  });
});
