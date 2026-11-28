import { useMutation } from "@tanstack/react-query";
import Link from "next/link";
import { useId, type FormEvent } from "react";

import { ApiErrorAlert } from "@/components/ui/api-error";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Field, FieldDescription, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { judgeFusionCase, type FusionCase, type FusionDetail, type FusionJudgment } from "@/lib/api/research-fusion";
import { formatChinaDateTime } from "@/lib/time";

import { evidenceCategories, type JudgmentAccess } from "./research-evidence";

const audit = [
  ["source", "来源", "公告、财报或可靠原始信息来自哪里？"],
  ["authenticity", "真实性", "哪些独立资料能互相印证？"],
  ["timeliness", "时间性", "信息何时可知，有什么新变化？"],
  ["materiality", "重要性", "对经营、利润或该策略机制有多大影响？"],
  ["pricing", "定价性", "哪些证据支持价格已反映或尚未反映？"],
] as const;

const findings = { supported: "通过", uncertain: "待核验", contradicted: "有反证" };
const decisions = { include: "纳入独立主观方案", exclude: "排除", defer: "暂缓" };

export function FusionCaseReview({ access, study, item, onSaved }: {
  access: JudgmentAccess; study: FusionDetail; item: FusionCase; onSaved: (data: FusionDetail) => void;
}) {
  const uid = useId();
  const saving = useMutation({
    mutationFn: (input: FusionJudgment) => judgeFusionCase(access.token, access.id, study.id, item.case_id, input), onSuccess: onSaved,
  });
  const completed = item.judgment;
  function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const fields = new FormData(event.currentTarget);
    const read = (name: string) => String(fields.get(name) ?? "").trim();
    const auditEntries = audit.map(([key]) => [key, { status: read(`${key}-status`), rationale: read(key) }]);
    saving.mutate({
      decision: read("decision") as FusionJudgment["decision"],
      audit: Object.fromEntries(auditEntries) as FusionJudgment["audit"],
      minutes: Number(read("minutes")), counterargument: read("counterargument"), open_question: read("open_question"),
    });
  }
  return <section aria-label={item.title} className="flex min-w-0 flex-col gap-3">
    {item.decision_until ? <p className="text-sm text-muted-foreground">判断截止 {formatChinaDateTime(item.decision_until)}</p> : null}
    {study.sealed_at ? <p className="text-sm text-muted-foreground">
      {item.quant_selected ? "量化基线入选" : "量化基线未入选"} · {item.risk_veto ? "触发共同风险否决" : "未触发共同风险否决"}
      {item.quant_known_at ? ` · 信号可知于 ${formatChinaDateTime(item.quant_known_at)}` : ""}
    </p> : null}
    {item.risk_veto_reason ? <p className="whitespace-pre-wrap break-words text-sm">风险依据 {item.risk_veto_reason}</p> : null}
    <ul aria-label="冻结研究材料" className="divide-y">
      {item.evidence.map((entry, index) => <li key={entry.id ?? index} className="flex flex-col gap-1 py-2">
        <div className="flex flex-wrap items-center gap-2">
          <span className="font-medium">{entry.title}</span><Badge variant="outline">{evidenceCategories[entry.category]}</Badge>
          {entry.category !== "question" ? <Badge variant="outline">{entry.direction === "support" ? "支持" : "反对"}</Badge> : null}
          {entry.available ? null : <Badge variant="destructive">来源不可用</Badge>}
        </div>
        <p className="whitespace-pre-wrap break-words text-sm">{entry.statement}</p>
        <p className="text-sm text-muted-foreground">{entry.known_at ? formatChinaDateTime(entry.known_at) :
          `形成前 ${new Intl.NumberFormat("zh-CN").format(entry.lag_minutes)} 分钟可知`}
          {entry.id ? <> · <Link className="underline underline-offset-4" href={`/research/projects/${access.id}?evidence=${entry.id}#evidence`}>{entry.reference_title ?? "查看来源"}</Link></> : null}
        </p>
      </li>)}
    </ul>
    {completed ? <>
      <p className="font-medium">{decisions[completed.decision]} · {completed.minutes} 分钟 · {formatChinaDateTime(completed.recorded_at)}</p>
      <dl className="grid gap-2 text-sm sm:grid-cols-2">{audit.map(([key, label]) => <div key={key}>
        <dt className="text-muted-foreground">{label} · {findings[completed.audit[key].status]}</dt>
        <dd className="whitespace-pre-wrap break-words">{completed.audit[key].rationale}</dd>
      </div>)}
        <div><dt className="text-muted-foreground">最强反方</dt><dd className="whitespace-pre-wrap break-words">{completed.counterargument}</dd></div>
        <div><dt className="text-muted-foreground">待验证问题</dt><dd className="whitespace-pre-wrap break-words">{completed.open_question}</dd></div>
      </dl>
    </> : null}
    {!completed && item.state !== "awaiting" ? <p className="text-sm text-muted-foreground">判断窗口已关闭，记录为缺席。</p> : null}
    {access.canManage && item.state === "awaiting" ? <form onSubmit={save} className="flex flex-col gap-3">
      <FieldGroup className="gap-3">
        {audit.map(([key, label, help]) => <FieldGroup key={key} className="grid gap-2 sm:grid-cols-[10rem_minmax(0,1fr)]">
          <Field>
            <FieldLabel htmlFor={`${uid}-${key}-status`}>{label}</FieldLabel>
            <Select name={`${key}-status`} defaultValue="uncertain" disabled={saving.isPending}>
              <SelectTrigger id={`${uid}-${key}-status`} className="w-full"><SelectValue /></SelectTrigger>
              <SelectContent><SelectGroup>{Object.entries(findings).map(([value, text]) =>
                <SelectItem key={value} value={value}>{text}</SelectItem>)}</SelectGroup></SelectContent>
            </Select>
          </Field>
          <Field>
            <FieldLabel htmlFor={`${uid}-${key}`}>{label}依据</FieldLabel>
            <Textarea name={key} id={`${uid}-${key}`} rows={2} required maxLength={1000} disabled={saving.isPending} aria-describedby={`${uid}-${key}-help`} />
            <FieldDescription id={`${uid}-${key}-help`}>{help}</FieldDescription>
          </Field>
        </FieldGroup>)}
        <FieldGroup className="grid gap-3 sm:grid-cols-2">
          <Field><FieldLabel htmlFor={`${uid}-counter`}>最强反方观点</FieldLabel>
            <Textarea name="counterargument" id={`${uid}-counter`} required rows={2} maxLength={1000} disabled={saving.isPending} /></Field>
          <Field><FieldLabel htmlFor={`${uid}-question`}>待验证问题</FieldLabel>
            <Textarea name="open_question" id={`${uid}-question`} required rows={2} maxLength={1000} disabled={saving.isPending} /></Field>
          <Field><FieldLabel htmlFor={`${uid}-decision`}>独立判断</FieldLabel>
            <Select name="decision" defaultValue="defer" disabled={saving.isPending}>
              <SelectTrigger id={`${uid}-decision`} className="w-full"><SelectValue /></SelectTrigger>
              <SelectContent><SelectGroup>{Object.entries(decisions).map(([value, text]) =>
                <SelectItem key={value} value={value}>{text}</SelectItem>)}</SelectGroup></SelectContent>
            </Select>
            <FieldDescription>纳入需核实来源与真实性，并至少有两个不同来源的事实。</FieldDescription>
          </Field>
          <Field><FieldLabel htmlFor={`${uid}-minutes`}>实际研究时长（分钟）</FieldLabel>
            <Input id={`${uid}-minutes`} name="minutes" type="number" min={1} max={1440} step={1} required disabled={saving.isPending} /></Field>
        </FieldGroup>
      </FieldGroup>
      {saving.isError ? <ApiErrorAlert error={saving.error} /> : null}
      <FieldDescription>提交后保留原判断。</FieldDescription>
      <Button type="submit" className="w-fit" disabled={saving.isPending}>{saving.isPending ? "正在记录" : "锁定独立判断"}</Button>
    </form> : null}
  </section>;
}
