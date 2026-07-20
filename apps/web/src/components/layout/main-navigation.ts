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
    tabs: [
      { value: "overview", label: "研究概览" },
      { value: "market-rules", label: "市场规则" },
      { value: "instrument-pool", label: "标的管理" },
      { value: "event-radar", label: "事件监测" },
      { value: "signal-desk", label: "信号管理" },
      { value: "strategy-validation", label: "策略验证" },
    ],
  },
  {
    key: "trading",
    href: "/trading",
    label: "交易",
    icon: Wallet,
    paths: ["/trading", "/portfolio", "/orders", "/risk"],
    tabs: [
      { value: "overview", label: "交易概览" },
      { value: "positions", label: "账户与持仓", aliases: ["portfolio"] },
      { value: "rebalance", label: "目标与再平衡" },
      { value: "plans", label: "交易计划", aliases: ["orders"] },
      { value: "execution", label: "订单执行" },
      { value: "records", label: "成交记录" },
      { value: "risk", label: "风控与安全" },
    ],
  },
  {
    key: "reviews",
    href: "/reviews",
    label: "复盘",
    icon: ClipboardCheck,
    paths: ["/reviews", "/performance"],
    tabs: [
      { value: "overview", label: "复盘总览" },
      { value: "journal", label: "每日复盘" },
      { value: "trades", label: "交易归因" },
      { value: "performance", label: "绩效分析" },
    ],
  },
  {
    key: "data",
    href: "/data",
    label: "数据",
    icon: Database,
    paths: ["/data", "/market-data"],
    tabs: [
      { value: "items", label: "数据项管理" },
      { value: "sources", label: "数据源管理" },
      { value: "runs", label: "同步与运行记录" },
    ],
  },
  {
    key: "settings",
    href: "/settings",
    label: "设置",
    icon: Settings,
    paths: ["/settings", "/brokers", "/system"],
    tabs: [
      { value: "overview", label: "设置概览" },
      { value: "account-security", label: "账户安全", aliases: ["identity", "sessions"] },
      { value: "trading-access", label: "交易接入", aliases: ["accounts", "brokers"] },
      { value: "system", label: "系统运行" },
    ],
  },
] as const satisfies readonly PrimaryNavItem[];

export const dailyActionItems = [
  { href: "/data/items", label: "数据核验", icon: Database },
  { href: "/trading/risk", label: "风险检查", icon: ShieldCheck },
  { href: "/trading/plans", label: "交易计划", icon: ListChecks },
  { href: "/reviews/journal", label: "收盘复盘", icon: ClipboardCheck },
] as const satisfies readonly DailyActionItem[];

type ConfiguredDailyActionItem = (typeof dailyActionItems)[number];
type DailyActionHref = ConfiguredDailyActionItem["href"];

export type PrimaryNavKey = (typeof primaryNavItems)[number]["key"];

export const dailyActionGuidance: Record<PrimaryNavKey, string> = {
  dashboard: "先看总览，再决定今天是否需要研究、交易或复盘。",
  research: "先确认数据口径，再把候选标的推进到可验证信号。",
  trading: "先检查风控，再确认计划，避免低频交易变成临场冲动。",
  reviews: "先记录事实，再归因偏差，把改进动作留到下一次执行前。",
  data: "先保证数据可信，再让研究、交易和复盘口径保持一致。",
  settings: "先确认账户、安全开关和系统状态，再开放交易动作。",
};

const dailyActionOrder: Record<PrimaryNavKey, readonly DailyActionHref[]> = {
  dashboard: ["/data/items", "/trading/risk", "/trading/plans", "/reviews/journal"],
  research: ["/data/items", "/trading/plans", "/trading/risk", "/reviews/journal"],
  trading: ["/trading/risk", "/trading/plans", "/data/items", "/reviews/journal"],
  reviews: ["/reviews/journal", "/trading/plans", "/trading/risk", "/data/items"],
  data: ["/data/items", "/trading/risk", "/trading/plans", "/reviews/journal"],
  settings: ["/trading/risk", "/data/items", "/trading/plans", "/reviews/journal"],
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
    title: "研究",
    defaultDetail: "研究概览",
    tabs: {
      overview: "研究概览",
      "market-rules": "市场规则",
      "instrument-pool": "标的管理",
      "event-radar": "事件监测",
      "signal-desk": "信号管理",
      "strategy-validation": "策略验证",
    },
  },
  trading: {
    title: "交易",
    defaultDetail: "交易概览",
    tabs: {
      overview: "交易概览",
      positions: "账户与持仓",
      portfolio: "账户与持仓",
      rebalance: "目标与再平衡",
      plans: "交易计划",
      orders: "交易计划",
      execution: "订单执行",
      records: "成交记录",
      risk: "风控与安全",
    },
  },
  reviews: {
    title: "复盘",
    defaultDetail: "复盘总览",
    tabs: {
      overview: "复盘总览",
      journal: "每日复盘",
      trades: "交易归因",
      performance: "绩效分析",
    },
  },
  data: {
    title: "数据",
    defaultDetail: "数据项管理",
    tabs: {
      items: "数据项管理",
      sources: "数据源管理",
      runs: "同步与运行记录",
    },
  },
  settings: {
    title: "设置",
    defaultDetail: "设置概览",
    tabs: {
      overview: "设置概览",
      "account-security": "账户安全",
      identity: "账户安全",
      sessions: "账户安全",
      "trading-access": "交易接入",
      accounts: "交易接入",
      brokers: "交易接入",
      system: "系统运行",
    },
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
  if (pathname.startsWith("/data") || pathname.startsWith("/market-data")) {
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
  return pathname.slice(item.href.length + 1).split("/")[0] ?? null;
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
  if (pathname.startsWith("/market-data")) {
    return "items";
  }
  if (pathname.startsWith("/brokers")) {
    return "trading-access";
  }
  if (pathname.startsWith("/system")) {
    return "system";
  }
  return null;
}
