"use client";

import { useId, type ReactNode } from "react";

import { cn } from "@/lib/utils";

import { Field, FieldDescription, FieldLabel } from "./field";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "./select";

export type SelectOption = { value: string; label: ReactNode };

type SelectControlProps = {
  id: string;
  value: string;
  onChange: (value: string) => void;
  placeholder?: string;
  options?: readonly SelectOption[] | Readonly<Record<string, string>>;
  children?: ReactNode;
  disabled?: boolean;
  autoFocus?: boolean;
  describedBy?: string;
  invalid?: boolean;
};

export function SelectControl({ id, value, onChange, placeholder, options, children, disabled, autoFocus, describedBy, invalid }: SelectControlProps) {
  const items: readonly SelectOption[] = Array.isArray(options) ? options : Object.entries(options ?? {}).map(([value, label]) => ({ value, label }));
  return <Select value={value} onValueChange={onChange} disabled={disabled}>
    <SelectTrigger id={id} className="w-full min-w-0" autoFocus={autoFocus} aria-describedby={describedBy} aria-invalid={invalid || undefined}>
      <SelectValue placeholder={placeholder} />
    </SelectTrigger>
    <SelectContent><SelectGroup>
      {children}
      {items.map(({ value, label }) => <SelectItem key={value} value={value}>{label}</SelectItem>)}
    </SelectGroup></SelectContent>
  </Select>;
}

export function SelectField({ id, label, description, describedBy, className, disabled, invalid, ...control }: Omit<SelectControlProps, "id"> & {
  id?: string;
  label: string;
  description?: ReactNode;
  className?: string;
}) {
  const generatedId = useId();
  const fieldId = id ?? generatedId;
  const hintId = description ? `${fieldId}-hint` : undefined;
  return <Field className={cn("min-w-0", className)} data-disabled={disabled || undefined} data-invalid={invalid || undefined}>
    <FieldLabel htmlFor={fieldId}>{label}</FieldLabel>
    <SelectControl {...control} id={fieldId} disabled={disabled} invalid={invalid}
      describedBy={[describedBy, hintId].filter(Boolean).join(" ") || undefined} />
    {description ? <FieldDescription id={hintId}>{description}</FieldDescription> : null}
  </Field>;
}
