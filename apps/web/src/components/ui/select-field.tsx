"use client";

import type { ReactNode } from "react";

import { FieldFrame } from "./field-frame";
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
  return (
    <FieldFrame id={id} label={label} description={description} className={className}
      disabled={disabled} invalid={invalid} describedBy={describedBy}>
      {(binding) => <SelectControl {...control} id={binding.id} disabled={disabled} invalid={invalid}
        describedBy={binding["aria-describedby"]} />}
    </FieldFrame>
  );
}
