import { useId } from "react";

import { Field, FieldDescription, FieldLabel } from "@/components/ui/field";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";

export type TrainingOption = { value: string; label: string };

export function TrainingSelect({ label, value, choices, onChange, disabled, placeholder = "请选择" }: {
  label: string; value: string; choices: TrainingOption[]; onChange: (value: string) => void;
  disabled?: boolean; placeholder?: string;
}) {
  const id = useId();
  return <Field>
    <FieldLabel htmlFor={id}>{label}</FieldLabel>
    <Select value={value} onValueChange={onChange} disabled={disabled}>
      <SelectTrigger id={id} className="w-full"><SelectValue placeholder={placeholder} /></SelectTrigger>
      <SelectContent><SelectGroup>
        {choices.map(({ value, label }) => <SelectItem key={value} value={value}>{label}</SelectItem>)}
      </SelectGroup></SelectContent>
    </Select>
  </Field>;
}

export function TrainingText({ label, name, help, disabled }: { label: string; name: string; help?: string; disabled?: boolean }) {
  const id = useId();
  return <Field>
    <FieldLabel htmlFor={id}>{label}</FieldLabel>
    <Textarea id={id} name={name} maxLength={1000} required rows={2} disabled={disabled}
      aria-describedby={help ? `${id}-help` : undefined} />
    {help && <FieldDescription id={`${id}-help`}>{help}</FieldDescription>}
  </Field>;
}
