import { businessNumberLabel } from "@/lib/business-number";

const labels: Record<string, string> = {
  confirmed: "已确认", awaiting: "等待确认", rejected: "已否决", expired: "确认超期",
  filled: "已成交", partial: "部分成交", holding: "持有中", closed: "已清仓", entry_blocked: "入场受阻",
  exit_blocked: "退出受阻", pending: "等待观察", pending_entry: "等待尝试", pending_review: "等待复核",
  missing_entry_data: "缺入场资料", missing_feedback: "缺当时反馈", missing_path: "缺原价路径", missing_rules: "缺制度",
  missing_mark: "缺原价结算", missing_minute: "缺盘口", queue_unverified: "限价排队未核验",
  corporate_action: "权益口径待核对", invalid_risk: "初始风险距离无效", complete: "完整", incomplete: "反馈区间不完整",
  baseline_horizon: "按对照期末", time_exit: "到固定复核日", weak_feedback: "低于冻结门槛", continue: "继续持有",
  quick_gain: "快速上涨", modest_gain: "小幅上涨", flat: "窄幅波动", modest_loss: "小幅下跌", severe_loss: "显著下跌",
};

export const holdingLabel = (code: string) => labels[code] ?? code;


const protectionStates = { H0: "初始反馈", H1: "假设兑现", H2: "正常调整观察", H3: "衰减及风险复核", H4: "持有假设失效" };
const protectionExits = { X1: "生存风险", X2: "优势失效", X3: "趋势结构", X4: "动态利润保护" };

export const protectionStateLabel = (code: keyof typeof protectionStates) =>
  businessNumberLabel("HLD", code.slice(1), protectionStates[code]);

export const protectionExitLabel = (code: keyof typeof protectionExits) =>
  businessNumberLabel("EXIT", code.slice(1), protectionExits[code]);
