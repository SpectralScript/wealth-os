"use client";

import { FormEvent, useState } from "react";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { DatePicker } from "@/components/ui/date-picker";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import {
  Field,
  FieldDescription,
  FieldGroup,
  FieldLabel,
} from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { StatusPill } from "@/components/ui/status-pill";
import { Textarea } from "@/components/ui/textarea";
import type {
  FactorModelReleaseCreate,
  FactorModelReleaseRead,
  ResearchRunRead,
} from "@/types/research";

import {
  researchQualityStatusText,
  researchQualityStatusTone,
} from "./research-strategy-model";

type ReviewTarget = ResearchRunRead["review_status"] | null;

export function ResearchRunReviewControls({
  researchRun,
  isSubmitting,
  onSubmit,
  showQuality = true,
}: {
  researchRun: ResearchRunRead;
  isSubmitting: boolean;
  onSubmit: (
    status: ResearchRunRead["review_status"],
    note?: string,
  ) => Promise<ResearchRunRead>;
  showQuality?: boolean;
}) {
  const [target, setTarget] = useState<ReviewTarget>(null);
  const [note, setNote] = useState("");
  const [error, setError] = useState<string | null>(null);
  const qualityReady =
    researchRun.quality_status === "ready" ||
    researchRun.quality_status === "review";

  function openReview(targetStatus: Exclude<ReviewTarget, null>) {
    setTarget(targetStatus);
    setNote("");
    setError(null);
  }

  async function handleReviewSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    event.stopPropagation();
    if (!target) {
      return;
    }
    const normalizedNote = note.trim();
    if (target !== "approved" && normalizedNote.length < 5) {
      setError("请填写至少 5 个字符的复核说明。");
      return;
    }
    setError(null);
    try {
      await onSubmit(target, normalizedNote || undefined);
      setTarget(null);
      setNote("");
    } catch (caughtError: unknown) {
      setError(
        caughtError instanceof Error
          ? caughtError.message
          : "研究复核提交失败，请刷新后重试。",
      );
    }
  }

  return (
    <>
      {showQuality ? (
        <StatusPill tone={researchQualityStatusTone(researchRun.quality_status)}>
          {researchQualityStatusText(researchRun.quality_status)}
        </StatusPill>
      ) : null}
      {researchRun.review_status === "pending" ? (
        <>
          <Button
            disabled={!qualityReady || isSubmitting}
            size="sm"
            title={
              qualityReady
                ? "批准该研究运行"
                : "请先处理研究质量阻断项，再重新运行研究任务。"
            }
            type="button"
            onClick={() => openReview("approved")}
          >
            批准
          </Button>
          <Button
            disabled={isSubmitting}
            size="sm"
            type="button"
            variant="outline"
            onClick={() => openReview("rejected")}
          >
            驳回
          </Button>
        </>
      ) : (
        <Button
          disabled={isSubmitting}
          size="sm"
          type="button"
          variant="outline"
          onClick={() => openReview("pending")}
        >
          重新打开复核
        </Button>
      )}

      <Dialog
        open={target !== null}
        onOpenChange={(open) => {
          if (!open && !isSubmitting) {
            setTarget(null);
            setError(null);
          }
        }}
      >
        <DialogContent>
          <form className="flex flex-col gap-6" onSubmit={handleReviewSubmit}>
            <DialogHeader>
              <DialogTitle>{researchReviewActionTitle(target)}</DialogTitle>
              <DialogDescription>
                {researchReviewActionDescription(target, researchRun)}
              </DialogDescription>
            </DialogHeader>

            {error ? (
              <Alert variant="destructive">
                <AlertDescription>{error}</AlertDescription>
              </Alert>
            ) : null}

            <FieldGroup>
              <Field>
                <FieldLabel htmlFor="research-run-review-note">
                  复核说明{target === "approved" ? "（可选）" : ""}
                </FieldLabel>
                <Textarea
                  id="research-run-review-note"
                  maxLength={2000}
                  placeholder={researchReviewNotePlaceholder(target)}
                  rows={5}
                  value={note}
                  onChange={(event) => setNote(event.target.value)}
                />
                <FieldDescription>
                  记录关键假设、异常或下一步验证动作，便于以后复盘和审计。
                </FieldDescription>
              </Field>
            </FieldGroup>

            <DialogFooter>
              <Button
                disabled={isSubmitting}
                type="button"
                variant="outline"
                onClick={() => setTarget(null)}
              >
                取消
              </Button>
              <Button disabled={isSubmitting} type="submit">
                {isSubmitting ? "正在提交..." : "确认提交"}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </>
  );
}

export function FactorModelPublishControls({
  researchRun,
  release,
  isSubmitting,
  onSubmit,
}: {
  researchRun: ResearchRunRead;
  release?: FactorModelReleaseRead;
  isSubmitting: boolean;
  onSubmit: (
    payload: FactorModelReleaseCreate,
  ) => Promise<FactorModelReleaseRead>;
}) {
  const artifact = researchRun.artifacts.find(
    (item) => item.kind === "factor_exposures",
  );
  const [open, setOpen] = useState(false);
  const [name, setName] = useState(`${researchRun.name} 因子模型`);
  const [version, setVersion] = useState("v1");
  const [asOf, setAsOf] = useState(() => {
    const artifactAsOf = artifact?.metadata.last_as_of;
    return typeof artifactAsOf === "string"
      ? artifactAsOf
      : researchRun.end_date;
  });
  const [error, setError] = useState<string | null>(null);

  if (!artifact) {
    return null;
  }
  if (release) {
    return (
      <>
        <StatusPill tone="ok">因子模型已发布</StatusPill>
        <StatusPill
          tone={release.factor_risk_status === "ready" ? "ok" : "degraded"}
        >
          {release.factor_risk_status === "ready"
            ? `${release.factor_return_observation_count} 期因子风险就绪`
            : "因子收益历史不足"}
        </StatusPill>
        {release.factor_risk_status === "ready" ? (
          <>
            <StatusPill
              tone={
                release.industry_control_status === "ready"
                  ? "ok"
                  : "degraded"
              }
            >
              {release.industry_control_status === "ready"
                ? "行业控制已启用"
                : "行业控制不足"}
            </StatusPill>
            {Object.entries(release.categorical_control_statuses ?? {})
              .filter(([controlCode]) => controlCode !== "industry")
              .map(([controlCode, status]) => (
                <StatusPill
                  key={controlCode}
                  tone={
                    status === "ready"
                      ? "ok"
                      : status === "not_applicable"
                        ? "neutral"
                        : "degraded"
                  }
                >
                  {categoricalControlLabel(controlCode)} ·{" "}
                  {status === "ready"
                    ? "已启用"
                    : status === "not_applicable"
                      ? "单一类别"
                      : "证据不足"}
                </StatusPill>
              ))}
            <StatusPill
              tone={
                release.specific_risk_status === "ready" ? "ok" : "degraded"
              }
            >
              {release.specific_risk_status === "ready"
                ? "特异风险已估计"
                : "特异风险历史不足"}
            </StatusPill>
          </>
        ) : null}
        <Badge
          title={
            `${release.factor_definitions.map((item) => item.name).join("、")} · ` +
            `${release.universe_size} 个证券 · ${release.exposure_date_count} 个载荷日` +
            (release.regression_weight_scheme
              ? ` · ${release.regression_weight_scheme}`
              : "")
          }
          variant="outline"
        >
          {release.model_code}
        </Badge>
      </>
    );
  }
  if (researchRun.review_status !== "approved") {
    return <StatusPill tone="neutral">批准后可发布因子</StatusPill>;
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    event.stopPropagation();
    const normalizedName = name.trim();
    const normalizedVersion = version.trim();
    if (!normalizedName || !normalizedVersion) {
      setError("请填写模型名称和版本。");
      return;
    }
    setError(null);
    try {
      await onSubmit({
        name: normalizedName,
        version: normalizedVersion,
        as_of: asOf,
      });
      setOpen(false);
    } catch (caughtError: unknown) {
      setError(
        caughtError instanceof Error
          ? caughtError.message
          : "因子模型发布失败，请检查制品后重试。",
      );
    }
  }

  const nameId = `factor-model-name-${researchRun.id}`;
  const versionId = `factor-model-version-${researchRun.id}`;
  const asOfId = `factor-model-as-of-${researchRun.id}`;
  return (
    <>
      <Button
        disabled={isSubmitting}
        size="sm"
        type="button"
        variant="outline"
        onClick={() => {
          setError(null);
          setOpen(true);
        }}
      >
        发布因子模型
      </Button>
      <Dialog
        open={open}
        onOpenChange={(nextOpen) => {
          if (!isSubmitting) {
            setOpen(nextOpen);
            setError(null);
          }
        }}
      >
        <DialogContent>
          <form className="flex flex-col gap-6" onSubmit={handleSubmit}>
            <DialogHeader>
              <DialogTitle>发布正式因子模型</DialogTitle>
              <DialogDescription>
                从已批准研究的不可变制品发布 zscore 横截面载荷。系统会校验永久证券身份、
                历史覆盖、均值和标准差；具备足够下一交易日收益标签时，同时生成收缩因子协方差
                和组合风险贡献。发布后才能进入风险预算。
              </DialogDescription>
            </DialogHeader>
            {error ? (
              <Alert variant="destructive">
                <AlertDescription>{error}</AlertDescription>
              </Alert>
            ) : null}
            <FieldGroup>
              <Field>
                <FieldLabel htmlFor={nameId}>模型名称</FieldLabel>
                <Input
                  id={nameId}
                  maxLength={160}
                  value={name}
                  onChange={(event) => setName(event.target.value)}
                />
              </Field>
              <Field>
                <FieldLabel htmlFor={versionId}>模型版本</FieldLabel>
                <Input
                  id={versionId}
                  maxLength={80}
                  value={version}
                  onChange={(event) => setVersion(event.target.value)}
                />
                <FieldDescription>
                  版本用于人工识别；系统另生成包含日期和哈希的不可变 model_code。
                </FieldDescription>
              </Field>
              <Field>
                <FieldLabel htmlFor={asOfId}>载荷日期</FieldLabel>
                <DatePicker
                  aria-label={`选择 ${researchRun.name} 因子载荷日期`}
                  id={asOfId}
                  value={asOf}
                  onChange={setAsOf}
                />
              </Field>
            </FieldGroup>
            <DialogFooter>
              <Button
                disabled={isSubmitting}
                type="button"
                variant="outline"
                onClick={() => setOpen(false)}
              >
                取消
              </Button>
              <Button disabled={isSubmitting} type="submit">
                {isSubmitting ? "正在发布..." : "确认发布"}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </>
  );
}

function categoricalControlLabel(controlCode: string) {
  return (
    {
      country: "国家/地区",
      fundamental_profitability: "盈利能力",
      fundamental_leverage: "杠杆",
    }[controlCode] ?? controlCode
  );
}

function researchReviewActionTitle(target: ReviewTarget) {
  if (target === "approved") {
    return "批准研究运行";
  }
  if (target === "rejected") {
    return "驳回研究运行";
  }
  return "重新打开复核";
}

function researchReviewActionDescription(
  target: ReviewTarget,
  researchRun: ResearchRunRead,
) {
  if (target === "approved") {
    const qualityCopy =
      researchRun.quality_status === "ready"
        ? "质量门禁已通过"
        : "质量门禁没有阻断项，但仍有需要人工确认的事项";
    return `${qualityCopy}。批准后，运行 ${researchRun.id.slice(0, 8)} 可作为后续策略判断的正式依据。`;
  }
  if (target === "rejected") {
    return "驳回不会删除运行和制品；请说明问题，避免后续误用该结果。";
  }
  return "重新打开后可再次检查数据、参数和交易假设，并形成新的复核结论。";
}

function researchReviewNotePlaceholder(target: ReviewTarget) {
  if (target === "approved") {
    return "例如：已核对数据区间、费用模型和主要回撤。";
  }
  if (target === "rejected") {
    return "例如：样本外区间不足，需要补充验证。";
  }
  return "例如：补充最新行情后重新检查收益与回撤。";
}

