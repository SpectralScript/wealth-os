import type { ButtonHTMLAttributes } from "react";

type ButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "primary" | "secondary" | "outline";
};

const variants: Record<NonNullable<ButtonProps["variant"]>, string> = {
  primary: "border-primary bg-primary text-white hover:bg-primary/90",
  secondary: "border-muted bg-muted text-foreground hover:bg-muted/80",
  outline: "border-border bg-transparent text-foreground hover:bg-muted",
};

export function Button({ className = "", variant = "primary", ...props }: ButtonProps) {
  return (
    <button
      className={`inline-flex h-10 items-center justify-center rounded-md border px-4 text-sm font-semibold transition disabled:cursor-not-allowed disabled:opacity-60 ${variants[variant]} ${className}`}
      {...props}
    />
  );
}
