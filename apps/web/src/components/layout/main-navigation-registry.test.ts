import { describe, expect, it } from "vitest";

import catalogDocument from "@/test/fixtures/wealth-os/page-state-catalog/page-state-catalog.json";

import {
  globalNavigationActions,
  mainNavigationKeys,
  mainNavigationRegistry,
  primaryNavItems,
  resolveMainNavigation,
} from "./main-navigation";

const expectedNavigation = [
  ["home", "工作台", "/home", "existing"],
  ["market", "行情分析", "/market/overview", "existing"],
  ["data", "数据管理", "/data/assets", "existing"],
  ["research", "投资研究", "/research/projects", "existing"],
  ["quant", "量化分析", "/quant/projects", "existing"],
  ["portfolio", "组合管理", "/portfolio/accounts", "existing"],
  ["risk", "风险管理", "/risk/issues", "existing"],
  ["decisions", "投资决策", "/decisions/proposals", "existing"],
  ["reviews", "复盘", "/reviews/decisions", "existing"],
  ["tasks", "任务管理", "/tasks/attention", "existing"],
  ["settings", "设置", "/settings/onboarding", "existing"],
] as const;

type CatalogSurface = {
  key: string;
  canonical_entry: string;
  current_availability: string;
  page_type: string;
  responsive: {
    desktop: {
      pattern: string;
      content_order: string[];
      primary_action_placement: string;
    };
    narrow: {
      pattern: string;
      content_order: string[];
      primary_action_placement: string;
      high_risk_behavior: string;
    };
  };
  states: Array<{
    code: string;
    primary_action: { label: string; target: string; kind: string } | null;
  }>;
};

const catalog = catalogDocument as unknown as { surfaces: CatalogSurface[] };

describe("WealthOS 最终一级导航注册表", () => {
  it("按最终 IA 固定十一个一级入口及真实可用性", () => {
    expect(
      mainNavigationRegistry.map(({ key, label, canonicalHref, availability }) => [
        key,
        label,
        canonicalHref,
        availability,
      ]),
    ).toEqual(expectedNavigation);
    expect(mainNavigationKeys).toEqual(expectedNavigation.map(([key]) => key));
  });

  it("当前侧栏直接消费最终 registry 且全部一级框架可进入", () => {
    expect(
      primaryNavItems.map(({ key, label, href, disabled, disabledReason }) => ({
        key,
        label,
        href,
        disabled,
        disabledReason,
      })),
    ).toEqual(
      mainNavigationRegistry.map((item) => ({
        key: item.key,
        label: item.label,
        href:
          item.disabled || item.navigationType === "container"
            ? undefined
            : item.canonicalHref,
        disabled: item.disabled,
        disabledReason: item.disabledReason,
      })),
    );
  });

  it("保证 key 和 canonical href 唯一", () => {
    const keys = mainNavigationRegistry.map(({ key }) => key);
    const hrefs = mainNavigationRegistry.map(({ canonicalHref }) => canonicalHref);

    expect(new Set(keys).size).toBe(keys.length);
    expect(new Set(hrefs).size).toBe(hrefs.length);
  });

  it("工作台直接打开页面，其余一级入口展开子菜单", () => {
    mainNavigationRegistry.forEach((item) => {
      expect(item.navigationType).toBe(item.key === "home" ? "page" : "container");
      expect(item.paths.some((path) => item.canonicalHref.startsWith(path))).toBe(true);
      expect(item.featureFlag).toBeNull();
      expect(item.availability).toBe("existing");
      expect(item.disabled).toBe(false);
      expect(item.disabledReason).toBeNull();
    });
  });

  it("所有入口要求登录，并把资源与动作授权交给 API", () => {
    [...mainNavigationRegistry, ...globalNavigationActions].forEach((item) => {
      expect(item.permission).toEqual({
        visibility: "authenticated",
        navigationGuard: "authenticated-layout",
        resourceAuthorization: "api",
        actionAuthorization: "api",
        requiredModuleRoles: null,
      });
      expect(item.permission).not.toHaveProperty("hiddenForRoles");
    });
  });

  it("徽标只使用明确的服务端投影或显式不展示", () => {
    const badgeSources = [...mainNavigationRegistry, ...globalNavigationActions].map(
      ({ badgeSource }) => badgeSource,
    );

    badgeSources.forEach((badgeSource) => {
      if (badgeSource.kind === "none") return;
      expect(badgeSource.authority).toBe("server");
      expect(badgeSource.availability).toBe("planned");
      expect(badgeSource.projection).toBeTruthy();
    });
    expect(badgeSources.some((badgeSource) => badgeSource.kind === "server-projection")).toBe(true);
  });

  it("空态与桌面/窄屏行为保持页面状态清单一致", () => {
    mainNavigationRegistry.forEach((item) => {
      const surface = catalog.surfaces.find((candidate) => candidate.key === item.key.toUpperCase());
      const emptyAction = surface?.states.find(({ code }) => code === "EMPTY")?.primary_action;

      expect(surface).toBeTruthy();
      expect(item.canonicalHref).toBe(surface?.canonical_entry);
      expect(item.availability).toBe(surface?.current_availability.toLowerCase());
      expect(item.emptyAction).toMatchObject(emptyAction ?? {});
      expect(item.desktopBehavior).toMatchObject({
        pattern: surface?.responsive.desktop.pattern,
        contentOrder: surface?.responsive.desktop.content_order,
        primaryActionPlacement: surface?.responsive.desktop.primary_action_placement,
      });
      expect(item.mobileBehavior).toMatchObject({
        navigation: "navigation-sheet",
        pattern: surface?.responsive.narrow.pattern,
        contentOrder: surface?.responsive.narrow.content_order,
        primaryActionPlacement: surface?.responsive.narrow.primary_action_placement,
        highRiskBehavior: surface?.responsive.narrow.high_risk_behavior,
        tableBehavior: "summary-list-with-detail-link",
      });
    });
  });

  it("未上线的空态目标保持禁用且提供原因", () => {
    mainNavigationRegistry.forEach(({ emptyAction }) => {
      if (emptyAction.targetAvailability === "existing") {
        expect(emptyAction.disabled).toBe(false);
        expect(emptyAction.disabledReason).toBeNull();
        return;
      }
      expect(emptyAction.disabled).toBe(true);
      expect(emptyAction.disabledReason).toBeTruthy();
    });
  });

  it("不把工作流、学习或券商注册为一级入口", () => {
    const renderedIdentity = mainNavigationRegistry.flatMap(({ key, label, canonicalHref }) => [
      key,
      label,
      canonicalHref,
    ]);

    ["workflows", "工作流", "learning", "学习", "brokers", "券商"].forEach((value) => {
      expect(renderedIdentity).not.toContain(value);
    });
  });

  it("只解析 canonical path，不兼容旧路径", () => {
    expect(resolveMainNavigation("/home")).toMatchObject({
      item: { key: "home" },
      matchedBy: "path",
    });
    ["/dashboard", "/workflows/run-1", "/learning", "/brokers", "/performance", "/orders"]
      .forEach((pathname) => {
      expect(resolveMainNavigation(pathname)).toBeNull();
      });
    const canonicalHrefs = mainNavigationRegistry.map(({ canonicalHref }) => canonicalHref);
    expect(canonicalHrefs).not.toContain("/workflows");
    expect(canonicalHrefs).not.toContain("/learning");
    expect(canonicalHrefs).not.toContain("/brokers");
  });

  it("以 canonical 根路径解析最终事实模块", () => {
    expect(resolveMainNavigation("/quant/projects/run-1")?.item.key).toBe("quant");
    expect(resolveMainNavigation("/research/evidence")?.item.key).toBe("research");
    expect(resolveMainNavigation("/risk/issues")?.item.key).toBe("risk");
    expect(resolveMainNavigation("/decisions/proposals")?.item.key).toBe("decisions");
    expect(resolveMainNavigation("/portfolio/positions")?.item.key).toBe("portfolio");
    expect(resolveMainNavigation("/unknown")).toBeNull();
  });

  it("把 AI 仅注册为无页面 href 的全局 action", () => {
    const action = globalNavigationActions[0];
    const surface = catalog.surfaces.find(({ key }) => key === "AI");
    const emptyAction = surface?.states.find(({ code }) => code === "EMPTY")?.primary_action;

    expect(action).toMatchObject({
      key: "ai",
      kind: "global-action",
      label: "AI 助手",
      surfaceType: "overlay",
      availability: "existing",
      disabled: false,
      featureFlag: null,
      badgeSource: { kind: "none" },
      emptyAction,
    });
    expect(action.desktopBehavior.contentOrder).toEqual(surface?.responsive.desktop.content_order);
    expect(action.mobileBehavior.contentOrder).toEqual(surface?.responsive.narrow.content_order);
    expect(action).not.toHaveProperty("href");
  });
});
