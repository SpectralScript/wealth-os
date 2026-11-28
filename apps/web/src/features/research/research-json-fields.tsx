import { useId } from "react";

import { Field, FieldDescription, FieldError, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";

export function ResearchJsonFields({ value, disabled, error, onChange, onError, label, help, maxMb = 10 }: {
  value: string; disabled: boolean; error?: string; onChange: (value: string) => void; onError: (value: string) => void;
  label: string; help: string; maxMb?: number;
}) {
  const id = useId();
  const maxSize = maxMb * 1_000_000;
  return <FieldGroup className="gap-3">
    <Field><FieldLabel htmlFor={`${id}-file`}>读取资料文件（可选）</FieldLabel>
      <Input id={`${id}-file`} type="file" accept=".json,application/json" disabled={disabled} onChange={(event) => {
        const file = event.target.files?.[0];
        if (!file) return;
        if (file.size > maxSize) { onError(`文件上限为 ${maxMb} MB。`); return; }
        void file.text().then(onChange, () => onError("无法读取所选文件。"));
      }} />
    </Field>
    <Field data-invalid={Boolean(error)}>
      <FieldLabel htmlFor={`${id}-packet`}>{label}</FieldLabel>
      <Textarea id={`${id}-packet`} required maxLength={maxSize} rows={7} className="font-mono" value={value}
        disabled={disabled} aria-describedby={`${id}-help`} onChange={(event) => onChange(event.target.value)} />
      <FieldDescription id={`${id}-help`}>{help}</FieldDescription>
      {error ? <FieldError>{error}</FieldError> : null}
    </Field>
  </FieldGroup>;
}
