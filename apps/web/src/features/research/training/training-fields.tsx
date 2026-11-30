import { useId } from "react";

import { Field, FieldDescription, FieldLabel } from "@/components/ui/field";
import { Textarea } from "@/components/ui/textarea";

export function TrainingText({ label, name, help, disabled }: { label: string; name: string; help?: string; disabled?: boolean }) {
  const id = useId();
  return <Field>
    <FieldLabel htmlFor={id}>{label}</FieldLabel>
    <Textarea id={id} name={name} maxLength={1000} required rows={2} disabled={disabled}
      aria-describedby={help ? `${id}-help` : undefined} />
    {help && <FieldDescription id={`${id}-help`}>{help}</FieldDescription>}
  </Field>;
}
