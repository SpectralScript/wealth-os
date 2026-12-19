"use client";

import { forwardRef, type ComponentPropsWithoutRef, type ReactNode } from "react";

import { FieldFrame } from "./field-frame";
import { Input } from "./input";
import { Textarea } from "./textarea";

type FieldProps = {
  label: ReactNode;
  description?: ReactNode;
  fieldClassName?: string;
};

export const InputField = forwardRef<HTMLInputElement, FieldProps & ComponentPropsWithoutRef<typeof Input>>(
  ({ label, description, fieldClassName, ...props }, ref) => (
    <FieldFrame
      id={props.id}
      label={label}
      description={description}
      className={fieldClassName}
      disabled={props.disabled}
      invalid={isInvalid(props["aria-invalid"])}
      describedBy={props["aria-describedby"]}
    >
      {(binding) => <Input ref={ref} {...props} {...binding} />}
    </FieldFrame>
  ),
);
InputField.displayName = "InputField";

export const TextareaField = forwardRef<
  HTMLTextAreaElement,
  FieldProps & ComponentPropsWithoutRef<typeof Textarea>
>(({ label, description, fieldClassName, ...props }, ref) => (
  <FieldFrame
    id={props.id}
    label={label}
    description={description}
    className={fieldClassName}
    disabled={props.disabled}
    invalid={isInvalid(props["aria-invalid"])}
    describedBy={props["aria-describedby"]}
  >
    {(binding) => <Textarea ref={ref} {...props} {...binding} />}
  </FieldFrame>
));
TextareaField.displayName = "TextareaField";

function isInvalid(value: ComponentPropsWithoutRef<typeof Input>["aria-invalid"]) {
  return Boolean(value && value !== "false");
}
