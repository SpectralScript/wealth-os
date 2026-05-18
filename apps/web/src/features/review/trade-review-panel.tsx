import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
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
        <div className="flex flex-col gap-4 rounded-md border border-border bg-muted/20 p-4">
          <div className="grid gap-4 lg:grid-cols-2">
            <div className="grid gap-2">
              <Label>选择成交</Label>
              <Select
                onValueChange={(value) => onTradeFormChange({ tradeId: value })}
                value={tradeForm.tradeId}
              >
                <SelectTrigger aria-label="选择成交">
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
            </div>
            <div className="grid gap-2">
              <Label>结果归类</Label>
              <Select
                onValueChange={(value) => onTradeFormChange({ outcome: value })}
                value={tradeForm.outcome}
              >
                <SelectTrigger aria-label="结果归类">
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
            </div>
            <div className="grid gap-2 lg:col-span-2">
              <Label htmlFor="trade-thesis">交易逻辑</Label>
              <Textarea
                id="trade-thesis"
                onChange={(event) => onTradeFormChange({ thesis: event.target.value })}
                value={tradeForm.thesis}
              />
            </div>
            <div className="grid gap-2 lg:col-span-2">
              <Label htmlFor="trade-execution-notes">执行偏差</Label>
              <Textarea
                id="trade-execution-notes"
                onChange={(event) => onTradeFormChange({ executionNotes: event.target.value })}
                value={tradeForm.executionNotes}
              />
            </div>
            <div className="grid gap-2 lg:col-span-2">
              <Label htmlFor="trade-lessons">归因结论</Label>
              <Input
                id="trade-lessons"
                onChange={(event) => onTradeFormChange({ lessons: event.target.value })}
                placeholder="用逗号或换行分隔"
                value={tradeForm.lessons}
              />
            </div>
          </div>
          <Button className="self-start" disabled={!tradeForm.tradeId.trim()} onClick={onSaveTradeReview} type="button">
            保存交易复盘
          </Button>
        </div>
      </ReviewSection>

      <ReviewSection title="最近交易复盘">
        {tradeReviews.length === 0 && isReady ? (
          <p className="text-sm text-muted-foreground">暂无交易复盘。</p>
        ) : (
          <div className="grid gap-3">
            {tradeReviews.map((review) => (
              <article className="rounded-md border border-border bg-surface p-4" key={review.id}>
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
              </article>
            ))}
          </div>
        )}
      </ReviewSection>

      <ReviewSection
        description="按错误类型、严重程度和发生日期沉淀可追踪的问题证据。"
        title="错误沉淀"
      >
        {mistakeReviews.length === 0 && isReady ? (
          <p className="text-sm text-muted-foreground">暂无错误沉淀。</p>
        ) : (
          <div className="grid gap-3">
            {mistakeReviews.map((review) => (
              <article className="rounded-md border border-border bg-muted/20 p-3" key={review.id}>
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <p className="text-sm font-semibold text-foreground">{review.mistake_type}</p>
                  <StatusPill tone={review.severity === "high" ? "failed" : "degraded"}>
                    {review.severity}
                  </StatusPill>
                </div>
                <p className="mt-2 text-sm leading-6 text-muted-foreground">{review.description}</p>
                <p className="mt-2 text-xs text-muted-foreground">{review.occurred_on}</p>
              </article>
            ))}
          </div>
        )}
      </ReviewSection>
    </>
  );
}
