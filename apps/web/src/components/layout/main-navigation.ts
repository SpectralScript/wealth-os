import {
  BookOpenCheck,
  BriefcaseBusiness,
  ChartNoAxesCombined,
  ClipboardCheck,
  Database,
  FlaskConical,
  GraduationCap,
  Home,
  Landmark,
  Search,
  Settings,
  ShieldCheck,
  Workflow,
  type LucideIcon,
} from "lucide-react";

import { workflowDefinitions } from "@/components/layout/workflow-definitions";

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
  { key: "today", href: "/dashboard", label: "今日", icon: Home, paths: ["/dashboard"], tabs: [] },
  { key: "workflows", href: "/workflows", label: "工作流", icon: Workflow, paths: ["/workflows"], tabs: [] },
  {
    key: "market",
    href: "/research/market-rules",
    label: "市场",
    icon: ChartNoAxesCombined,
    paths: ["/markets", "/news", "/data", "/research/market-rules", "/research/event-radar"],
    tabs: [
      { value: "market-rules", label: "市场规则", href: "/research/market-rules" },
      { value: "event-radar", label: "事件监测", href: "/research/event-radar" },
      { value: "sources", label: "外部数据源", href: "/data/sources" },
      { value: "assets", label: "标准数据", href: "/data/assets" },
    ],
  },
  {
    key: "research",
    href: "/research/overview",
    label: "研究",
    icon: Search,
    paths: ["/research/overview", "/research/data-context"],
    tabs: [
      { value: "overview", label: "研究概览", href: "/research/overview" },
      { value: "data-context", label: "证据与假设", href: "/research/data-context" },
    ],
  },
  {
    key: "instruments",
    href: "/research/instrument-pool",
    label: "证券",
    icon: Landmark,
    paths: ["/instruments", "/watchlists", "/research/instrument-pool"],
    tabs: [
      { value: "instrument-pool", label: "证券与观察清单", href: "/research/instrument-pool" },
    ],
  },
  {
    key: "quant",
    href: "/research/signal-desk",
    label: "量化",
    icon: FlaskConical,
    paths: ["/strategies", "/backtests", "/research/signal-desk", "/research/strategy-validation"],
    tabs: [
      { value: "signal-desk", label: "信号管理", href: "/research/signal-desk" },
      { value: "strategy-validation", label: "策略与实验", href: "/research/strategy-validation" },
    ],
  },
  {
    key: "portfolio",
    href: "/trading/positions",
    label: "组合",
    icon: BriefcaseBusiness,
    paths: ["/portfolio", "/trading/overview", "/trading/positions", "/trading/rebalance"],
    tabs: [
      { value: "positions", label: "账户与持仓", href: "/trading/positions" },
      { value: "rebalance", label: "目标与再平衡", href: "/trading/rebalance" },
    ],
  },
  {
    key: "risk",
    href: "/trading/risk",
    label: "风险",
    icon: ShieldCheck,
    paths: ["/risk", "/trading/risk"],
    tabs: [],
  },
  {
    key: "decisions",
    href: "/trading/plans",
    label: "决策与复盘",
    icon: ClipboardCheck,
    paths: [
      "/orders",
      "/reviews",
      "/performance",
      "/trading/plans",
      "/trading/execution",
      "/trading/records",
    ],
    tabs: [
      { value: "plans", label: "决策与执行计划", href: "/trading/plans" },
      { value: "overview", label: "复盘总览", href: "/reviews/overview" },
      { value: "journal", label: "每日复盘", href: "/reviews/journal" },
      { value: "trades", label: "交易复盘", href: "/reviews/trades" },
      { value: "performance", label: "绩效分析", href: "/reviews/performance" },
    ],
  },
  {
    key: "learning",
    href: "/learning",
    label: "学习",
    icon: GraduationCap,
    paths: ["/learning"],
    tabs: [],
  },
  {
    key: "system",
    href: "/settings",
    label: "系统",
    icon: Settings,
    paths: ["/settings", "/brokers", "/system"],
    tabs: workflowDefinitions.settings.workspaces,
  },
] as const satisfies readonly PrimaryNavItem[];

export const dailyActionItems = [
  { href: "/workflows", label: "工作流", icon: Workflow },
  { href: "/data/assets", label: "数据核验", icon: Database },
  { href: "/trading/risk", label: "风险检查", icon: ShieldCheck },
  { href: "/reviews/journal", label: "复盘记录", icon: BookOpenCheck },
] as const satisfies readonly DailyActionItem[];

type ConfiguredDailyActionItem = (typeof dailyActionItems)[number];
type DailyActionHref = ConfiguredDailyActionItem["href"];
export type PrimaryNavKey = (typeof primaryNavItems)[number]["key"];

export const dailyActionGuidance: Record<PrimaryNavKey, string> = {
  today: "先处理阻断、人工确认与到期事项，再查看其他信息。",
  workflows: "确认当前实例的实际执行者、正式结果位置和唯一下一步。",
  market: "先核对来源、时间与 Data 质量，再解释市场变化。",
  research: "把来源、证据、假设、反方和失效条件保持可追溯。",
  instruments: "用统一 security_id 查看证券的跨模块事实与历史。",
  quant: "先固定 Data 与实验版本，再使用运行结果支持判断。",
  portfolio: "围绕资本、持仓、暴露和目标漂移检查组合状态。",
  risk: "硬风险失败关闭；软风险只形成候选并等待人工判断。",
  decisions: "分开机会、材料包、人工决定、执行事实与复盘结果。",
  learning: "围绕真实任务补足能力缺口，并用应用证据验证迁移。",
  system: "核对权限、连接、审计和系统健康后再处理高影响配置。",
};

const defaultActionOrder: readonly DailyActionHref[] = [
  "/workflows", "/trading/risk", "/data/assets", "/reviews/journal",
];

const dailyActionOrder: Record<PrimaryNavKey, readonly DailyActionHref[]> = {
  today: defaultActionOrder,
  workflows: defaultActionOrder,
  market: ["/data/assets", "/workflows", "/trading/risk", "/reviews/journal"],
  research: ["/workflows", "/data/assets", "/trading/risk", "/reviews/journal"],
  instruments: defaultActionOrder,
  quant: ["/data/assets", "/workflows", "/trading/risk", "/reviews/journal"],
  portfolio: ["/trading/risk", "/workflows", "/data/assets", "/reviews/journal"],
  risk: ["/trading/risk", "/workflows", "/data/assets", "/reviews/journal"],
  decisions: ["/workflows", "/trading/risk", "/reviews/journal", "/data/assets"],
  learning: ["/workflows", "/reviews/journal", "/data/assets", "/trading/risk"],
  system: ["/workflows", "/data/assets", "/trading/risk", "/reviews/journal"],
};

export function getDailyActionItems(activeItemKey: PrimaryNavKey): ConfiguredDailyActionItem[] {
  const itemsByHref = new Map(dailyActionItems.map((item) => [item.href, item]));
  return dailyActionOrder[activeItemKey]
    .map((href) => itemsByHref.get(href))
    .filter((item): item is ConfiguredDailyActionItem => Boolean(item));
}

export const centerContext = {
  home: { title: "首页", defaultDetail: "公开概览", tabs: {} },
} as const;

export function isNavItemActive(pathname: string, paths: readonly string[]) {
  return paths.some((path) => pathname === path || pathname.startsWith(`${path}/`));
}

export function getMainContext(pathname: string) {
  if (pathname === "/") return centerContext.home;
  const item = getActiveItem(pathname);
  return {
    title: item.label,
    defaultDetail: item.tabs[0]?.label ?? item.label,
    tabs: Object.fromEntries(item.tabs.map((tab) => [tab.value, tab.label])) as Record<string, string>,
  };
}

export function getContextDetail(context: { defaultDetail: string; tabs: Record<string, string> | object }, tab: string | null) {
  if (!tab) return context.defaultDetail;
  return (context.tabs as Record<string, string>)[tab] ?? context.defaultDetail;
}

export function getActiveTabValue(item: PrimaryNavItem, pathname: string) {
  if (!item.tabs.length) return null;
  const tab = getActiveTabFromPath(item, pathname);
  if (!tab) return item.tabs[0].value;
  return item.tabs.find((subItem) => subItem.value === tab || subItem.aliases?.includes(tab))?.value ?? item.tabs[0].value;
}

export function getActiveItemKey(pathname: string): PrimaryNavKey {
  return primaryNavItems.find((item) => isNavItemActive(pathname, item.paths))?.key ?? "today";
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
  const explicit = item.tabs.find((tab) => tab.href && isNavItemActive(pathname, [tab.href]));
  if (explicit) return explicit.value;
  const legacy = getLegacyTabFromPath(pathname);
  if (legacy) return legacy;
  if (!item.href || pathname === item.href || !pathname.startsWith(`${item.href}/`)) return null;
  return pathname.slice(item.href.length + 1).split("/")[0] ?? null;
}

function getLegacyTabFromPath(pathname: string) {
  if (pathname.startsWith("/markets")) return "market-rules";
  if (pathname.startsWith("/instruments") || pathname.startsWith("/watchlists")) return "instrument-pool";
  if (pathname.startsWith("/news")) return "event-radar";
  if (pathname.startsWith("/strategies") || pathname.startsWith("/backtests")) return "strategy-validation";
  if (pathname.startsWith("/portfolio")) return "positions";
  if (pathname.startsWith("/orders")) return "plans";
  if (pathname.startsWith("/performance")) return "performance";
  if (pathname.startsWith("/brokers")) return "trading-access";
  if (pathname.startsWith("/system")) return "system";
  return null;
}
