"use client";

import type { ComponentProps, ReactNode } from "react";

import { DatePicker } from "./date-picker";
import { FieldFrame } from "./field-frame";

type DatePickerFieldProps = Omit<ComponentProps<typeof DatePicker>, "aria-label"> & {
  label: string;
  "aria-label"?: string;
  description?: ReactNode;
  fieldClassName?: string;
};

export function DatePickerField({ label, description, fieldClassName, ...props }: DatePickerFieldProps) {
  return (
    <FieldFrame
      id={props.id}
      label={label}
      description={description}
      className={fieldClassName}
      disabled={props.disabled}
      describedBy={props["aria-describedby"]}
    >
      {(binding) => <DatePicker {...props} {...binding} aria-label={props["aria-label"] ?? label} />}
    </FieldFrame>
  );
}
