import { InlineGroup } from "@/components/layout/inline-group";
import { ContentLayout } from "@/components/ui/content-layout";
import Link from "next/link";

import { InputField } from "@/components/ui/input-field";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { EmptyActionGroup, EmptyState } from "@/components/ui/feedback-state";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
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
        <Card variant="inset">
          <CardContent layout="stack">
            <FieldGroup layout="pair">
              <Field className="sm:col-span-2">
                <FieldLabel htmlFor="daily-market-summary">市场摘要</FieldLabel>
                <Textarea
                  id="daily-market-summary"
                  onChange={(event) => onFormChange({ marketSummary: event.target.value })}
                  value={form.marketSummary}
                />
              </Field>
              <InputField label="纪律评分"
                id="daily-discipline-score"
                max={5}
                min={1}
                onChange={(event) => onFormChange({ disciplineScore: event.target.value })}
                type="number"
                value={form.disciplineScore}
              />
              <InputField label="情绪评分"
                id="daily-mood-score"
                max={5}
                min={1}
                onChange={(event) => onFormChange({ moodScore: event.target.value })}
                type="number"
                value={form.moodScore}
              />
              <InputField label="关键决策"
                id="daily-key-decisions"
                onChange={(event) => onFormChange({ keyDecisions: event.target.value })}
                placeholder="用逗号或换行分隔"
                value={form.keyDecisions}
              />
              <InputField label="改进动作"
                id="daily-action-items"
                onChange={(event) => onFormChange({ actionItems: event.target.value })}
                placeholder="用逗号或换行分隔"
                value={form.actionItems}
              />
            </FieldGroup>
            <Button className="self-start" disabled={!canSave} onClick={onSaveDailyReview} type="button">
              保存复盘记录
            </Button>
          </CardContent>
        </Card>
      </ReviewSection>

      <ReviewSection title="历史复盘">
        {dailyReviews.length === 0 && isReady ? (
          <EmptyState title="暂无每日复盘记录"
            action={
              <EmptyActionGroup label="每日复盘恢复路径">
                <Button asChild size="sm">
                  <a href="#daily-market-summary">填写每日复盘</a>
                </Button>
                <Button asChild size="sm" variant="outline">
                  <Link href="/reviews/decisions">复盘成交记录</Link>
                </Button>
              </EmptyActionGroup>
            }
          >
            暂无每日复盘记录。先补充当天市场、执行纪律和改进动作，再到交易复盘核对偏差来源。
          </EmptyState>
        ) : (
          <ContentLayout layout="grid" spacing="compact">
            {dailyReviews.map((review) => (
              <Card variant="flat" key={review.id}>
                <CardContent>
                  <InlineGroup justify="between" spacing="default">
                    <h4 className="text-sm font-semibold text-foreground">{review.review_date}</h4>
                    <span className="text-xs text-muted-foreground">
                      纪律 {review.discipline_score ?? "-"} / 情绪 {review.mood_score ?? "-"}
                    </span>
                  </InlineGroup>
                  <p className="mt-2 text-sm leading-6 text-muted-foreground">
                    {review.market_summary || "未填写摘要。"}
                  </p>
                  {review.action_items.length > 0 ? (
                    <p className="mt-2 text-xs text-muted-foreground">
                      改进动作：{review.action_items.join("、")}
                    </p>
                  ) : null}
                </CardContent>
              </Card>
            ))}
          </ContentLayout>
        )}
      </ReviewSection>
    </>
  );
}
