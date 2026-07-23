import Link from "next/link";

import { EvidenceList } from "@/components/layout/evidence-list";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { EmptyActionGroup, EmptyState } from "@/components/ui/feedback-state";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { StatusPill } from "@/components/ui/status-pill";
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { formatChinaDateTime } from "@/lib/time";
import { buildDecisionSource } from "@/lib/decision-trace";
import type { TradeRead } from "@/types/order";
import type { MistakeReviewRead, TradeReviewRead } from "@/types/review";

import {
  brokerTypeText,
  formatMoney,
  formatQuantity,
  mistakeSeverityText,
  mistakeSeverityTone,
  mistakeTypeText,
  outcomeText,
  tradeSideText,
  tradeSummaryText,
} from "./review-format";
import { ReviewSection } from "./review-workspace-frame";

export type TradeReviewForm = {
  tradeId: string;
  thesis: string;
  executionNotes: string;
  outcome: string;
  lessons: string;
  mistakeSeverity: string;
  mistakeType: string;
};

type TradeReviewPanelProps = {
  trades: TradeRead[];
  tradeReviews: TradeReviewRead[];
  mistakeReviews: MistakeReviewRead[];
  tradeForm: TradeReviewForm;
  isReady: boolean;
  onTradeFormChange: (patch: Partial<TradeReviewForm>) => void;
  onSaveTradeReview: () => void;
};

export function TradeReviewPanel({
  trades,
  tradeReviews,
  mistakeReviews,
  tradeForm,
  isReady,
  onTradeFormChange,
  onSaveTradeReview,
}: TradeReviewPanelProps) {
  const selectedTrade = trades.find((trade) => trade.id === tradeForm.tradeId);

  return (
    <>
      <ReviewSection
        description="从真实成交进入交易复盘，记录交易逻辑、执行偏差和可复用经验。"
        title="交易复盘"
      >
        {trades.length === 0 && isReady ? (
          <EmptyState title="暂无可复盘成交"
            action={
              <EmptyActionGroup label="可复盘成交恢复路径">
                <Button asChild size="sm">
                  <Link href="/trading/records">查看成交记录</Link>
                </Button>
                <Button asChild size="sm" variant="outline">
                  <Link href="/trading/execution">查看订单执行</Link>
                </Button>
              </EmptyActionGroup>
            }
          >
            当前组合还没有可用于交易复盘的成交记录。先确认订单是否成交，再补充复盘。
          </EmptyState>
        ) : null}
        {selectedTrade ? <SelectedTradeSummary trade={selectedTrade} /> : null}
        <Card className="bg-muted/20 shadow-none">
          <CardContent className="flex flex-col gap-4 p-4">
            <FieldGroup className="grid gap-4 lg:grid-cols-2">
              <Field>
                <FieldLabel htmlFor="trade-review-trade">选择成交</FieldLabel>
                <Select
                  onValueChange={(value) => onTradeFormChange({ tradeId: value })}
                  value={tradeForm.tradeId}
                >
                  <SelectTrigger aria-label="选择成交" id="trade-review-trade">
                    <SelectValue placeholder="选择最近成交" />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectGroup>
                      {trades.map((trade) => (
                        <SelectItem key={trade.id} value={trade.id}>
                          {tradeSummaryText(trade)}
                        </SelectItem>
                      ))}
                    </SelectGroup>
                  </SelectContent>
                </Select>
              </Field>
              <Field>
                <FieldLabel htmlFor="trade-review-outcome">结果归类</FieldLabel>
                <Select
                  onValueChange={(value) => onTradeFormChange({ outcome: value })}
                  value={tradeForm.outcome}
                >
                  <SelectTrigger aria-label="结果归类" id="trade-review-outcome">
                    <SelectValue placeholder="选择结果归类" />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectGroup>
                      <SelectItem value="win">盈利</SelectItem>
                      <SelectItem value="loss">亏损</SelectItem>
                      <SelectItem value="flat">持平</SelectItem>
                      <SelectItem value="process_error">流程错误</SelectItem>
                    </SelectGroup>
                  </SelectContent>
                </Select>
              </Field>
              {tradeForm.outcome === "process_error" ? (
                <>
                  <Field>
                    <FieldLabel htmlFor="trade-review-mistake-type">错误类型</FieldLabel>
                    <Select
                      onValueChange={(value) => onTradeFormChange({ mistakeType: value })}
                      value={tradeForm.mistakeType}
                    >
                      <SelectTrigger aria-label="错误类型" id="trade-review-mistake-type">
                        <SelectValue />
                      </SelectTrigger>
                      <SelectContent>
                        <SelectGroup>
                          <SelectItem value="execution_delay">执行延迟</SelectItem>
                          <SelectItem value="discipline">纪律偏差</SelectItem>
                          <SelectItem value="risk_control">风控遗漏</SelectItem>
                          <SelectItem value="data_quality">数据质量</SelectItem>
                        </SelectGroup>
                      </SelectContent>
                    </Select>
                  </Field>
                  <Field>
                    <FieldLabel htmlFor="trade-review-mistake-severity">严重程度</FieldLabel>
                    <Select
                      onValueChange={(value) => onTradeFormChange({ mistakeSeverity: value })}
                      value={tradeForm.mistakeSeverity}
                    >
                      <SelectTrigger aria-label="严重程度" id="trade-review-mistake-severity">
                        <SelectValue />
                      </SelectTrigger>
                      <SelectContent>
                        <SelectGroup>
                          <SelectItem value="low">低</SelectItem>
                          <SelectItem value="medium">中</SelectItem>
                          <SelectItem value="high">高</SelectItem>
                        </SelectGroup>
                      </SelectContent>
                    </Select>
                  </Field>
                </>
              ) : null}
              <Field className="lg:col-span-2">
                <FieldLabel htmlFor="trade-thesis">交易逻辑</FieldLabel>
                <Textarea
                  id="trade-thesis"
                  onChange={(event) => onTradeFormChange({ thesis: event.target.value })}
                  value={tradeForm.thesis}
                />
              </Field>
              <Field className="lg:col-span-2">
                <FieldLabel htmlFor="trade-execution-notes">执行偏差</FieldLabel>
                <Textarea
                  id="trade-execution-notes"
                  onChange={(event) => onTradeFormChange({ executionNotes: event.target.value })}
                  value={tradeForm.executionNotes}
                />
              </Field>
              <Field className="lg:col-span-2">
                <FieldLabel htmlFor="trade-lessons">归因结论</FieldLabel>
                <Input
                  id="trade-lessons"
                  onChange={(event) => onTradeFormChange({ lessons: event.target.value })}
                  placeholder="用逗号或换行分隔"
                  value={tradeForm.lessons}
                />
              </Field>
            </FieldGroup>
            <Button className="self-start" disabled={!tradeForm.tradeId.trim()} onClick={onSaveTradeReview} type="button">
              保存交易复盘
            </Button>
          </CardContent>
        </Card>
      </ReviewSection>

      <ReviewSection title="最近交易复盘">
        {tradeReviews.length === 0 && isReady ? (
          <EmptyState title="暂无交易复盘"
            action={
              <EmptyActionGroup label="交易复盘恢复路径">
                <Button asChild size="sm">
                  <a href="#trade-review-trade">选择成交复盘</a>
                </Button>
                <Button asChild size="sm" variant="outline">
                  <Link href="/trading/records">查看成交记录</Link>
                </Button>
              </EmptyActionGroup>
            }
          >
            暂无交易复盘。先选择已成交记录，补充交易逻辑、执行偏差和归因结论。
          </EmptyState>
        ) : (
          <div className="grid gap-3">
            {tradeReviews.map((review) => (
              <Card className="bg-surface shadow-none" key={review.id}>
                <CardContent className="p-4">
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <h4 className="text-sm font-semibold text-foreground">
                      {tradeReviewTitle(review, trades)}
                    </h4>
                    <span className="text-xs text-muted-foreground">
                      {review.review_date} / {outcomeText(review.outcome)}
                    </span>
                  </div>
                  <p className="mt-2 text-sm leading-6 text-muted-foreground">
                    {review.execution_notes || review.thesis || "未填写复盘。"}
                  </p>
                  {review.lessons.length > 0 ? (
                    <p className="mt-2 text-xs text-muted-foreground">
                      归因结论：{review.lessons.join("、")}
                    </p>
                  ) : null}
                </CardContent>
              </Card>
            ))}
          </div>
        )}
      </ReviewSection>

      <ReviewSection
        description="按错误类型、严重程度和发生日期沉淀可追踪的问题证据。"
        title="错误沉淀"
      >
        {mistakeReviews.length === 0 && isReady ? (
          <EmptyState title="暂无错误沉淀"
            action={
              <EmptyActionGroup label="错误沉淀恢复路径">
                <Button asChild size="sm">
                  <a href="#trade-review-outcome">标记流程错误</a>
                </Button>
                <Button asChild size="sm" variant="outline">
                  <a href="#trade-review-trade">选择成交复盘</a>
                </Button>
              </EmptyActionGroup>
            }
          >
            暂无错误沉淀。若交易复盘发现流程错误，先标记结果归类并记录错误类型，后续用于周期总结复查。
          </EmptyState>
        ) : (
          <div className="grid gap-3">
            {mistakeReviews.map((review) => (
              <Card className="bg-muted/20 shadow-none" key={review.id}>
                <CardContent className="p-3">
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <p className="text-sm font-semibold text-foreground">
                      {mistakeTypeText(review.mistake_type)}
                    </p>
                    <StatusPill tone={mistakeSeverityTone(review.severity)}>
                      {mistakeSeverityText(review.severity)}
                    </StatusPill>
                  </div>
                  <p className="mt-2 text-sm leading-6 text-muted-foreground">{review.description}</p>
                  <p className="mt-2 text-xs text-muted-foreground">{review.occurred_on}</p>
                </CardContent>
              </Card>
            ))}
          </div>
        )}
      </ReviewSection>
    </>
  );
}

function SelectedTradeSummary({ trade }: { trade: TradeRead }) {
  const source = buildDecisionSource(trade.source_type, trade.source_id);
  const items = [
    { label: "成交金额", value: `${formatMoney(trade.amount)} ${trade.currency}` },
    {
      label: "成本",
      value: `佣金 ${formatMoney(trade.commission)} · 税费 ${formatMoney(trade.tax)} · 滑点 ${formatMoney(trade.slippage)}`,
    },
    {
      label: "净现金",
      value: `${formatMoney(trade.net_cash_effect)} ${trade.currency}`,
    },
    { label: "成交时间", value: formatChinaDateTime(trade.traded_at) },
    { label: "账户", value: trade.account_id },
    {
      label: "研究来源",
      value: source.href ? <Link href={source.href}>{source.label}</Link> : source.label,
    },
    {
      label: "交易计划",
      value: trade.order_plan_id ? (
        <Link href={`/trading/plans#order-plan-${trade.order_plan_id}`}>查看原始计划</Link>
      ) : (
        "计划信息待补齐"
      ),
    },
    {
      label: "执行订单",
      value: <Link href={`/trading/execution#order-${trade.order_id}`}>查看执行记录</Link>,
    },
  ];

  return (
    <Card className="bg-background shadow-none">
      <CardContent className="flex flex-col gap-4 p-4">
        <div className="flex flex-col gap-3 lg:flex-row lg:items-start lg:justify-between">
          <div className="min-w-0">
            <h4 className="text-sm font-semibold text-foreground">已选成交事实</h4>
            <p className="mt-2 break-words text-sm text-muted-foreground">
              {trade.market} {trade.symbol} / {tradeSideText(trade.side)}
            </p>
            <p className="mt-1 text-sm font-medium text-foreground">
              {formatQuantity(trade.quantity)} 股 @ {formatMoney(trade.price)} {trade.currency}
            </p>
          </div>
          <StatusPill tone="neutral">{brokerTypeText(trade.broker_type)}</StatusPill>
        </div>
        <EvidenceList
          className="border-0 bg-transparent p-0"
          emptyTitle="暂无成交证据"
          gridClassName="gap-3 sm:grid-cols-2 xl:grid-cols-4"
          itemClassName="border-0 bg-muted/20 p-3"
          items={items}
        />
      </CardContent>
    </Card>
  );
}

function tradeReviewTitle(review: TradeReviewRead, trades: TradeRead[]) {
  const trade = trades.find((item) => item.id === review.trade_id);
  return trade ? tradeSummaryText(trade) : review.trade_id;
}
