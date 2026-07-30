export type WorkflowWorkspaceDefinition = {
  value: string;
  label: string;
  description: string;
  aliases?: readonly string[];
  href?: string;
};

export const workflowDefinitions = {
  research: {
    title: "研究",
    description:
      "涵盖市场规则、数据证据、标的、事件、信号与策略验证；研究结论保留来源和时间信息。",
    defaultWorkspace: "overview",
    workspaces: [
      {
        value: "overview",
        label: "研究概览",
        description: "查看研究覆盖、待处理线索和验证进度。",
      },
      {
        value: "market-rules",
        label: "市场规则",
        description: "核对交易日历、交易时段和规则版本。",
      },
      {
        value: "data-context",
        label: "数据证据",
        description: "查看宏观、资金流、来源修订和质量问题。",
      },
      {
        value: "instrument-pool",
        label: "标的管理",
        description: "维护标的画像、研究范围和观察清单。",
      },
      {
        value: "event-radar",
        label: "事件监测",
        description: "筛选新闻公告，核对事件重要性和影响范围。",
      },
      {
        value: "signal-desk",
        label: "信号管理",
        description: "复核策略信号、证据、失效条件和处理状态。",
      },
      {
        value: "strategy-validation",
        label: "策略验证",
        description: "管理策略版本、研究运行、回测复核和晋级状态。",
      },
    ],
  },
  trading: {
    title: "交易",
    description:
      "涵盖账户、目标、计划、执行、成交与风控；计划状态与执行状态分开管理。",
    defaultWorkspace: "overview",
    workspaces: [
      {
        value: "overview",
        label: "交易概览",
        description: "查看账户、计划、执行、成交和风险的汇总状态。",
      },
      {
        value: "positions",
        label: "账户与持仓",
        description: "核对账户资金、可用持仓和暴露结构。",
        aliases: ["portfolio"],
      },
      {
        value: "rebalance",
        label: "目标与再平衡",
        description: "维护投资政策、风险预算和目标版本，生成并审查再平衡建议。",
      },
      {
        value: "plans",
        label: "交易计划",
        description: "记录交易意图，完成交易前检查和人工确认；不展示提交后的执行状态。",
        aliases: ["orders"],
      },
      {
        value: "execution",
        label: "订单执行",
        description: "跟踪已提交订单、执行连接、撤单和成交处理。",
      },
      {
        value: "records",
        label: "成交记录",
        description: "查询成交明细、订单事件和复盘入口。",
      },
      {
        value: "risk",
        label: "风控与安全",
        description: "查看交易前检查、数据阻断和交易安全门状态。",
      },
    ],
  },
  reviews: {
    title: "复盘",
    description:
      "涵盖每日记录、交易复盘和绩效分析；结果、偏差与改进动作按证据留存。",
    defaultWorkspace: "overview",
    workspaces: [
      {
        value: "overview",
        label: "复盘总览",
        description: "查看复盘覆盖、绩效摘要和待完成事项。",
      },
      {
        value: "journal",
        label: "每日复盘",
        description: "记录当日市场判断、执行纪律和改进动作。",
      },
      {
        value: "trades",
        label: "交易复盘",
        description: "核对计划、成交和执行偏差，记录错误与可复用经验。",
      },
      {
        value: "performance",
        label: "绩效分析",
        description: "分析收益、风险、费用、基准和周期归因。",
      },
    ],
  },
  data: {
    title: "数据",
    description:
      "以数据资产组织契约、来源、自动化、运行、质量、Snapshot、Release 与受控访问。",
    defaultWorkspace: "assets",
    workspaces: [
      {
        value: "assets",
        label: "数据资产",
        description: "查看资产目录、契约、物化定义与目录健康。",
        href: "/data/assets",
      },
      {
        value: "sources",
        label: "数据来源",
        description: "管理 Connector、Source、Stream、凭证引用与健康状态。",
        href: "/data/sources",
      },
      {
        value: "automations",
        label: "自动化",
        description: "管理立即、定时、周期和事件触发的 AutomationPolicy。",
        href: "/data/automations",
      },
      {
        value: "runs",
        label: "运行",
        description: "跟踪 Run、Task、Attempt、分区、重试和执行证据。",
        href: "/data/runs",
      },
      {
        value: "quality",
        label: "数据质量",
        description: "查看质量检查、问题、处置与适用性证据。",
        href: "/data/quality",
      },
      {
        value: "snapshots",
        label: "版本发布",
        description: "管理不可变 Snapshot、Release 与发布代次。",
        href: "/data/snapshots",
      },
      {
        value: "access",
        label: "查询与接入",
        description: "通过统一查询、导出、Receipt 与 Lineage 访问数据。",
        href: "/data/access",
      },
    ],
  },
  settings: {
    title: "设置",
    description:
      "集中配置账户安全、交易接入和系统运行；高影响变更保留状态与审计记录。",
    defaultWorkspace: "overview",
    workspaces: [
      {
        value: "overview",
        label: "设置概览",
        description: "查看账户安全、交易接入和系统运行状态。",
      },
      {
        value: "account-security",
        label: "账户安全",
        description: "核对用户身份、角色权限和登录会话。",
        aliases: ["identity", "sessions"],
      },
      {
        value: "trading-access",
        label: "交易接入",
        description: "管理账本账户、交易连接、凭证和交易准入。",
        aliases: ["accounts", "brokers"],
      },
      {
        value: "system",
        label: "系统运行",
        description: "查看服务、数据存储、备份和告警状态。",
      },
    ],
  },
} as const;

export type WorkflowKey = keyof typeof workflowDefinitions;

export function getWorkflowWorkspaceDefinition(
  workflowKey: WorkflowKey,
  workspaceValue: string,
): WorkflowWorkspaceDefinition {
  const workflow = workflowDefinitions[workflowKey];
  const workspaces: readonly WorkflowWorkspaceDefinition[] = workflow.workspaces;

  return (
    workspaces.find(
      (workspace) =>
        workspace.value === workspaceValue || workspace.aliases?.includes(workspaceValue),
    ) ?? workspaces[0]
  );
}

export function getWorkflowTabLabels(workflowKey: WorkflowKey) {
  const labels: Record<string, string> = {};
  const workspaces: readonly WorkflowWorkspaceDefinition[] =
    workflowDefinitions[workflowKey].workspaces;

  workspaces.forEach((workspace) => {
    labels[workspace.value] = workspace.label;
    workspace.aliases?.forEach((alias) => {
      labels[alias] = workspace.label;
    });
  });

  return labels;
}
