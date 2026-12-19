"use client";

import { useId, type ReactNode } from "react";

import { cn } from "@/lib/utils";
import { Field, FieldDescription, FieldLabel } from "./field";

type FieldFrameProps = {
  id?: string;
  label: ReactNode;
  description?: ReactNode;
  describedBy?: string;
  disabled?: boolean;
  invalid?: boolean;
  className?: string;
  children: (props: { id: string; "aria-describedby"?: string }) => ReactNode;
};

export function FieldFrame({
  id,
  label,
  description,
  describedBy,
  disabled,
  invalid,
  className,
  children,
}: FieldFrameProps) {
  const generatedId = useId();
  const fieldId = id ?? generatedId;
  const hintId = description ? fieldId + "-hint" : undefined;
  const ids = [describedBy, hintId].filter(Boolean).join(" ") || undefined;
  return (
    <Field
      className={cn("min-w-0", className)}
      data-disabled={disabled || undefined}
      data-invalid={invalid || undefined}
    >
      <FieldLabel htmlFor={fieldId}>{label}</FieldLabel>
      {children({ id: fieldId, "aria-describedby": ids })}
      {hintId && <FieldDescription id={hintId}>{description}</FieldDescription>}
    </Field>
  );
}
