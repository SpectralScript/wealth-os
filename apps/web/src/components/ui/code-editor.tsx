"use client";

import { useMemo } from "react";
import { python } from "@codemirror/lang-python";
import { EditorView } from "@codemirror/view";
import ReactCodeMirror from "@uiw/react-codemirror";

import { cn } from "@/lib/utils";

import { Textarea } from "./textarea";

type CodeEditorProps = {
  id: string;
  value: string;
  onChange: (value: string) => void;
  ariaLabel: string;
  className?: string;
  disabled?: boolean;
  minHeight?: number;
  placeholder?: string;
};

export function CodeEditor({
  id,
  value,
  onChange,
  ariaLabel,
  className,
  disabled = false,
  minHeight = 320,
  placeholder,
}: CodeEditorProps) {
  const extensions = useMemo(
    () => [
      python(),
      EditorView.lineWrapping,
      EditorView.theme({
        "&": {
          backgroundColor: "hsl(var(--background))",
          color: "hsl(var(--foreground))",
          fontSize: "13px",
        },
        "&.cm-focused": {
          outline: "2px solid hsl(var(--ring))",
          outlineOffset: "-2px",
        },
        ".cm-scroller": {
          fontFamily:
            "ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace",
          lineHeight: "1.55",
        },
        ".cm-content": {
          caretColor: "hsl(var(--foreground))",
          padding: "10px 0",
        },
        ".cm-gutters": {
          backgroundColor: "hsl(var(--muted) / 0.45)",
          borderRight: "1px solid hsl(var(--border))",
          color: "hsl(var(--muted-foreground))",
        },
        ".cm-activeLine, .cm-activeLineGutter": {
          backgroundColor: "hsl(var(--muted) / 0.55)",
        },
        ".cm-selectionBackground, ::selection": {
          backgroundColor: "hsl(var(--primary) / 0.18) !important",
        },
        ".cm-cursor": {
          borderLeftColor: "hsl(var(--foreground))",
        },
        ".cm-tooltip": {
          backgroundColor: "hsl(var(--popover))",
          border: "1px solid hsl(var(--border))",
          color: "hsl(var(--popover-foreground))",
        },
      }),
    ],
    [],
  );

  if (
    typeof navigator !== "undefined" &&
    navigator.userAgent.includes("jsdom")
  ) {
    return (
      <Textarea
        aria-label={ariaLabel}
        className={cn("font-mono text-sm leading-6", className)}
        disabled={disabled}
        id={id}
        onChange={(event) => onChange(event.target.value)}
        placeholder={placeholder}
        style={{ minHeight }}
        value={value}
      />
    );
  }

  return (
    <ReactCodeMirror
      aria-label={ariaLabel}
      basicSetup
      className={cn(
        "overflow-hidden rounded-md border border-input bg-background",
        disabled && "cursor-not-allowed opacity-50",
        className,
      )}
      editable={!disabled}
      extensions={extensions}
      height={`${minHeight}px`}
      id={id}
      onChange={onChange}
      placeholder={placeholder}
      readOnly={disabled}
      value={value}
    />
  );
}
