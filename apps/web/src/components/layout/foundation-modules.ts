export type FoundationModuleKey =
  | "research"
  | "quant"
  | "portfolio"
  | "risk"
  | "decisions"
  | "reviews"
  | "tasks"
  | "settings";

export type FoundationWorkspace = {
  description: string;
  href: string;
  label: string;
  value: string;
};

export type FoundationModuleDefinition = {
  boundary: string;
  description: string;
  key: FoundationModuleKey;
  title: string;
  workspaces: readonly FoundationWorkspace[];
};

export const foundationModuleDefinitions: Record<FoundationModuleKey, FoundationModuleDefinition> = {
  research: {
    boundary: "研究引用数据、量化结果和材料来源，但不复制其事实，也不能直接修改组合。",
    description: "围绕投资对象组织材料、正反证据、假设、事件和人工结论。",
    key: "research",
    title: "投资研究",
    workspaces: [
      { value: "projects", label: "研究项目", href: "/research/projects", description: "围绕关注对象记录研究问题，关联材料和量化结果。" },
      { value: "daily", label: "日常研究", href: "/research/daily", description: "核对市场路由、机会证据及历次处置。" },
      { value: "training", label: "研究训练", href: "/research/training", description: "查看训练路线、历史盲测和复盘案例。" },
      { value: "materials", label: "材料", href: "/research/materials", description: "保存来源定位、可得时间和引用关系。" },
      { value: "evidence", label: "证据", href: "/research/evidence", description: "记录支持与反对证据，区分事实、推论和观点。" },
      { value: "hypotheses", label: "假设", href: "/research/hypotheses", description: "记录期限、证伪条件和版本。" },
      { value: "events", label: "事件", href: "/research/events", description: "整理公告、财报、政策和监管事件。" },
      { value: "watchlists", label: "观察清单", href: "/research/watchlists", description: "维护研究范围与后续关注对象。" },
      { value: "instruments", label: "证券对象", href: "/research/instruments", description: "从研究上下文进入证券身份与历史。" },
    ],
  },
  quant: {
    boundary: "量化结果只能成为研究或决策材料；采用、暂停和回滚均由用户明确确认。",
    description: "管理量化项目、实验、回测、模型评估、比较与可复现制品。",
    key: "quant",
    title: "量化分析",
    workspaces: [
      { value: "projects", label: "量化项目", href: "/quant/projects", description: "组织研究目标、数据版本与候选方案。" },
      { value: "factors", label: "因子目录", href: "/quant/factors", description: "查看公开因子定义、计算参数和数据依赖。" },
      { value: "strategy-boards", label: "策略看板", href: "/quant/strategy-boards", description: "按子策略跟踪标的、核对指标并发起研究。" },
      { value: "routing", label: "策略路由", href: "/quant/routing", description: "核对市场状态、策略证据及现金观察原因。" },
      { value: "strategies", label: "策略目录", href: "/quant/strategies", description: "登记和管理受控策略版本。" },
      { value: "experiments", label: "实验与回测", href: "/quant/experiments", description: "运行、比较和恢复可复现实验。" },
      { value: "models", label: "模型评估", href: "/quant/models", description: "核对样本外、成本、容量与稳定性。" },
      { value: "artifacts", label: "制品", href: "/quant/artifacts", description: "查看代码、参数、环境和结果 fingerprint。" },
    ],
  },
  portfolio: {
    boundary: "组合只接收已确认的账户与外部事实，不持有券商登录或自动交易能力。",
    description: "管理账户、持仓、现金、目标、估值、绩效和可追溯组合事实。",
    key: "portfolio",
    title: "组合管理",
    workspaces: [
      { value: "accounts", label: "账户", href: "/portfolio/accounts", description: "管理内部账户、币种与期初事实。" },
      { value: "positions", label: "持仓", href: "/portfolio/positions", description: "核对持仓、成本批次、现金和交易事实。" },
      { value: "targets", label: "目标与建议", href: "/portfolio/targets", description: "维护投资政策、目标版本和调整候选。" },
      { value: "performance", label: "估值与绩效", href: "/portfolio/performance", description: "查看估值、基准、费用和确定性归因。" },
    ],
  },
  risk: {
    boundary: "风险规则可以阻断候选，但不能代替用户作出投资决定或自动执行交易。",
    description: "识别、度量和跟踪风险问题、警报、例外、暴露与情景影响。",
    key: "risk",
    title: "风险管理",
    workspaces: [
      { value: "issues", label: "风险事项", href: "/risk/issues", description: "跟踪阻断、影响范围和解除条件。" },
      { value: "alerts", label: "风险警报", href: "/risk/alerts", description: "查看集中度、流动性、回撤与异常变化。" },
      { value: "exposures", label: "暴露与情景", href: "/risk/exposures", description: "核对冻结估值的暴露、技术风险和业务阈值。" },
      { value: "simulations", label: "风控模拟", href: "/risk/simulations", description: "对组合穿透、压力场景与新增风险进行模拟审核。" },
      { value: "exceptions", label: "风险例外", href: "/risk/exceptions", description: "保存理由、范围、期限和人工批准证据。" },
    ],
  },
  decisions: {
    boundary: "系统只提供建议、证据和记录；投资决定始终由用户本人作出。",
    description: "分开呈现调整建议、完整证据、本人判断和已经发生的外部事实。",
    key: "decisions",
    title: "投资决策",
    workspaces: [
      { value: "proposals", label: "调整建议", href: "/decisions/proposals", description: "比较建议、备选方案、成本和影响。" },
      { value: "records", label: "决定记录", href: "/decisions/records", description: "保存接受、拒绝、推迟、撤回和取代。" },
      { value: "external-facts", label: "券商流水", href: "/decisions/external-facts", description: "登记券商 App 已成交的买卖、费用、分红及出入金。" },
      { value: "reconciliation", label: "对账", href: "/decisions/reconciliation", description: "核对外部事实与组合追加记录的差异。" },
    ],
  },
  reviews: {
    boundary: "复盘解释决定与结果，不覆盖原决定、原始事实或历史计算版本。",
    description: "对照决定、实际结果、归因和未知因素，形成可追溯的改进行动。",
    key: "reviews",
    title: "复盘",
    workspaces: [
      { value: "decisions", label: "决定复盘", href: "/reviews/decisions", description: "对照当时证据、本人判断和后续结果。" },
      { value: "periodic", label: "周期复盘", href: "/reviews/periodic", description: "组织日度、月度、季度和年度复盘。" },
      { value: "attribution", label: "结果归因", href: "/reviews/attribution", description: "区分市场、配置、选择、时机、费用和数据问题。" },
      { value: "actions", label: "改进行动", href: "/reviews/actions", description: "保存后续问题、行动、期限和来源关系。" },
    ],
  },
  tasks: {
    boundary: "完成 Task 或 ProgramRun 不等于业务审批、投资决定或模型采用。",
    description: "统一定位人的待办、程序运行、通知和跨模块恢复入口。",
    key: "tasks",
    title: "任务管理",
    workspaces: [
      { value: "attention", label: "运行待办", href: "/tasks/attention", description: "处理本人失败运行和周期异常。" },
      { value: "runs", label: "程序运行", href: "/tasks/runs", description: "查看进度、attempt、finding、artifact 和恢复。" },
      { value: "notifications", label: "周期通知", href: "/tasks/notifications", description: "查看启用计划的异常和原触发记录。" },
      { value: "search", label: "运行检索", href: "/tasks/search", description: "检索本人运行与有权查看的保存结果。" },
    ],
  },
  settings: {
    boundary: "敏感授权必须最小权限、明确范围、可撤销；系统不得接收券商写凭据。",
    description: "集中管理身份安全、偏好、连接、备份、活动、诊断和发布设置。",
    key: "settings",
    title: "设置",
    workspaces: [
      { value: "onboarding", label: "首次设置", href: "/settings/onboarding", description: "按依赖顺序完成基础配置和健康检查。" },
      { value: "security", label: "账户与安全", href: "/settings/security", description: "管理身份、角色、会话和高影响重验证。" },
      { value: "connections", label: "连接", href: "/settings/connections", description: "管理数据、资料和模型服务的最小授权。" },
      { value: "preferences", label: "偏好", href: "/settings/preferences", description: "维护时区、币种、展示与工作节奏。" },
      { value: "backups", label: "备份与恢复", href: "/settings/backups", description: "查看备份、隔离恢复和验证证据。" },
      { value: "activity", label: "活动与审计", href: "/settings/activity", description: "追踪高影响动作、来源和结果。" },
      { value: "system", label: "系统诊断", href: "/settings/system", description: "检查运行健康、依赖和恢复条件。" },
    ],
  },
};

export function getFoundationModuleDefinition(
  key: FoundationModuleKey,
) {
  return foundationModuleDefinitions[key];
}

export function workspaceMetadata(key: FoundationModuleKey) {
  return async ({ params }: { params: Promise<{ workspace: string }> }) => {
    const { workspace } = await params;
    const definition = getFoundationModuleDefinition(key);
    return { title: definition.workspaces.find((item) => item.value === workspace)?.label ?? definition.title };
  };
}
