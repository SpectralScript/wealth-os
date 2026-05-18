import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/feedback-state";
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
import type { TradeRead } from "@/types/order";
import type { MistakeReviewRead, TradeReviewRead } from "@/types/review";

import { outcomeText } from "./review-format";
import { ReviewSection } from "./review-workspace-frame";

export type TradeReviewForm = {
  tradeId: string;
  thesis: string;
  executionNotes: string;
  outcome: string;
  lessons: string;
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
  return (
    <>
      <ReviewSection
        description="从真实成交进入交易归因，记录交易逻辑、执行偏差和可复用经验。"
        title="交易复盘"
      >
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
                          {trade.market} {trade.symbol} / {trade.side} / {trade.quantity} @ {trade.price}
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
          <EmptyState>暂无交易复盘。</EmptyState>
        ) : (
          <div className="grid gap-3">
            {tradeReviews.map((review) => (
              <Card className="bg-surface shadow-none" key={review.id}>
                <CardContent className="p-4">
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <h4 className="text-sm font-semibold text-foreground">{review.trade_id}</h4>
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
          <EmptyState>暂无错误沉淀。</EmptyState>
        ) : (
          <div className="grid gap-3">
            {mistakeReviews.map((review) => (
              <Card className="bg-muted/20 shadow-none" key={review.id}>
                <CardContent className="p-3">
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <p className="text-sm font-semibold text-foreground">{review.mistake_type}</p>
                    <StatusPill tone={review.severity === "high" ? "failed" : "degraded"}>
                      {review.severity}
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
