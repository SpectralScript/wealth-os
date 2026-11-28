import {
  BookOpenCheck,
  BriefcaseBusiness,
  ClipboardCheck,
  ChartCandlestick,
  Database,
  FlaskConical,
  Home,
  ListTodo,
  Search,
  Settings,
  ShieldCheck,
  type LucideIcon,
} from "lucide-react";

import { foundationModuleDefinitions } from "@/components/layout/foundation-modules";
import { workflowDefinitions } from "@/components/layout/workflow-definitions";

export type MainNavigationAvailability = "existing" | "planned";
export type MainNavigationType = "page" | "container";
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
  navigationType: MainNavigationType;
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

export const marketWorkspaces = {
  overview: { value: "overview", label: "市场环境", href: "/market/overview" },
  indices: { value: "indices", label: "指数与集合", href: "/market/indices" },
  instruments: { value: "instruments", label: "股票与基金", href: "/market/instruments" },
} as const;

/**
 * WealthOS 最终一级导航的唯一注册表。
 *
 * 当前壳层直接使用本注册表；注册表只解析 canonical path，不兼容旧路径。
 */
export const mainNavigationRegistry = [
  {
    key: "home",
    label: "工作台",
    canonicalHref: "/home",
    navigationType: "page",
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
      targetAvailability: "existing",
      disabled: false,
      disabledReason: null,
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
    key: "market",
    label: "行情分析",
    canonicalHref: marketWorkspaces.overview.href,
    navigationType: "container",
    paths: ["/market"],
    featureFlag: null,
    permission: authenticatedNavigationPermission,
    availability: "existing",
    disabled: false,
    disabledReason: null,
    badgeSource: { kind: "none" },
    emptyAction: {
      label: "查看标准数据",
      target: "/data/assets",
      kind: "navigate",
      targetAvailability: "existing",
      disabled: false,
      disabledReason: null,
    },
    desktopBehavior: {
      navigation: "sidebar",
      pattern: "desktop-workspace",
      contentOrder: ["instrument_selection", "market_chart", "observations", "factor_values"],
      primaryActionPlacement: "chart_filters",
    },
    mobileBehavior: {
      navigation: "navigation-sheet",
      pattern: "narrow-review",
      contentOrder: ["instrument_selection", "market_chart", "observations", "factor_values"],
      primaryActionPlacement: "chart_filters",
      highRiskBehavior: "read_only",
      tableBehavior: "summary-list-with-detail-link",
    },
  },
  {
    key: "data",
    label: "数据管理",
    canonicalHref: "/data/assets",
    navigationType: "container",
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
      label: "配置数据源",
      target: "/data/sources",
      kind: "navigate",
      targetAvailability: "existing",
      disabled: false,
      disabledReason: null,
    },
    desktopBehavior: {
      navigation: "sidebar",
      pattern: "desktop-workspace",
      contentOrder: ["source_catalog", "source_health", "standard_data_catalog", "standard_data_read"],
      primaryActionPlacement: "page_header",
    },
    mobileBehavior: {
      navigation: "navigation-sheet",
      pattern: "narrow-review",
      contentOrder: ["source_health", "source_catalog", "standard_data_catalog", "standard_data_read"],
      primaryActionPlacement: "after_health_summary",
      highRiskBehavior: "source_credentials_require_explicit_confirmation",
      tableBehavior: "summary-list-with-detail-link",
    },
  },
  {
    key: "research",
    label: "投资研究",
    canonicalHref: "/research/projects",
    navigationType: "container",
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
      targetAvailability: "existing",
      disabled: false,
      disabledReason: null,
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
    canonicalHref: "/quant/projects",
    navigationType: "container",
    paths: ["/quant"],
    featureFlag: null,
    permission: authenticatedNavigationPermission,
    availability: "existing",
    disabled: false,
    disabledReason: null,
    badgeSource: { kind: "none" },
    emptyAction: {
      label: "创建量化项目",
      target: "/quant/projects/new",
      kind: "navigate",
      targetAvailability: "existing",
      disabled: false,
      disabledReason: null,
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
    canonicalHref: "/portfolio/accounts",
    navigationType: "container",
    paths: ["/portfolio"],
    featureFlag: null,
    permission: authenticatedNavigationPermission,
    availability: "existing",
    disabled: false,
    disabledReason: null,
    badgeSource: { kind: "none" },
    emptyAction: {
      label: "查看标准数据",
      target: "/data/assets",
      kind: "navigate",
      targetAvailability: "existing",
      disabled: false,
      disabledReason: null,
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
    canonicalHref: "/risk/issues",
    navigationType: "container",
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
      target: "/portfolio/accounts",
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
    canonicalHref: "/decisions/proposals",
    navigationType: "container",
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
      target: "/risk/issues",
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
    canonicalHref: "/reviews/decisions",
    navigationType: "container",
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
      targetAvailability: "existing",
      disabled: false,
      disabledReason: null,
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
    canonicalHref: "/tasks/attention",
    navigationType: "container",
    paths: ["/tasks"],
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
    canonicalHref: "/settings/onboarding",
    navigationType: "container",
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
      targetAvailability: "existing",
      disabled: false,
      disabledReason: null,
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
      disabledReason: "AI 上下文选择器尚未开放，请先从当前页面进入受控助手。",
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

const primaryNavigationPresentation = {
  home: { icon: Home, paths: ["/home"], tabs: [] },
  market: { icon: ChartCandlestick, paths: ["/market"], tabs: Object.values(marketWorkspaces) },
  data: { icon: Database, paths: ["/data"], tabs: workflowDefinitions.data.workspaces },
  research: {
    icon: Search,
    paths: ["/research"],
    tabs: foundationModuleDefinitions.research.workspaces,
  },
  quant: {
    icon: FlaskConical,
    paths: ["/quant"],
    tabs: foundationModuleDefinitions.quant.workspaces,
  },
  portfolio: {
    icon: BriefcaseBusiness,
    paths: ["/portfolio"],
    tabs: foundationModuleDefinitions.portfolio.workspaces,
  },
  risk: { icon: ShieldCheck, paths: ["/risk"], tabs: foundationModuleDefinitions.risk.workspaces },
  decisions: { icon: ClipboardCheck, paths: ["/decisions"], tabs: foundationModuleDefinitions.decisions.workspaces },
  reviews: { icon: BookOpenCheck, paths: ["/reviews"], tabs: foundationModuleDefinitions.reviews.workspaces },
  tasks: { icon: ListTodo, paths: ["/tasks"], tabs: foundationModuleDefinitions.tasks.workspaces },
  settings: { icon: Settings, paths: ["/settings"], tabs: foundationModuleDefinitions.settings.workspaces },
} as const satisfies Record<
  MainNavigationKey,
  { icon: LucideIcon; paths: readonly string[]; tabs: readonly NavTabItem[] }
>;

/** 最终 registry 是一级入口身份、顺序、类型、可用性与 canonical href 的唯一来源。 */
export const primaryNavItems: readonly PrimaryNavItem[] = mainNavigationRegistry.map((item) => {
  const presentation = primaryNavigationPresentation[item.key];

  return {
    key: item.key,
    href:
      item.disabled || item.navigationType === "container"
        ? undefined
        : item.canonicalHref,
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
  { href: "/risk/exposures", label: "风险检查", icon: ShieldCheck },
  { href: "/reviews/decisions", label: "决策复盘", icon: BookOpenCheck },
] as const satisfies readonly DailyActionItem[];

type ConfiguredDailyActionItem = (typeof dailyActionItems)[number];
type DailyActionHref = ConfiguredDailyActionItem["href"];
export type PrimaryNavKey = MainNavigationKey;

const defaultActionOrder: readonly DailyActionHref[] = [
  "/risk/exposures", "/data/assets", "/reviews/decisions",
];

const dailyActionOrder: Record<PrimaryNavKey, readonly DailyActionHref[]> = {
  home: defaultActionOrder,
  market: ["/data/assets", "/risk/exposures", "/reviews/decisions"],
  data: ["/data/assets", "/risk/exposures", "/reviews/decisions"],
  research: ["/data/assets", "/risk/exposures", "/reviews/decisions"],
  quant: ["/data/assets", "/risk/exposures", "/reviews/decisions"],
  portfolio: ["/risk/exposures", "/data/assets", "/reviews/decisions"],
  risk: ["/risk/exposures", "/data/assets", "/reviews/decisions"],
  decisions: ["/risk/exposures", "/reviews/decisions", "/data/assets"],
  reviews: ["/reviews/decisions", "/risk/exposures", "/data/assets"],
  tasks: defaultActionOrder,
  settings: ["/data/assets", "/risk/exposures", "/reviews/decisions"],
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
  if (pathname === "/market/validation") return { title: "行情分析", defaultDetail: "行情研究验证", tabs: {} };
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

export function getSubItemHref(item: PrimaryNavItem, subItem: NavTabItem) {
  return subItem.href ?? `${item.paths[0]}/${subItem.value}`;
}

export function getActiveTabFromPath(item: PrimaryNavItem, pathname: string) {
  const explicit = item.tabs.find((tab) => tab.href && isNavItemActive(pathname, [tab.href]));
  if (explicit) return explicit.value;
  const basePath = item.paths[0];
  if (pathname === basePath || !pathname.startsWith(`${basePath}/`)) return null;
  return pathname.slice(basePath.length + 1).split("/")[0] ?? null;
}
