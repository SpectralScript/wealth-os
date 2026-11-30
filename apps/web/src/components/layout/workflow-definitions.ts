import { dataLayerLabels } from "@/features/data-platform/data-layer-labels";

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
    title: "组合与风险",
    description:
      "涵盖账户、持仓、目标建议与风险；不连接券商，也不提交或撤销订单。",
    defaultWorkspace: "overview",
    workspaces: [
      {
        value: "overview",
        label: "组合概览",
        description: "查看账户、调整建议、外部事实和风险的汇总状态。",
      },
      {
        value: "positions",
        label: "账户与持仓",
        description: "核对账户资金、可用持仓和暴露结构。",
      },
      {
        value: "rebalance",
        label: "目标与再平衡",
        description: "维护投资政策、风险预算和目标版本，生成并审查再平衡建议。",
      },
      {
        value: "risk",
        label: "风控与安全",
        description: "查看交易前检查、数据阻断和交易安全门状态。",
      },
    ],
  },
  decisions: {
    title: "投资决策",
    description:
      "将调整建议、证据、本人判断和已发生的外部事实分开呈现；不连接券商，也不自动执行。",
    defaultWorkspace: "records",
    workspaces: [
      {
        value: "records",
        label: "外部事实",
        description: "核对已发生交易的来源、状态和审计时间线，并进入复盘。",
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
      `管理固定外部来源与四层数据资产。${dataLayerLabels.source_replica}和${dataLayerLabels.standard}按固定自然分区保存为不可变 Parquet，并通过快照、质量和血缘提供可复现输入。`,
    defaultWorkspace: "assets",
    workspaces: [
      {
        value: "sources",
        label: "数据源",
        description: "查看数据提供方、配置状态和可用接口。",
        href: "/data/sources",
      },
      {
        value: "assets",
        label: "标准数据",
        description: `查找${dataLayerLabels.standard}，并查看来源绑定、主键、分区存储、按需生成和查询接入。`,
        href: "/data/assets",
      },
    ],
  },
  settings: {
    title: "设置",
    description:
      "集中配置账户安全、连接管理、组合账户和系统运行；不接收券商凭证或真实交易准入。",
    defaultWorkspace: "overview",
    workspaces: [
      {
        value: "overview",
        label: "设置概览",
        description: "查看账户安全、连接入口、组合账户和系统运行状态。",
      },
      {
        value: "account-security",
        label: "账户安全",
        description: "核对用户身份、角色权限和登录会话。",
      },
      {
        value: "trading-access",
        label: "组合账户",
        description: "管理 WealthOS 内部账本账户；不配置券商连接、凭证或交易准入。",
      },
      {
        value: "connections",
        label: "连接管理",
        description: "统一进入数据、知识与工具连接，并明确授权、健康和事实边界。",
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
