import Link from "next/link";

import { Button } from "@/components/ui/button";
import { EmptyActionGroup, EmptyState } from "@/components/ui/feedback-state";
import { StatusPill } from "@/components/ui/status-pill";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import type {
  MarketCalendarRead,
  MarketRead,
  MarketRuleRead,
  MarketSessionRead,
} from "@/types/market";

import { formatMarketRuleName, formatMarketRuleValue } from "../market/market-format";
import { ResearchMetric, ResearchSection } from "./research-workspace-frame";

type ResearchMarketPanelProps = {
  markets: MarketRead[];
  selectedMarket: MarketRead | null;
  sessions: MarketSessionRead[];
  calendarRows: MarketCalendarRead[];
  rules: MarketRuleRead[];
};

export function ResearchMarketPanel({
  markets,
  selectedMarket,
  sessions,
  calendarRows,
  rules,
}: ResearchMarketPanelProps) {
  return (
    <>
      <ResearchSection title="指标摘要">
        <div className="grid gap-3 md:grid-cols-3 xl:grid-cols-5">
          <ResearchMetric label="市场" value={markets.length} />
          <ResearchMetric label="交易所" value={selectedMarket?.exchanges.length ?? 0} />
          <ResearchMetric label="交易时段" value={sessions.length} />
          <ResearchMetric label="日历记录" value={calendarRows.length} />
          <ResearchMetric label="生效规则" value={rules.length} />
        </div>
      </ResearchSection>

      <ResearchSection
        description="统一呈现市场、交易所、币种和时区，作为研究、回测和交易的基础参照。"
        title="市场配置"
      >
        {markets.length > 0 ? (
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>市场</TableHead>
                <TableHead>币种</TableHead>
                <TableHead>时区</TableHead>
                <TableHead>交易所</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {markets.map((market) => (
                <TableRow key={market.id}>
                  <TableCell>
                    <div className="font-medium text-foreground">{market.name}</div>
                    <div className="mt-1 text-xs text-muted-foreground">{market.code}</div>
                  </TableCell>
                  <TableCell>{market.currency}</TableCell>
                  <TableCell>{market.timezone}</TableCell>
                  <TableCell>
                    {market.exchanges.map((exchange) => `${exchange.code} · ${exchange.name}`).join("、")}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        ) : (
          <EmptyState title="尚未配置市场"
            action={
              <EmptyActionGroup label="市场配置恢复路径">
                <Button asChild size="sm">
                  <Link href="/data/runs">同步市场基础数据</Link>
                </Button>
                <Button asChild size="sm" variant="outline">
                  <Link href="/data/assets">查看标准数据</Link>
                </Button>
              </EmptyActionGroup>
            }
          >
            尚未配置市场。先同步市场、交易所、币种和时区，否则研究筛选、回测区间和下单日历会缺少共同口径。
          </EmptyState>
        )}
      </ResearchSection>

      <div className="grid gap-6 xl:grid-cols-2">
        <ResearchSection
          description="展示当前市场的交易时段和近期交易日历，用于校验信号日期和回测区间。"
          title="交易日程"
        >
          {sessions.length > 0 || calendarRows.length > 0 ? (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>类型</TableHead>
                  <TableHead>名称</TableHead>
                  <TableHead>时间</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {sessions.map((session) => (
                  <TableRow key={session.id}>
                    <TableCell>交易时段</TableCell>
                    <TableCell>{session.name}</TableCell>
                    <TableCell>
                      {session.start_time}-{session.end_time}
                    </TableCell>
                  </TableRow>
                ))}
                {calendarRows.slice(0, 8).map((calendar) => (
                  <TableRow key={calendar.id}>
                    <TableCell>交易日历</TableCell>
                    <TableCell>{calendar.trade_date}</TableCell>
                    <TableCell>
                      <StatusPill tone={calendar.is_open ? "ok" : "neutral"}>
                        {calendar.is_open ? "开市" : "休市"}
                      </StatusPill>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          ) : (
            <EmptyState title="暂无交易日程"
              action={
                <EmptyActionGroup label="交易日程恢复路径">
                  <Button asChild size="sm">
                    <Link href="/data/runs">同步交易日历</Link>
                  </Button>
                  <Button asChild size="sm" variant="outline">
                    <Link href="/research/instrument-pool">查看标的范围</Link>
                  </Button>
                </EmptyActionGroup>
              }
            >
              暂无交易日程记录。先同步交易时段和交易日历，再检查候选标的是否能按有效交易日生成信号。
            </EmptyState>
          )}
        </ResearchSection>

        <ResearchSection
          description="规则版本按研究日期读取，避免策略和回测使用不一致的市场约束。"
          title="规则版本"
        >
          {rules.length > 0 ? (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>规则</TableHead>
                  <TableHead>范围</TableHead>
                  <TableHead>内容</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {rules.map((rule) => (
                  <TableRow key={rule.id}>
                    <TableCell>
                      <div className="font-medium text-foreground">{formatMarketRuleName(rule.rule_code)}</div>
                      <div className="mt-1 text-xs text-muted-foreground">
                        {rule.exchange?.code ?? "市场通用"}
                      </div>
                    </TableCell>
                    <TableCell>
                      {rule.effective_from}
                      {rule.effective_to ? ` 至 ${rule.effective_to}` : " 起"}
                    </TableCell>
                    <TableCell>{formatMarketRuleValue(rule.rules)}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          ) : (
            <EmptyState title="暂无生效市场规则"
              action={
                <EmptyActionGroup label="市场规则恢复路径">
                  <Button asChild size="sm">
                    <Link href="/data/runs">同步规则数据</Link>
                  </Button>
                  <Button asChild size="sm" variant="outline">
                    <Link href="/research/strategy-validation">查看策略验证</Link>
                  </Button>
                </EmptyActionGroup>
              }
            >
              暂无生效市场规则。先补齐涨跌停、交易单位和价格步长等规则，再回到策略验证确认回测口径。
            </EmptyState>
          )}
        </ResearchSection>
      </div>
    </>
  );
}
