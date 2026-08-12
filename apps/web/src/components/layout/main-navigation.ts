import {
  BookOpenCheck,
  BriefcaseBusiness,
  ClipboardCheck,
  Database,
  FlaskConical,
  Home,
  ListTodo,
  Search,
  Settings,
  ShieldCheck,
  type LucideIcon,
} from "lucide-react";

import { workflowDefinitions } from "@/components/layout/workflow-definitions";

export type MainNavigationAvailability = "existing" | "planned";
export type MainNavigationPageType = "overview";
export type NavigationPermissionContract = {
  visibility: "authenticated";
  navigationGuard: "authenticated-layout";
  resourceAuthorization: "api";
  actionAuthorization: "api";
  requiredModuleRoles: null;
};

export type NavigationBadgeSource =
  | { kind: "none" }
  | {
      kind: "server-projection";
      projection: string;
      availability: "planned";
      authority: "server";
    };

export type NavigationEmptyAction = {
  label: string;
  target: string;
  kind: "navigate";
} & (
  | { targetAvailability: "existing"; disabled: false; disabledReason: null }
  | { targetAvailability: "planned"; disabled: true; disabledReason: string }
);

export type NavigationDesktopBehavior = {
  navigation: "sidebar";
  pattern: "desktop-workspace";
  contentOrder: readonly string[];
  primaryActionPlacement: string;
};

export type NavigationMobileBehavior = {
  navigation: "navigation-sheet";
  pattern: "narrow-review";
  contentOrder: readonly string[];
  primaryActionPlacement: string;
  highRiskBehavior: string;
  tableBehavior: "summary-list-with-detail-link";
};

type NavigationAvailabilityContract =
  | { availability: "existing"; disabled: false; disabledReason: null }
  | { availability: "planned"; disabled: true; disabledReason: string };

export type MainNavigationRegistryItem = {
  key: string;
  label: string;
  canonicalHref: string;
  pageType: MainNavigationPageType;
  paths: readonly string[];
  featureFlag: string | null;
  permission: NavigationPermissionContract;
  badgeSource: NavigationBadgeSource;
  emptyAction: NavigationEmptyAction;
  desktopBehavior: NavigationDesktopBehavior;
  mobileBehavior: NavigationMobileBehavior;
} & NavigationAvailabilityContract;

const authenticatedNavigationPermission = {
  visibility: "authenticated",
  navigationGuard: "authenticated-layout",
  resourceAuthorization: "api",
  actionAuthorization: "api",
  requiredModuleRoles: null,
} as const satisfies NavigationPermissionContract;

/**
 * WealthOS 最终一级导航的唯一注册表。
 *
 * `planned` 入口只声明目标 IA，不代表对应页面已经可用。当前壳层直接使用本注册表；
 * 注册表只解析 canonical path，不兼容旧路径。
 */
export const mainNavigationRegistry = [
  {
    key: "home",
    label: "工作台",
    canonicalHref: "/home",
    pageType: "overview",
    paths: ["/home"],
    featureFlag: null,
    permission: authenticatedNavigationPermission,
    availability: "existing",
    disabled: false,
    disabledReason: null,
    badgeSource: {
      kind: "server-projection",
      projection: "task-attention-summary",
      availability: "planned",
      authority: "server",
    },
    emptyAction: {
      label: "开始首次设置",
      target: "/settings/onboarding",
      kind: "navigate",
      targetAvailability: "planned",
      disabled: true,
      disabledReason: "首次设置路由将在 R01 的具体开发轮次中确认。",
    },
    desktopBehavior: {
      navigation: "sidebar",
      pattern: "desktop-workspace",
      contentOrder: ["today_summary", "needs_attention", "risk_and_data_health", "recent_work"],
      primaryActionPlacement: "page_header",
    },
    mobileBehavior: {
      navigation: "navigation-sheet",
      pattern: "narrow-review",
      contentOrder: ["needs_attention", "risk_and_data_health", "today_summary", "recent_work"],
      primaryActionPlacement: "after_attention_summary",
      highRiskBehavior: "link_to_full_evidence_before_confirmation",
      tableBehavior: "summary-list-with-detail-link",
    },
  },
  {
    key: "data",
    label: "数据管理",
    canonicalHref: "/data",
    pageType: "overview",
    paths: ["/data"],
    featureFlag: null,
    permission: authenticatedNavigationPermission,
    availability: "existing",
    disabled: false,
    disabledReason: null,
    badgeSource: {
      kind: "server-projection",
      projection: "data-quality-summary",
      availability: "planned",
      authority: "server",
    },
    emptyAction: {
      label: "导入离线文件",
      target: "/data/imports/new",
      kind: "navigate",
      targetAvailability: "planned",
      disabled: true,
      disabledReason: "统一导入向导将在 R01 的具体开发轮次中确认。",
    },
    desktopBehavior: {
      navigation: "sidebar",
      pattern: "desktop-workspace",
      contentOrder: ["health_summary", "assets_and_sources", "runs", "quality_issues", "releases"],
      primaryActionPlacement: "page_header",
    },
    mobileBehavior: {
      navigation: "navigation-sheet",
      pattern: "narrow-review",
      contentOrder: ["quality_issues", "health_summary", "runs", "assets_and_sources", "releases"],
      primaryActionPlacement: "after_health_summary",
      highRiskBehavior: "publishing_requires_desktop_full_confirmation",
      tableBehavior: "summary-list-with-detail-link",
    },
  },
  {
    key: "research",
    label: "投资研究",
    canonicalHref: "/research",
    pageType: "overview",
    paths: ["/research"],
    featureFlag: null,
    permission: authenticatedNavigationPermission,
    availability: "existing",
    disabled: false,
    disabledReason: null,
    badgeSource: { kind: "none" },
    emptyAction: {
      label: "创建研究项目",
      target: "/research/projects/new",
      kind: "navigate",
      targetAvailability: "planned",
      disabled: true,
      disabledReason: "研究项目创建入口将在 R03 的具体开发轮次中确认。",
    },
    desktopBehavior: {
      navigation: "sidebar",
      pattern: "desktop-workspace",
      contentOrder: [
        "project_header",
        "hypothesis",
        "support_and_oppose_evidence",
        "materials",
        "conclusion",
      ],
      primaryActionPlacement: "page_header",
    },
    mobileBehavior: {
      navigation: "navigation-sheet",
      pattern: "narrow-review",
      contentOrder: [
        "project_header",
        "hypothesis",
        "support_and_oppose_evidence",
        "materials",
        "conclusion",
      ],
      primaryActionPlacement: "after_evidence_balance",
      highRiskBehavior: "approval_requires_full_support_and_oppose_evidence",
      tableBehavior: "summary-list-with-detail-link",
    },
  },
  {
    key: "quant",
    label: "量化分析",
    canonicalHref: "/quant",
    pageType: "overview",
    paths: ["/quant"],
    featureFlag: null,
    permission: authenticatedNavigationPermission,
    availability: "planned",
    disabled: true,
    disabledReason: "量化分析页面将在 R02 的具体开发轮次中确认。",
    badgeSource: { kind: "none" },
    emptyAction: {
      label: "创建量化项目",
      target: "/quant/projects/new",
      kind: "navigate",
      targetAvailability: "planned",
      disabled: true,
      disabledReason: "量化项目创建入口将在 R02 的具体开发轮次中确认。",
    },
    desktopBehavior: {
      navigation: "sidebar",
      pattern: "desktop-workspace",
      contentOrder: ["project_header", "run_status", "metrics", "comparison", "artifacts"],
      primaryActionPlacement: "page_header",
    },
    mobileBehavior: {
      navigation: "navigation-sheet",
      pattern: "narrow-review",
      contentOrder: ["run_status", "metrics", "comparison", "project_header", "artifacts"],
      primaryActionPlacement: "after_run_status",
      highRiskBehavior: "strategy_adoption_requires_desktop_full_evaluation",
      tableBehavior: "summary-list-with-detail-link",
    },
  },
  {
    key: "portfolio",
    label: "组合管理",
    canonicalHref: "/portfolio",
    pageType: "overview",
    paths: ["/portfolio"],
    featureFlag: null,
    permission: authenticatedNavigationPermission,
    availability: "existing",
    disabled: false,
    disabledReason: null,
    badgeSource: { kind: "none" },
    emptyAction: {
      label: "导入初始组合",
      target: "/data/imports/new",
      kind: "navigate",
      targetAvailability: "planned",
      disabled: true,
      disabledReason: "统一导入向导将在 R01 或 R04 的具体开发轮次中确认。",
    },
    desktopBehavior: {
      navigation: "sidebar",
      pattern: "desktop-workspace",
      contentOrder: ["valuation_summary", "accounts_and_cash", "positions", "transactions", "performance"],
      primaryActionPlacement: "page_header",
    },
    mobileBehavior: {
      navigation: "navigation-sheet",
      pattern: "narrow-review",
      contentOrder: ["valuation_summary", "accounts_and_cash", "positions", "transactions", "performance"],
      primaryActionPlacement: "after_valuation_summary",
      highRiskBehavior: "history_correction_requires_full_preview",
      tableBehavior: "summary-list-with-detail-link",
    },
  },
  {
    key: "risk",
    label: "风险管理",
    canonicalHref: "/risk",
    pageType: "overview",
    paths: ["/risk"],
    featureFlag: null,
    permission: authenticatedNavigationPermission,
    availability: "existing",
    disabled: false,
    disabledReason: null,
    badgeSource: {
      kind: "server-projection",
      projection: "risk-alert-summary",
      availability: "planned",
      authority: "server",
    },
    emptyAction: {
      label: "检查组合与数据要求",
      target: "/portfolio",
      kind: "navigate",
      targetAvailability: "existing",
      disabled: false,
      disabledReason: null,
    },
    desktopBehavior: {
      navigation: "sidebar",
      pattern: "desktop-workspace",
      contentOrder: ["risk_summary", "issues", "exposures", "scenarios", "impact_links"],
      primaryActionPlacement: "page_header",
    },
    mobileBehavior: {
      navigation: "navigation-sheet",
      pattern: "narrow-review",
      contentOrder: ["issues", "risk_summary", "impact_links", "exposures", "scenarios"],
      primaryActionPlacement: "after_blocking_issues",
      highRiskBehavior: "exception_requires_full_reason_and_scope",
      tableBehavior: "summary-list-with-detail-link",
    },
  },
  {
    key: "decisions",
    label: "投资决策",
    canonicalHref: "/decisions",
    pageType: "overview",
    paths: ["/decisions"],
    featureFlag: null,
    permission: authenticatedNavigationPermission,
    availability: "existing",
    disabled: false,
    disabledReason: null,
    badgeSource: {
      kind: "server-projection",
      projection: "decision-attention-summary",
      availability: "planned",
      authority: "server",
    },
    emptyAction: {
      label: "查看风险与建议",
      target: "/risk",
      kind: "navigate",
      targetAvailability: "existing",
      disabled: false,
      disabledReason: null,
    },
    desktopBehavior: {
      navigation: "sidebar",
      pattern: "desktop-workspace",
      contentOrder: [
        "needs_decision",
        "evidence_and_conflicts",
        "impact",
        "action_list",
        "external_facts",
      ],
      primaryActionPlacement: "page_header",
    },
    mobileBehavior: {
      navigation: "navigation-sheet",
      pattern: "narrow-review",
      contentOrder: [
        "needs_decision",
        "impact",
        "evidence_and_conflicts",
        "action_list",
        "external_facts",
      ],
      primaryActionPlacement: "after_full_evidence",
      highRiskBehavior: "approval_never_available_before_full_evidence",
      tableBehavior: "summary-list-with-detail-link",
    },
  },
  {
    key: "reviews",
    label: "复盘",
    canonicalHref: "/reviews",
    pageType: "overview",
    paths: ["/reviews"],
    featureFlag: null,
    permission: authenticatedNavigationPermission,
    availability: "existing",
    disabled: false,
    disabledReason: null,
    badgeSource: { kind: "none" },
    emptyAction: {
      label: "查看等待对账事项",
      target: "/decisions/reconciliation",
      kind: "navigate",
      targetAvailability: "planned",
      disabled: true,
      disabledReason: "投资决策对账入口将在 R04 的具体开发轮次中确认。",
    },
    desktopBehavior: {
      navigation: "sidebar",
      pattern: "desktop-workspace",
      contentOrder: [
        "review_summary",
        "plan_vs_actual",
        "attribution",
        "unknowns",
        "improvement_actions",
      ],
      primaryActionPlacement: "page_header",
    },
    mobileBehavior: {
      navigation: "navigation-sheet",
      pattern: "narrow-review",
      contentOrder: [
        "review_summary",
        "improvement_actions",
        "plan_vs_actual",
        "attribution",
        "unknowns",
      ],
      primaryActionPlacement: "after_review_summary",
      highRiskBehavior: "review_never_rewrites_original_decision",
      tableBehavior: "summary-list-with-detail-link",
    },
  },
  {
    key: "tasks",
    label: "任务管理",
    canonicalHref: "/tasks",
    pageType: "overview",
    paths: ["/tasks"],
    featureFlag: null,
    permission: authenticatedNavigationPermission,
    availability: "planned",
    disabled: true,
    disabledReason: "任务管理页面将在 R06 基于现有 Task/ProgramRun 契约继续设计。",
    badgeSource: {
      kind: "server-projection",
      projection: "task-attention-summary",
      availability: "planned",
      authority: "server",
    },
    emptyAction: {
      label: "查看日常巡检",
      target: "/home",
      kind: "navigate",
      targetAvailability: "existing",
      disabled: false,
      disabledReason: null,
    },
    desktopBehavior: {
      navigation: "sidebar",
      pattern: "desktop-workspace",
      contentOrder: ["needs_attention", "my_tasks", "program_runs", "timeline", "schedules"],
      primaryActionPlacement: "page_header",
    },
    mobileBehavior: {
      navigation: "navigation-sheet",
      pattern: "narrow-review",
      contentOrder: ["needs_attention", "my_tasks", "program_runs", "timeline", "schedules"],
      primaryActionPlacement: "after_needs_attention",
      highRiskBehavior: "task_completion_never_implies_business_approval",
      tableBehavior: "summary-list-with-detail-link",
    },
  },
  {
    key: "settings",
    label: "设置",
    canonicalHref: "/settings",
    pageType: "overview",
    paths: ["/settings"],
    featureFlag: null,
    permission: authenticatedNavigationPermission,
    availability: "existing",
    disabled: false,
    disabledReason: null,
    badgeSource: {
      kind: "server-projection",
      projection: "diagnostic-health-summary",
      availability: "planned",
      authority: "server",
    },
    emptyAction: {
      label: "开始设置向导",
      target: "/settings/onboarding",
      kind: "navigate",
      targetAvailability: "planned",
      disabled: true,
      disabledReason: "首次设置路由将在 R01 的具体开发轮次中确认。",
    },
    desktopBehavior: {
      navigation: "sidebar",
      pattern: "desktop-workspace",
      contentOrder: ["profile_and_preferences", "connections", "privacy", "backup", "system_health"],
      primaryActionPlacement: "page_header",
    },
    mobileBehavior: {
      navigation: "navigation-sheet",
      pattern: "narrow-review",
      contentOrder: ["system_health", "connections", "backup", "privacy", "profile_and_preferences"],
      primaryActionPlacement: "after_system_health",
      highRiskBehavior: "sensitive_authorization_requires_explicit_scope_confirmation",
      tableBehavior: "summary-list-with-detail-link",
    },
  },
] as const satisfies readonly MainNavigationRegistryItem[];

export type MainNavigationKey = (typeof mainNavigationRegistry)[number]["key"];
export const mainNavigationKeys: readonly MainNavigationKey[] = mainNavigationRegistry.map(
  ({ key }) => key,
);

export type GlobalNavigationAction = {
  key: "ai";
  kind: "global-action";
  label: string;
  surfaceType: "overlay";
  permission: NavigationPermissionContract;
  availability: "existing";
  disabled: false;
  disabledReason: null;
  featureFlag: string | null;
  badgeSource: NavigationBadgeSource;
  emptyAction: Omit<NavigationEmptyAction, "kind"> & { kind: "open_dialog" };
  desktopBehavior: NavigationDesktopBehavior & { placement: "global-header" };
  mobileBehavior: NavigationMobileBehavior & { trigger: "global-trigger" };
};

export const globalNavigationActions = [
  {
    key: "ai",
    kind: "global-action",
    label: "AI 助手",
    surfaceType: "overlay",
    permission: authenticatedNavigationPermission,
    availability: "existing",
    disabled: false,
    disabledReason: null,
    featureFlag: null,
    badgeSource: { kind: "none" },
    emptyAction: {
      label: "选择当前页面对象",
      target: "ai://context-picker",
      kind: "open_dialog",
      targetAvailability: "planned",
      disabled: true,
      disabledReason: "AI 上下文选择器将在 R07 的具体开发轮次中确认。",
    },
    desktopBehavior: {
      navigation: "sidebar",
      pattern: "desktop-workspace",
      contentOrder: ["context_scope", "conversation", "citations", "candidate_actions", "privacy"],
      primaryActionPlacement: "drawer_footer",
      placement: "global-header",
    },
    mobileBehavior: {
      navigation: "navigation-sheet",
      pattern: "narrow-review",
      contentOrder: ["context_scope", "privacy", "conversation", "citations", "candidate_actions"],
      primaryActionPlacement: "after_citations",
      highRiskBehavior: "candidate_can_only_create_draft_after_explicit_confirmation",
      tableBehavior: "summary-list-with-detail-link",
      trigger: "global-trigger",
    },
  },
] as const satisfies readonly GlobalNavigationAction[];

export type MainNavigationMatch = {
  item: (typeof mainNavigationRegistry)[number];
  matchedPath: string;
  matchedBy: "path";
};

function isPathMatch(pathname: string, candidate: string) {
  return pathname === candidate || pathname.startsWith(`${candidate}/`);
}

export function resolveMainNavigation(pathname: string): MainNavigationMatch | null {
  const candidates = mainNavigationRegistry.flatMap((item) =>
    item.paths.map((path) => ({ item, matchedPath: path, matchedBy: "path" as const })),
  );

  return (
    candidates
      .filter((candidate) => isPathMatch(pathname, candidate.matchedPath))
      .sort((left, right) => right.matchedPath.length - left.matchedPath.length)[0] ?? null
  );
}

export type NavTabItem = {
  value: string;
  label: string;
  aliases?: readonly string[];
  href?: string;
};

export type PrimaryNavItem = {
  key: MainNavigationKey;
  href?: string;
  label: string;
  icon: LucideIcon;
  paths: readonly string[];
  tabs: readonly NavTabItem[];
  disabled: boolean;
  disabledReason: string | null;
};

export type DailyActionItem = {
  href: string;
  label: string;
  icon: LucideIcon;
};

const researchTabs = [
  { value: "overview", label: "研究概览", href: "/research/overview" },
  { value: "market-rules", label: "市场规则", href: "/research/market-rules" },
  { value: "data-context", label: "数据证据", href: "/research/data-context" },
  { value: "instrument-pool", label: "标的管理", href: "/research/instrument-pool" },
  { value: "event-radar", label: "事件监测", href: "/research/event-radar" },
] as const satisfies readonly NavTabItem[];

const primaryNavigationPresentation = {
  home: { icon: Home, paths: ["/home"], tabs: [] },
  data: { icon: Database, paths: ["/data"], tabs: workflowDefinitions.data.workspaces },
  research: {
    icon: Search,
    paths: ["/research", "/instruments", "/watchlists"],
    tabs: researchTabs,
  },
  quant: {
    icon: FlaskConical,
    paths: ["/quant", "/research/signal-desk", "/research/strategy-validation"],
    tabs: [
      { value: "signal-desk", label: "信号管理", href: "/research/signal-desk" },
      { value: "strategy-validation", label: "策略验证", href: "/research/strategy-validation" },
    ],
  },
  portfolio: {
    icon: BriefcaseBusiness,
    paths: ["/portfolio", "/trading/overview", "/trading/positions", "/trading/rebalance"],
    tabs: [
      { value: "positions", label: "账户与持仓", href: "/trading/positions" },
      { value: "rebalance", label: "目标与再平衡", href: "/trading/rebalance" },
    ],
  },
  risk: { icon: ShieldCheck, paths: ["/risk", "/trading/risk"], tabs: [] },
  decisions: { icon: ClipboardCheck, paths: ["/decisions"], tabs: [] },
  reviews: { icon: BookOpenCheck, paths: ["/reviews"], tabs: workflowDefinitions.reviews.workspaces },
  tasks: { icon: ListTodo, paths: ["/tasks"], tabs: [] },
  settings: { icon: Settings, paths: ["/settings"], tabs: workflowDefinitions.settings.workspaces },
} as const satisfies Record<
  MainNavigationKey,
  { icon: LucideIcon; paths: readonly string[]; tabs: readonly NavTabItem[] }
>;

/** 最终 registry 是一级入口身份、顺序、可用性与 canonical href 的唯一来源。 */
export const primaryNavItems: readonly PrimaryNavItem[] = mainNavigationRegistry.map((item) => {
  const presentation = primaryNavigationPresentation[item.key];

  return {
    key: item.key,
    href: item.disabled ? undefined : item.canonicalHref,
    label: item.label,
    icon: presentation.icon,
    paths: presentation.paths,
    tabs: presentation.tabs,
    disabled: item.disabled,
    disabledReason: item.disabledReason,
  };
});

export const dailyActionItems = [
  { href: "/data/assets", label: "数据核验", icon: Database },
  { href: "/trading/risk", label: "风险检查", icon: ShieldCheck },
  { href: "/reviews/journal", label: "复盘记录", icon: BookOpenCheck },
] as const satisfies readonly DailyActionItem[];

type ConfiguredDailyActionItem = (typeof dailyActionItems)[number];
type DailyActionHref = ConfiguredDailyActionItem["href"];
export type PrimaryNavKey = MainNavigationKey;

export const dailyActionGuidance: Record<PrimaryNavKey, string> = {
  home: "先处理阻断、人工确认与到期事项，再查看其他信息。",
  data: "先核对来源、时间与 Data 质量，再解释数据变化。",
  research: "把来源、证据、假设、反方和失效条件保持可追溯。",
  quant: "先固定 Data 与实验版本，再使用运行结果支持判断。",
  portfolio: "围绕资本、持仓、暴露和目标漂移检查组合状态。",
  risk: "硬风险失败关闭；软风险只形成候选并等待人工判断。",
  decisions: "分开建议、证据、本人决定和已发生的外部事实。",
  reviews: "对照当时决定、实际结果和偏差，形成下一轮改进行动。",
  tasks: "先处理阻断、等待人工与失败事项，再跟进其自然业务对象。",
  settings: "核对权限、连接、审计和系统健康后再处理高影响配置。",
};

const defaultActionOrder: readonly DailyActionHref[] = [
  "/trading/risk", "/data/assets", "/reviews/journal",
];

const dailyActionOrder: Record<PrimaryNavKey, readonly DailyActionHref[]> = {
  home: defaultActionOrder,
  data: ["/data/assets", "/trading/risk", "/reviews/journal"],
  research: ["/data/assets", "/trading/risk", "/reviews/journal"],
  quant: ["/data/assets", "/trading/risk", "/reviews/journal"],
  portfolio: ["/trading/risk", "/data/assets", "/reviews/journal"],
  risk: ["/trading/risk", "/data/assets", "/reviews/journal"],
  decisions: ["/trading/risk", "/reviews/journal", "/data/assets"],
  reviews: ["/reviews/journal", "/trading/risk", "/data/assets"],
  tasks: defaultActionOrder,
  settings: ["/data/assets", "/trading/risk", "/reviews/journal"],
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
  return getActiveItem(pathname).key;
}

export function getActiveItem(pathname: string) {
  return (
    primaryNavItems
      .flatMap((item) => item.paths.map((path) => ({ item, path })))
      .filter(({ path }) => isNavItemActive(pathname, [path]))
      .sort((left, right) => right.path.length - left.path.length)[0]?.item ?? primaryNavItems[0]
  );
}

export function getPrimaryHref(item: PrimaryNavItem) {
  if (item.disabled) return undefined;
  return item.href ?? item.tabs[0]?.href ?? "/home";
}

export function getSubItemHref(item: PrimaryNavItem, subItem: NavTabItem) {
  return subItem.href ?? (item.href ? `${item.href}/${subItem.value}` : undefined);
}

export function getActiveTabFromPath(item: PrimaryNavItem, pathname: string) {
  const explicit = item.tabs.find((tab) => tab.href && isNavItemActive(pathname, [tab.href]));
  if (explicit) return explicit.value;
  if (!item.href || pathname === item.href || !pathname.startsWith(`${item.href}/`)) return null;
  return pathname.slice(item.href.length + 1).split("/")[0] ?? null;
}
