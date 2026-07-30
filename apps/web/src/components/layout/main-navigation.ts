import {
  ClipboardCheck,
  Database,
  Home,
  ListChecks,
  Search,
  Settings,
  ShieldCheck,
  Wallet,
  type LucideIcon,
} from "lucide-react";

import {
  getWorkflowTabLabels,
  workflowDefinitions,
} from "@/components/layout/workflow-definitions";

export type NavTabItem = {
  value: string;
  label: string;
  aliases?: readonly string[];
  href?: string;
};

export type PrimaryNavItem = {
  key: string;
  href?: string;
  label: string;
  icon: LucideIcon;
  paths: readonly string[];
  tabs: readonly NavTabItem[];
};

export type DailyActionItem = {
  href: string;
  label: string;
  icon: LucideIcon;
};

export const primaryNavItems = [
  { key: "dashboard", href: "/dashboard", label: "今日总览", icon: Home, paths: ["/dashboard"], tabs: [] },
  {
    key: "research",
    href: "/research",
    label: "研究",
    icon: Search,
    paths: ["/research", "/markets", "/instruments", "/watchlists", "/news", "/strategies", "/backtests"],
    tabs: workflowDefinitions.research.workspaces,
  },
  {
    key: "trading",
    href: "/trading",
    label: "交易",
    icon: Wallet,
    paths: ["/trading", "/portfolio", "/orders", "/risk"],
    tabs: workflowDefinitions.trading.workspaces,
  },
  {
    key: "reviews",
    href: "/reviews",
    label: "复盘",
    icon: ClipboardCheck,
    paths: ["/reviews", "/performance"],
    tabs: workflowDefinitions.reviews.workspaces,
  },
  {
    key: "data",
    href: "/data",
    label: "数据",
    icon: Database,
    paths: ["/data"],
    tabs: workflowDefinitions.data.workspaces,
  },
  {
    key: "settings",
    href: "/settings",
    label: "设置",
    icon: Settings,
    paths: ["/settings", "/brokers", "/system"],
    tabs: workflowDefinitions.settings.workspaces,
  },
] as const satisfies readonly PrimaryNavItem[];

export const dailyActionItems = [
  { href: "/data/quality", label: "数据核验", icon: Database },
  { href: "/trading/risk", label: "风险检查", icon: ShieldCheck },
  { href: "/trading/plans", label: "交易计划", icon: ListChecks },
  { href: "/reviews/journal", label: "收盘复盘", icon: ClipboardCheck },
] as const satisfies readonly DailyActionItem[];

type ConfiguredDailyActionItem = (typeof dailyActionItems)[number];
type DailyActionHref = ConfiguredDailyActionItem["href"];

export type PrimaryNavKey = (typeof primaryNavItems)[number]["key"];

export const dailyActionGuidance: Record<PrimaryNavKey, string> = {
  dashboard: "按阻断优先级查看数据、风险、计划和复盘事项。",
  research: "先核对数据与规则，再复核标的、事件、信号和策略证据。",
  trading: "按账户、目标、计划、风控、执行和成交顺序处理交易。",
  reviews: "先记录事实，再核对执行偏差、收益归因和改进动作。",
  data: "先处理阻断级质量问题，再运行依赖这些数据的研究或交易。",
  settings: "先核对账户权限、交易接入和系统可用性，再处理高影响配置。",
};

const dailyActionOrder: Record<PrimaryNavKey, readonly DailyActionHref[]> = {
  dashboard: ["/data/quality", "/trading/risk", "/trading/plans", "/reviews/journal"],
  research: ["/data/quality", "/trading/plans", "/trading/risk", "/reviews/journal"],
  trading: ["/trading/risk", "/trading/plans", "/data/quality", "/reviews/journal"],
  reviews: ["/reviews/journal", "/trading/plans", "/trading/risk", "/data/quality"],
  data: ["/data/quality", "/trading/risk", "/trading/plans", "/reviews/journal"],
  settings: ["/trading/risk", "/data/quality", "/trading/plans", "/reviews/journal"],
};

export function getDailyActionItems(activeItemKey: PrimaryNavKey): ConfiguredDailyActionItem[] {
  const itemsByHref = new Map(dailyActionItems.map((item) => [item.href, item]));

  return dailyActionOrder[activeItemKey]
    .map((href) => itemsByHref.get(href))
    .filter((item): item is ConfiguredDailyActionItem => Boolean(item));
}

export const centerContext = {
  home: {
    title: "首页",
    defaultDetail: "公开概览",
    tabs: {},
  },
  dashboard: {
    title: "今日总览",
    defaultDetail: "今日总览",
    tabs: {},
  },
  research: {
    title: workflowDefinitions.research.title,
    defaultDetail: workflowDefinitions.research.workspaces[0].label,
    tabs: getWorkflowTabLabels("research"),
  },
  trading: {
    title: workflowDefinitions.trading.title,
    defaultDetail: workflowDefinitions.trading.workspaces[0].label,
    tabs: getWorkflowTabLabels("trading"),
  },
  reviews: {
    title: workflowDefinitions.reviews.title,
    defaultDetail: workflowDefinitions.reviews.workspaces[0].label,
    tabs: getWorkflowTabLabels("reviews"),
  },
  data: {
    title: workflowDefinitions.data.title,
    defaultDetail: workflowDefinitions.data.workspaces[0].label,
    tabs: getWorkflowTabLabels("data"),
  },
  settings: {
    title: workflowDefinitions.settings.title,
    defaultDetail: workflowDefinitions.settings.workspaces[0].label,
    tabs: getWorkflowTabLabels("settings"),
  },
} as const;

type MainContext = (typeof centerContext)[keyof typeof centerContext];

export function isNavItemActive(pathname: string, paths: readonly string[]) {
  return paths.some((path) => pathname === path || pathname.startsWith(`${path}/`));
}

export function getMainContext(pathname: string) {
  if (pathname === "/") {
    return centerContext.home;
  }
  if (pathname === "/dashboard") {
    return centerContext.dashboard;
  }
  if (pathname.startsWith("/research") || pathname.startsWith("/markets") || pathname.startsWith("/instruments") || pathname.startsWith("/watchlists") || pathname.startsWith("/news") || pathname.startsWith("/strategies") || pathname.startsWith("/backtests")) {
    return centerContext.research;
  }
  if (pathname.startsWith("/trading") || pathname.startsWith("/portfolio") || pathname.startsWith("/orders") || pathname.startsWith("/risk")) {
    return centerContext.trading;
  }
  if (pathname.startsWith("/reviews") || pathname.startsWith("/performance")) {
    return centerContext.reviews;
  }
  if (pathname.startsWith("/data")) {
    return centerContext.data;
  }
  if (pathname.startsWith("/settings") || pathname.startsWith("/brokers") || pathname.startsWith("/system")) {
    return centerContext.settings;
  }

  return centerContext.dashboard;
}

export function getContextDetail(context: MainContext, tab: string | null) {
  if (!tab) {
    return context.defaultDetail;
  }

  return (context.tabs as Record<string, string>)[tab] ?? context.defaultDetail;
}

export function getActiveTabValue(item: PrimaryNavItem, pathname: string) {
  if (!item.tabs.length) {
    return null;
  }
  const tab = getActiveTabFromPath(item, pathname);
  if (!tab) {
    return item.tabs[0].value;
  }

  return item.tabs.find((subItem) => {
    const aliases: readonly string[] = "aliases" in subItem ? subItem.aliases ?? [] : [];
    return subItem.value === tab || aliases.includes(tab);
  })?.value ?? item.tabs[0].value;
}

export function getActiveItemKey(pathname: string): PrimaryNavKey {
  return primaryNavItems.find((item) => isNavItemActive(pathname, item.paths))?.key ?? "dashboard";
}

export function getActiveItem(pathname: string) {
  return primaryNavItems.find((item) => isNavItemActive(pathname, item.paths)) ?? primaryNavItems[0];
}

export function getPrimaryHref(item: PrimaryNavItem) {
  return item.href ?? item.tabs[0]?.href ?? "/dashboard";
}

export function getSubItemHref(item: PrimaryNavItem, subItem: NavTabItem) {
  return subItem.href ?? (item.href ? `${item.href}/${subItem.value}` : undefined);
}

export function getActiveTabFromPath(item: PrimaryNavItem, pathname: string) {
  const legacyTab = getLegacyTabFromPath(pathname);
  if (legacyTab) {
    return legacyTab;
  }
  if (!item.href || pathname === item.href || !pathname.startsWith(`${item.href}/`)) {
    return null;
  }
  const segments = pathname.slice(item.href.length + 1).split("/");
  if (item.key === "data" && segments[0] === "legacy") {
    return segments[1] ?? null;
  }
  return segments[0] ?? null;
}

function getLegacyTabFromPath(pathname: string) {
  if (pathname.startsWith("/markets")) {
    return "market-rules";
  }
  if (pathname.startsWith("/instruments") || pathname.startsWith("/watchlists")) {
    return "instrument-pool";
  }
  if (pathname.startsWith("/news")) {
    return "event-radar";
  }
  if (pathname.startsWith("/strategies") || pathname.startsWith("/backtests")) {
    return "strategy-validation";
  }
  if (pathname.startsWith("/portfolio")) {
    return "positions";
  }
  if (pathname.startsWith("/orders")) {
    return "plans";
  }
  if (pathname.startsWith("/risk")) {
    return "risk";
  }
  if (pathname.startsWith("/performance")) {
    return "performance";
  }
  if (pathname.startsWith("/brokers")) {
    return "trading-access";
  }
  if (pathname.startsWith("/system")) {
    return "system";
  }
  return null;
}
