"use client";

import { useState, type FormEvent, type RefObject } from "react";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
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
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import type { RunEnvironment, RunSubmission } from "@/types/program-run";

export function RunSubmissionDialog({
  environments,
  open,
  onOpenChange,
  onSubmit,
  pending,
  error,
  triggerRef,
}: {
  environments: RunEnvironment[];
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onSubmit: (body: RunSubmission) => void;
  pending: boolean;
  error: unknown;
  triggerRef: RefObject<HTMLButtonElement | null>;
}) {
  const [profileId, setProfileId] = useState(environments[0]?.profile_id ?? "");
  const [weights, setWeights] = useState('{"A": 0.6, "B": 0.4}');
  const [covariance, setCovariance] = useState(
    '{"A": {"A": 0.0004, "B": 0.0001}, "B": {"A": 0.0001, "B": 0.0009}}',
  );
  const [annualization, setAnnualization] = useState("252");
  const [persist, setPersist] = useState(false);
  const [validation, setValidation] = useState("");
  const profile = environments.find((item) => item.profile_id === profileId);
  function submit(event: FormEvent) {
    event.preventDefault();
    try {
      if (weights.length + covariance.length > 131072)
        throw new Error("输入超过表单预算，请缩小资产范围。");
      const parsedWeights: unknown = JSON.parse(weights);
      const parsedCovariance: unknown = JSON.parse(covariance);
      if (
        !parsedWeights ||
        typeof parsedWeights !== "object" ||
        Array.isArray(parsedWeights) ||
        !parsedCovariance ||
        typeof parsedCovariance !== "object" ||
        Array.isArray(parsedCovariance)
      )
        throw new Error("权重与协方差须为 JSON 对象。");
      setValidation("");
      onSubmit({
        operation: "risk.calculate",
        environment_profile_id: profileId,
        weights: parsedWeights as RunSubmission["weights"],
        covariance: parsedCovariance as RunSubmission["covariance"],
        annualization_factor: Number(annualization),
        persist_result: persist,
      });
    } catch (caught) {
      setValidation(
        caught instanceof SyntaxError
          ? "JSON 格式有误，请检查引号、括号与逗号。"
          : (caught as Error).message,
      );
    }
  }
  return (
    <Dialog
      open={open}
      onOpenChange={(value) => {
        if (!pending) onOpenChange(value);
      }}
    >
      <DialogContent
        className="max-h-[90dvh] overflow-y-auto sm:max-w-2xl"
        onCloseAutoFocus={(event) => {
          if (triggerRef.current) {
            event.preventDefault();
            triggerRef.current.focus();
          }
        }}
      >
        <DialogHeader>
          <DialogTitle>发起风险计算</DialogTitle>
          <DialogDescription>
            输入将与所选环境一起冻结。默认提供两资产样本，可在提交前修改。
          </DialogDescription>
        </DialogHeader>
        <form onSubmit={submit} className="flex min-w-0 flex-col gap-5">
          <FieldGroup>
            <Field>
              <FieldLabel htmlFor="run-environment">执行环境</FieldLabel>
              <Select
                value={profileId}
                onValueChange={setProfileId}
                disabled={pending}
              >
                <SelectTrigger id="run-environment">
                  <SelectValue placeholder="选择执行环境" />
                </SelectTrigger>
                <SelectContent>
                  <SelectGroup>
                    {environments.map((item) => (
                      <SelectItem value={item.profile_id} key={item.profile_id}>
                        WealthQuant {item.wealth_quant_version} ·{" "}
                        {item.platform}
                      </SelectItem>
                    ))}
                  </SelectGroup>
                </SelectContent>
              </Select>
            </Field>
            <Field data-invalid={Boolean(validation)}>
              <FieldLabel htmlFor="run-weights">资产权重</FieldLabel>
              <Textarea
                id="run-weights"
                value={weights}
                onChange={(e) => setWeights(e.target.value)}
                disabled={pending}
                aria-invalid={Boolean(validation)}
                className="font-mono"
                rows={2}
                maxLength={131072}
              />
              <FieldDescription>
                资产标识与非负权重，例如 A、B；最多 64 个资产。
              </FieldDescription>
            </Field>
            <Field data-invalid={Boolean(validation)}>
              <FieldLabel htmlFor="run-covariance">日收益协方差</FieldLabel>
              <Textarea
                id="run-covariance"
                value={covariance}
                onChange={(e) => setCovariance(e.target.value)}
                disabled={pending}
                aria-invalid={Boolean(validation)}
                className="font-mono"
                rows={4}
                maxLength={131072}
              />
              <FieldDescription>
                行列须覆盖权重中的全部资产，量化有效性由基础库校验。
              </FieldDescription>
            </Field>
            <Field>
              <FieldLabel htmlFor="run-annualization">年化交易日数</FieldLabel>
              <Input
                id="run-annualization"
                type="number"
                min={1}
                max={366}
                step={1}
                value={annualization}
                onChange={(e) => setAnnualization(e.target.value)}
                required
                disabled={pending}
              />
            </Field>
            <Field orientation="horizontal">
              <Checkbox
                id="run-persist"
                checked={persist}
                onCheckedChange={(value) => setPersist(value === true)}
                disabled={pending || !profile?.result_storage_available}
              />
              <div className="flex flex-col gap-1">
                <FieldLabel htmlFor="run-persist">
                  保存结果供后续验真与恢复
                </FieldLabel>
                <FieldDescription>
                  {profile?.result_storage_available
                    ? "保存后可通过原引用重新读取，纯内存结果仍可查看展示投影。"
                    : "当前环境未配置长期结果存储。"}
                </FieldDescription>
              </div>
            </Field>
          </FieldGroup>
          {validation ? (
            <Alert variant="destructive" role="alert">
              <AlertTitle>请检查输入</AlertTitle>
              <AlertDescription>{validation}</AlertDescription>
            </Alert>
          ) : null}
          {error ? <ApiErrorAlert error={error} /> : null}
          <DialogFooter>
            <Button
              type="button"
              variant="outline"
              onClick={() => onOpenChange(false)}
              disabled={pending}
            >
              返回
            </Button>
            <Button
              type="submit"
              disabled={
                pending ||
                !profile?.execution_enabled ||
                !profile.dispatch_enabled
              }
            >
              {pending ? "正在提交…" : "提交运行"}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
