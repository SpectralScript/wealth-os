import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import type { DailyReviewRead } from "@/types/review";

import { ReviewSection } from "./review-workspace-frame";

export type DailyReviewForm = {
  marketSummary: string;
  disciplineScore: string;
  moodScore: string;
  keyDecisions: string;
  actionItems: string;
};

type DailyReviewPanelProps = {
  dailyReviews: DailyReviewRead[];
  form: DailyReviewForm;
  isReady: boolean;
  canSave: boolean;
  onFormChange: (patch: Partial<DailyReviewForm>) => void;
  onSaveDailyReview: () => void;
};

export function DailyReviewPanel({
  dailyReviews,
  form,
  isReady,
  canSave,
  onFormChange,
  onSaveDailyReview,
}: DailyReviewPanelProps) {
  return (
    <>
      <ReviewSection
        description="记录当天市场环境、关键判断、执行纪律、情绪状态和后续改进动作。"
        title="每日复盘记录"
      >
        <div className="flex flex-col gap-4 rounded-md border border-border bg-muted/20 p-4">
          <div className="grid gap-4 sm:grid-cols-2">
            <div className="grid gap-2 sm:col-span-2">
              <Label htmlFor="daily-market-summary">市场摘要</Label>
              <Textarea
                id="daily-market-summary"
                onChange={(event) => onFormChange({ marketSummary: event.target.value })}
                value={form.marketSummary}
              />
            </div>
            <div className="grid gap-2">
              <Label htmlFor="daily-discipline-score">纪律评分</Label>
              <Input
                id="daily-discipline-score"
                max={5}
                min={1}
                onChange={(event) => onFormChange({ disciplineScore: event.target.value })}
                type="number"
                value={form.disciplineScore}
              />
            </div>
            <div className="grid gap-2">
              <Label htmlFor="daily-mood-score">情绪评分</Label>
              <Input
                id="daily-mood-score"
                max={5}
                min={1}
                onChange={(event) => onFormChange({ moodScore: event.target.value })}
                type="number"
                value={form.moodScore}
              />
            </div>
            <div className="grid gap-2">
              <Label htmlFor="daily-key-decisions">关键决策</Label>
              <Input
                id="daily-key-decisions"
                onChange={(event) => onFormChange({ keyDecisions: event.target.value })}
                placeholder="用逗号或换行分隔"
                value={form.keyDecisions}
              />
            </div>
            <div className="grid gap-2">
              <Label htmlFor="daily-action-items">改进动作</Label>
              <Input
                id="daily-action-items"
                onChange={(event) => onFormChange({ actionItems: event.target.value })}
                placeholder="用逗号或换行分隔"
                value={form.actionItems}
              />
            </div>
          </div>
          <Button className="self-start" disabled={!canSave} onClick={onSaveDailyReview} type="button">
            保存复盘记录
          </Button>
        </div>
      </ReviewSection>

      <ReviewSection title="历史复盘">
        {dailyReviews.length === 0 && isReady ? (
          <p className="text-sm text-muted-foreground">暂无每日复盘记录。</p>
        ) : (
          <div className="grid gap-3">
            {dailyReviews.map((review) => (
              <article className="rounded-md border border-border bg-surface p-4" key={review.id}>
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <h4 className="text-sm font-semibold text-foreground">{review.review_date}</h4>
                  <span className="text-xs text-muted-foreground">
                    纪律 {review.discipline_score ?? "-"} / 情绪 {review.mood_score ?? "-"}
                  </span>
                </div>
                <p className="mt-2 text-sm leading-6 text-muted-foreground">
                  {review.market_summary || "未填写摘要。"}
                </p>
                {review.action_items.length > 0 ? (
                  <p className="mt-2 text-xs text-muted-foreground">
                    改进动作：{review.action_items.join("、")}
                  </p>
                ) : null}
              </article>
            ))}
          </div>
        )}
      </ReviewSection>
    </>
  );
}
